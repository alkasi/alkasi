"""تسجيل الدخول برقم الجوال + رمز تحقق. لا يُخزَّن رقم الجوال ولا الرمز، فقط تجزئتهما."""

import re
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from .config import get_settings
from .crypto import keyed_hash, unwrap_dek
from .db import User, get_db

_SA_MOBILE = re.compile(r"^(?:\+?966|0)?(5\d{8})$")


def normalize_phone(raw: str) -> str:
    digits = re.sub(r"[\s\-()]", "", raw)
    m = _SA_MOBILE.match(digits)
    if not m:
        raise HTTPException(422, "رقم جوال سعودي غير صحيح")
    return f"+966{m.group(1)}"


def new_otp() -> str:
    return f"{secrets.randbelow(10**6):06d}"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def issue_token(user_id: str, kind: str = "session", ttl: timedelta | None = None, **claims) -> str:
    s = get_settings()
    ttl = ttl or timedelta(days=s.session_days)
    payload = {"sub": user_id, "typ": kind, "iat": _now(), "exp": _now() + ttl, **claims}
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


def decode_token(token: str, kind: str) -> dict:
    try:
        data = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "انتهت الجلسة، سجّل دخولك من جديد")
    if data.get("typ") != kind:
        raise HTTPException(401, "رمز غير صالح")
    return data


class CurrentUser:
    def __init__(self, user: User) -> None:
        self.user = user
        self._dek: bytes | None = None

    @property
    def id(self) -> str:
        return self.user.id

    @property
    def dek(self) -> bytes:
        if self._dek is None:
            self._dek = unwrap_dek(self.user.wrapped_dek, self.user.id)
        return self._dek


def current_user(
    authorization: str = Header(default=""), db: Session = Depends(get_db)
) -> CurrentUser:
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "سجّل دخولك أولاً")
    data = decode_token(authorization.removeprefix("Bearer "), "session")
    user = db.get(User, data["sub"])
    if user is None:  # الحساب محذوف
        raise HTTPException(401, "الحساب غير موجود")
    return CurrentUser(user)
