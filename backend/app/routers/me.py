from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..auth import CurrentUser, current_user
from ..db import Message, Persona, User, get_db
from .personas import decrypt_messages, forget_voice, persona_out

router = APIRouter(prefix="/me", tags=["privacy"])

RETENTION_CHOICES = {None, 1, 7, 30, 90, 365}


def settings_out(u: User) -> dict:
    return {"save_history": u.save_history, "retention_days": u.retention_days,
            "created_at": u.created_at.isoformat()}


@router.get("")
def me(cu: CurrentUser = Depends(current_user)):
    return settings_out(cu.user)


class SettingsIn(BaseModel):
    save_history: bool | None = None
    retention_days: int | None = None
    clear_retention: bool = False  # True = بدون حذف تلقائي


@router.patch("/settings")
def update_settings(body: SettingsIn, request: Request,
                    cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    u = db.get(User, cu.id)
    if body.save_history is not None:
        u.save_history = body.save_history
    if body.clear_retention:
        u.retention_days = None
    elif body.retention_days is not None:
        if body.retention_days not in RETENTION_CHOICES:
            raise HTTPException(422, "مدة غير مدعومة")
        u.retention_days = body.retention_days
    db.commit()
    request.app.state.purge(db)  # طبّق مدة الحذف الجديدة فوراً
    return settings_out(u)


@router.get("/export")
def export(cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    """كل بيانات المستخدم بصيغة مقروءة — حقه في الوصول لبياناته ونقلها."""
    personas = db.scalars(select(Persona).where(Persona.user_id == cu.id)).all()
    data = {"settings": settings_out(cu.user), "personas": []}
    for p in personas:
        msgs = db.scalars(select(Message).where(Message.persona_id == p.id).order_by(Message.created_at)).all()
        data["personas"].append({**persona_out(cu, p), "messages": decrypt_messages(cu, list(msgs))})
    return JSONResponse(data, headers={"Cache-Control": "no-store",
                                       "Content-Disposition": "attachment; filename=salif-export.json"})


@router.delete("", status_code=204)
async def delete_account(request: Request, cu: CurrentUser = Depends(current_user),
                         db: Session = Depends(get_db)):
    """حذف نهائي: الأصوات عند المزود، كل السجلات، ومفتاح التشفير (فتصبح أي نسخة متبقية غير مقروءة)."""
    for p in db.scalars(select(Persona).where(Persona.user_id == cu.id)).all():
        await forget_voice(request, db, p.voice_id)
    db.execute(delete(Message).where(Message.user_id == cu.id))
    db.execute(delete(Persona).where(Persona.user_id == cu.id))
    db.execute(delete(User).where(User.id == cu.id))
    db.commit()
