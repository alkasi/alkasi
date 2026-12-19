import json
import logging
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..auth import CurrentUser, current_user, decode_token, issue_token
from ..config import get_settings
from ..crypto import decrypt, encrypt
from ..db import Message, PendingVoiceDeletion, Persona, get_db, utcnow
from ..persona import (
    CONSENT_STATEMENTS,
    CONSENT_VERSION,
    SUPPORT_RESOURCES,
    PersonaProfile,
    build_system_prompt,
    shows_risk,
)
from ..services import VoiceError

log = logging.getLogger("salif")
router = APIRouter(prefix="/personas", tags=["personas"])


# ---------- أدوات ----------
def _profile_aad(p: Persona) -> str:
    return f"persona:{p.user_id}:{p.id}"


def _msg_aad(m: Message) -> str:
    return f"msg:{m.user_id}:{m.persona_id}:{m.id}"


def load_persona(db: Session, cu: CurrentUser, persona_id: str) -> Persona:
    p = db.get(Persona, persona_id)
    if p is None or p.user_id != cu.id:
        raise HTTPException(404, "غير موجود")
    return p


def read_profile(cu: CurrentUser, p: Persona) -> PersonaProfile:
    return PersonaProfile.model_validate_json(decrypt(cu.dek, p.enc_profile, _profile_aad(p)))


def persona_out(cu: CurrentUser, p: Persona) -> dict:
    return {"id": p.id, "profile": read_profile(cu, p).model_dump(), "has_voice": p.voice_id is not None,
            "consent_version": p.consent_version, "consent_at": p.consent_at.isoformat()}


async def forget_voice(request: Request, db: Session, voice_id: str | None) -> None:
    """يحذف الصوت من ElevenLabs؛ وإن فشل يُسجَّل لإعادة المحاولة بدلاً من نسيانه."""
    if not voice_id:
        return
    try:
        ok = await request.app.state.voice.delete(voice_id)
    except Exception:  # noqa: BLE001
        ok = False
    if not ok:
        log.warning("voice deletion deferred")
        db.merge(PendingVoiceDeletion(voice_id=voice_id))


def decrypt_messages(cu: CurrentUser, msgs: list[Message]) -> list[dict]:
    return [{"id": m.id, "role": m.role, "content": decrypt(cu.dek, m.enc_content, _msg_aad(m)),
             "created_at": m.created_at.isoformat()} for m in msgs]


# ---------- الشخصيات ----------
@router.get("/consent")
def consent_text():
    return {"version": CONSENT_VERSION, "statements": CONSENT_STATEMENTS}


class PersonaCreate(BaseModel):
    profile: PersonaProfile
    consent_version: str
    consent_accepted: bool


