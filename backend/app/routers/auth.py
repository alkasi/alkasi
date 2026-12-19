import hmac
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..auth import issue_token, new_otp, normalize_phone
from ..config import get_settings
from ..crypto import keyed_hash, new_wrapped_dek
from ..db import OtpCode, User, get_db, new_id, utcnow

router = APIRouter(prefix="/auth", tags=["auth"])


class OtpRequest(BaseModel):
    phone: str


class OtpVerify(BaseModel):
    phone: str
    code: str


@router.post("/otp/request", status_code=204)
def request_otp(body: OtpRequest, request: Request, db: Session = Depends(get_db)):
    s = get_settings()
    phone = normalize_phone(body.phone)
    ph = keyed_hash(phone)
    recent = db.scalar(
        select(func.count()).select_from(OtpCode).where(
            OtpCode.phone_hash == ph, OtpCode.created_at > utcnow() - timedelta(minutes=10)
        )
    )
    if recent >= s.otp_max_requests_per_10min:
        raise HTTPException(429, "طلبات كثيرة، حاول بعد دقائق")
    code = new_otp()
    db.add(OtpCode(phone_hash=ph, code_hash=keyed_hash(f"otp:{ph}:{code}"),
                   expires_at=utcnow() + timedelta(seconds=s.otp_ttl_seconds)))
    db.commit()
    request.app.state.sms.send_otp(phone, code)


@router.post("/otp/verify")
def verify_otp(body: OtpVerify, db: Session = Depends(get_db)):
    s = get_settings()
    ph = keyed_hash(normalize_phone(body.phone))
    otp = db.scalars(
        select(OtpCode).where(OtpCode.phone_hash == ph, OtpCode.expires_at > utcnow())
        .order_by(OtpCode.created_at.desc())
    ).first()
    if otp is None or otp.attempts >= s.otp_max_attempts:
        raise HTTPException(401, "الرمز منتهي، اطلب رمزاً جديداً")
    otp.attempts += 1
    if not hmac.compare_digest(otp.code_hash, keyed_hash(f"otp:{ph}:{body.code.strip()}")):
        db.commit()
        raise HTTPException(401, "الرمز غير صحيح")

    # نجح التحقق: نحذف كل رموز هذا الرقم
    db.execute(delete(OtpCode).where(OtpCode.phone_hash == ph))
    user = db.scalar(select(User).where(User.phone_hash == ph))
    is_new = user is None
    if is_new:
        uid = new_id()
        user = User(id=uid, phone_hash=ph, wrapped_dek=new_wrapped_dek(uid),
                    retention_days=s.default_retention_days)
        db.add(user)
    db.commit()
    return {"token": issue_token(user.id), "is_new": is_new}
