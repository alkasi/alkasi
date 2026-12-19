"""المكالمة الصوتية المباشرة عبر WebSocket.

البروتوكول:
  التطبيق ← الخادم
    {"type":"start","token":"…","sample_rate":16000,"ephemeral":false}   أول رسالة (المصادقة)
    <بايتات PCM int16 mono>   فقط أثناء كلام المستخدم (التطبيق يكتشف الكلام محلياً)
    {"type":"end_turn"}        انتهى كلام المستخدم
    {"type":"interrupt"}       قاطع الرد الحالي
    {"type":"hangup"}
  الخادم ← التطبيق
    ready · transcript · reply_text · audio(seq, base64 mp3) · turn_done
    support · notice · error · ended

الخصوصية:
  - صوت المستخدم يبقى في الذاكرة لحين تحويله لنص ثم يُرمى؛ لا يُكتب على القرص ولا يُحفظ.
  - الصوت المولّد يُرسل للتطبيق ولا يُحفظ.
  - يُحفظ نص المكالمة فقط (مشفّراً) إذا كان الحفظ مفعّلاً والمكالمة ليست «بدون حفظ».
"""

import asyncio
import base64
import io
import json
import logging
import re
import time
import wave

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from ..auth import CurrentUser, decode_token
from ..config import get_settings
from ..crypto import encrypt
from ..db import Message, Persona, User, session
from ..persona import SUPPORT_RESOURCES, build_system_prompt, shows_risk
from .personas import _msg_aad, decrypt_messages, read_profile

log = logging.getLogger("salif")
router = APIRouter(tags=["call"])

_SENTENCE_END = re.compile(r"[.!؟?\n]+")


def split_sentences(buffer: str) -> tuple[list[str], str]:
    """يقطع النص المتراكم إلى جمل كاملة + الباقي. جمل طويلة تُقطع عند الفاصلة."""
    out: list[str] = []
    while True:
        m = _SENTENCE_END.search(buffer)
        if m:
            out.append(buffer[: m.end()].strip())
            buffer = buffer[m.end():]
            continue
        comma = buffer.rfind("،")
        if len(buffer) > 140 and comma > 40:
            out.append(buffer[: comma + 1].strip())
            buffer = buffer[comma + 1:]
            continue
        break
    return [s for s in out if re.search(r"\w", s)], buffer


def pcm_to_wav(pcm: bytes, sample_rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm)
    return buf.getvalue()


class Call:
    def __init__(self, ws: WebSocket, cu: CurrentUser, persona: Persona, sample_rate: int, persist: bool):
        self.ws = ws
        self.cu = cu
        self.persona = persona
        self.profile = read_profile(cu, persona)
        self.system = build_system_prompt(self.profile, mode="call")
        self.sample_rate = sample_rate
        self.persist = persist
        self.audio = bytearray()
        self.history: list[dict] = []
        self.turn: asyncio.Task | None = None
        self.started = time.monotonic()
        self.reminded = False
        s = get_settings()
        self.max_bytes = s.call_max_utterance_seconds * sample_rate * 2

    async def send(self, **msg) -> None:
        await self.ws.send_text(json.dumps(msg, ensure_ascii=False))

    def load_history(self) -> None:
        if not self.persist:
            return
        with session() as db:
            rows = db.scalars(select(Message).where(Message.persona_id == self.persona.id)
                              .order_by(Message.created_at.desc())
                              .limit(get_settings().max_history_messages)).all()
            self.history = [{"role": m["role"], "content": m["content"]}
                            for m in reversed(decrypt_messages(self.cu, list(rows)))]

    def save(self, user_text: str, reply: str) -> None:
        if not self.persist:
            return
        with session() as db:
            for role, text in (("user", user_text), ("assistant", reply)):
                if not text:
                    continue
                m = Message(persona_id=self.persona.id, user_id=self.cu.id, role=role, enc_content=b"")
                db.add(m)
                db.flush()
                m.enc_content = encrypt(self.cu.dek, text, _msg_aad(m))
            db.commit()

    def add_audio(self, chunk: bytes) -> None:
        if len(self.audio) + len(chunk) <= self.max_bytes:
            self.audio.extend(chunk)

    async def cancel_turn(self) -> None:
        if self.turn and not self.turn.done():
            self.turn.cancel()
            try:
                await self.turn
            except asyncio.CancelledError:
                pass

    async def end_turn(self) -> None:
        pcm, self.audio = bytes(self.audio), bytearray()
        if len(pcm) < self.sample_rate * 2 * 0.3:  # أقل من ٣٠٠ مللي ثانية: غالباً ضجيج
            await self.send(type="turn_done")
            return
        await self.cancel_turn()
        self.turn = asyncio.create_task(self._run_turn(pcm))

    async def _run_turn(self, pcm: bytes) -> None:
        app = self.ws.app
        s = get_settings()
        try:
            user_text = await app.state.voice.transcribe(pcm_to_wav(pcm, self.sample_rate))
        except Exception:  # noqa: BLE001
            await self.send(type="error", message="ما قدرت أسمعك زين، عيد مرة ثانية")
            return
        finally:
            del pcm  # لا نحتفظ بصوت المستخدم
        if not user_text:
            await self.send(type="turn_done")
            return

        await self.send(type="transcript", text=user_text)
        if shows_risk(user_text):
            await self.send(type="support", **SUPPORT_RESOURCES)

        messages = [*self.history[-s.max_history_messages:], {"role": "user", "content": user_text}]
        while messages and messages[0]["role"] != "user":
            messages.pop(0)

        spoken: list[str] = []
        sentences: asyncio.Queue[str | None] = asyncio.Queue()

        async def speak_worker():
            seq = 0
            while (sentence := await sentences.get()) is not None:
                audio = await app.state.voice.tts_bytes(self.persona.voice_id, sentence, s.call_tts_model)
                await self.send(type="reply_text", text=sentence)
                await self.send(type="audio", seq=seq, data=base64.b64encode(audio).decode())
                spoken.append(sentence)
                seq += 1

        worker = asyncio.create_task(speak_worker())
        try:
            buffer = ""
            async for delta in app.state.llm.stream_reply(self.system, messages):
                buffer += delta
                ready, buffer = split_sentences(buffer)
                for sentence in ready:
                    await sentences.put(sentence)
            if buffer.strip():
                await sentences.put(buffer.strip())
            await sentences.put(None)
            await worker
            await self.send(type="turn_done")
        except asyncio.CancelledError:
            worker.cancel()
            raise
        except Exception:  # noqa: BLE001
            worker.cancel()
            log.warning("call turn failed")
            await self.send(type="error", message="صار خطأ، عيد كلامك")
        finally:
            # نحفظ ما نُطق فعلاً (حتى لو قوطع الرد)
            reply = " ".join(spoken)
            self.history += [{"role": "user", "content": user_text}]
            if reply:
                self.history.append({"role": "assistant", "content": reply})
            self.save(user_text, reply)

    async def check_time(self) -> bool:
        """تذكير لطيف بعد مدة، وإنهاء المكالمة عند الحد الأقصى. يعيد False لإنهاء المكالمة."""
        s = get_settings()
        minutes = (time.monotonic() - self.started) / 60
        if minutes >= s.call_max_minutes:
            await self.send(type="ended", reason="max_duration",
                            message="انتهت مدة المكالمة. خذ لك راحة، وتقدر تتصل مرة ثانية بعدين.")
            return False
        if minutes >= s.call_reminder_minutes and not self.reminded:
            self.reminded = True
            await self.send(type="notice",
                            message=f"صار لكم {s.call_reminder_minutes} دقيقة. لا تنسى تاخذ راحة وتطمّن على اللي حولك.")
        return True