@router.post("", status_code=201)
def create_persona(body: PersonaCreate, cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    if not body.consent_accepted or body.consent_version != CONSENT_VERSION:
        raise HTTPException(422, "يجب الموافقة على الإقرار")
    p = Persona(user_id=cu.id, enc_profile=b"", consent_version=CONSENT_VERSION, consent_at=utcnow())
    db.add(p)
    db.flush()
    p.enc_profile = encrypt(cu.dek, body.profile.model_dump_json(), _profile_aad(p))
    db.commit()
    return persona_out(cu, p)


@router.get("")
def list_personas(cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    ps = db.scalars(select(Persona).where(Persona.user_id == cu.id).order_by(Persona.created_at)).all()
    return [persona_out(cu, p) for p in ps]


@router.put("/{persona_id}")
def update_persona(persona_id: str, profile: PersonaProfile,
                   cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    p = load_persona(db, cu, persona_id)
    p.enc_profile = encrypt(cu.dek, profile.model_dump_json(), _profile_aad(p))
    db.commit()
    return persona_out(cu, p)


@router.delete("/{persona_id}", status_code=204)
async def delete_persona(persona_id: str, request: Request,
                         cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    p = load_persona(db, cu, persona_id)
    await forget_voice(request, db, p.voice_id)
    db.execute(delete(Message).where(Message.persona_id == p.id))
    db.delete(p)
    db.commit()


# ---------- الصوت ----------
AUDIO_TYPES = {"audio/mpeg", "audio/mp3", "audio/mp4", "audio/x-m4a", "audio/m4a", "audio/aac",
               "audio/wav", "audio/x-wav", "audio/ogg", "audio/opus", "audio/webm", "audio/flac"}


@router.post("/{persona_id}/voice")
async def upload_voice(persona_id: str, request: Request, files: list[UploadFile] = File(...),
                       cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    """التسجيلات تُقرأ في الذاكرة وتُرسل للاستنساخ مباشرة، ولا تُحفظ على الخادم أبداً."""
    p = load_persona(db, cu, persona_id)
    limit = get_settings().max_voice_upload_mb * 1024 * 1024
    samples, total = [], 0
    for f in files[:25]:
        if (f.content_type or "").split(";")[0] not in AUDIO_TYPES:
            raise HTTPException(415, "نوع ملف غير مدعوم، ارفع ملفات صوتية فقط")
        data = await f.read()
        total += len(data)
        if total > limit:
            raise HTTPException(413, "التسجيلات أكبر من الحد المسموح")
        samples.append((f.filename or "sample", data, f.content_type))
    if not samples:
        raise HTTPException(422, "ارفع تسجيلاً واحداً على الأقل")

    old = p.voice_id
    try:
        # اسم محايد عند المزود: لا اسم الشخص ولا بيانات المستخدم
        p.voice_id = await request.app.state.voice.clone(f"persona-{p.id[:8]}", samples)
    except VoiceError:
        raise HTTPException(502, "تعذّر استنساخ الصوت، حاول مرة ثانية")
    finally:
        samples.clear()
    await forget_voice(request, db, old)
    db.commit()
    return {"has_voice": True}


@router.delete("/{persona_id}/voice", status_code=204)
async def delete_voice(persona_id: str, request: Request,
                       cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    p = load_persona(db, cu, persona_id)
    await forget_voice(request, db, p.voice_id)
    p.voice_id = None
    db.commit()


# ---------- المحادثة ----------
class HistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    # وضع «بدون حفظ»: لا يُخزَّن شيء، والتطبيق يرسل السياق من ذاكرته
    ephemeral: bool = False
    history: list[HistoryItem] = Field(default_factory=list, max_length=40)


@router.post("/{persona_id}/chat")
async def chat(persona_id: str, body: ChatIn, request: Request,
               cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    s = get_settings()
    p = load_persona(db, cu, persona_id)
    profile = read_profile(cu, p)
    persist = cu.user.save_history and not body.ephemeral

    if persist:
        rows = db.scalars(select(Message).where(Message.persona_id == p.id)
                          .order_by(Message.created_at.desc()).limit(s.max_history_messages)).all()
        history = [{"role": m["role"], "content": m["content"]}
                   for m in reversed(decrypt_messages(cu, list(rows)))]
    else:
        history = [h.model_dump() for h in body.history[-s.max_history_messages:]]
    while history and history[0]["role"] != "user":
        history.pop(0)

    messages = history + [{"role": "user", "content": body.message}]
    reply = await request.app.state.llm.reply(build_system_prompt(profile), messages)

    out: dict = {"reply": reply, "saved": persist}
    if persist:
        for role, text in (("user", body.message), ("assistant", reply)):
            m = Message(persona_id=p.id, user_id=cu.id, role=role, enc_content=b"")
            db.add(m)
            db.flush()
            m.enc_content = encrypt(cu.dek, text, _msg_aad(m))
        db.commit()
        out["message_id"] = m.id
    if shows_risk(body.message):
        out["support"] = SUPPORT_RESOURCES  # يُعرض فقط، لا يُخزَّن ولا يُسجَّل
    if p.voice_id:
        # الصوت ينطق فقط ما ردّت به الشخصية — لا يمكن توليد صوت لنص يكتبه أحد
        out["speak_token"] = issue_token(
            cu.id, kind="speak", ttl=timedelta(seconds=s.speak_token_ttl_seconds), pid=p.id, txt=reply)
    return out


@router.get("/{persona_id}/speak")
async def speak(persona_id: str, request: Request, x_speak_token: str = Header(...),
                cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    """يبث الصوت مباشرة للتطبيق، ولا يُحفظ على الخادم."""
    claims = decode_token(x_speak_token, "speak")
    if claims["sub"] != cu.id or claims.get("pid") != persona_id:
        raise HTTPException(403, "غير مسموح")
    p = load_persona(db, cu, persona_id)
    if not p.voice_id:
        raise HTTPException(409, "لا يوجد صوت لهذه الشخصية")
    stream = request.app.state.voice.stream_tts(p.voice_id, claims["txt"])
    try:
        first = await anext(stream)
    except (VoiceError, StopAsyncIteration):
        raise HTTPException(502, "تعذّر توليد الصوت")

    async def body():
        yield first
        async for chunk in stream:
            yield chunk

    return StreamingResponse(body(), media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@router.get("/{persona_id}/messages")
def list_messages(persona_id: str, cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    p = load_persona(db, cu, persona_id)
    rows = db.scalars(select(Message).where(Message.persona_id == p.id).order_by(Message.created_at)).all()
    return decrypt_messages(cu, list(rows))


@router.delete("/{persona_id}/messages", status_code=204)
def clear_messages(persona_id: str, cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    p = load_persona(db, cu, persona_id)
    db.execute(delete(Message).where(Message.persona_id == p.id))
    db.commit()


@router.delete("/{persona_id}/messages/{message_id}", status_code=204)
def delete_message(persona_id: str, message_id: str,
                   cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    p = load_persona(db, cu, persona_id)
    db.execute(delete(Message).where(Message.persona_id == p.id, Message.id == message_id))
    db.commit()