@router.websocket("/personas/{persona_id}/call")
async def call(ws: WebSocket, persona_id: str):
    await ws.accept()
    active: set = ws.app.state.active_calls
    cu = None
    c: Call | None = None
    timer: asyncio.Task | None = None
    try:
        # المصادقة في أول رسالة، لا في الرابط (حتى لا يظهر الرمز في أي سجل)
        start = json.loads(await asyncio.wait_for(ws.receive_text(), timeout=10))
        if start.get("type") != "start":
            raise ValueError
        claims = decode_token(start.get("token", ""), "session")
        with session() as db:
            user = db.get(User, claims["sub"])
            persona = db.get(Persona, persona_id)
        if user is None or persona is None or persona.user_id != user.id:
            await ws.send_json({"type": "error", "message": "غير موجود"})
            return await ws.close(code=4404)
        if not persona.voice_id:
            await ws.send_json({"type": "error", "message": "أضف صوته أولاً قبل الاتصال"})
            return await ws.close(code=4409)
        if user.id in active:
            await ws.send_json({"type": "error", "message": "عندك مكالمة شغالة"})
            return await ws.close(code=4429)

        cu = CurrentUser(user)
        active.add(cu.id)
        rate = int(start.get("sample_rate", 16000))
        if not 8000 <= rate <= 48000:
            raise ValueError
        c = Call(ws, cu, persona, rate,
                 persist=user.save_history and not start.get("ephemeral", False))
        c.load_history()
        await c.send(type="ready", saved=c.persist)

        async def watchdog():
            while await c.check_time():
                await asyncio.sleep(5)
            await ws.close(code=4000)

        timer = asyncio.create_task(watchdog())
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break
            if msg.get("bytes") is not None:
                c.add_audio(msg["bytes"])
                continue
            data = json.loads(msg.get("text") or "{}")
            kind = data.get("type")
            if kind == "end_turn":
                await c.end_turn()
            elif kind == "interrupt":
                await c.cancel_turn()
                c.audio = bytearray()
            elif kind == "hangup":
                await c.send(type="ended", reason="hangup")
                break
    except (WebSocketDisconnect, asyncio.TimeoutError):
        pass
    except Exception as e:  # noqa: BLE001
        if not isinstance(e, (ValueError, KeyError, HTTPException)):
            log.warning("call failed: %s", type(e).__name__)
        try:
            await ws.send_json({"type": "error", "message": "تعذّر بدء المكالمة"})
            await ws.close(code=4400)
        except Exception:  # noqa: BLE001
            pass
    finally:
        if c:
            if timer:
                timer.cancel()
            await c.cancel_turn()
            c.audio = bytearray()
            c.history.clear()
        if cu:
            active.discard(cu.id)
