"""تشفير بيانات كل مستخدم بمفتاح خاص فيه (envelope encryption).

- لكل مستخدم مفتاح بيانات (DEK) عشوائي، مخزّن مغلّفاً (مشفّراً) بالمفتاح الرئيسي (KEK).
- المحادثات والذكريات تُشفّر بالـ DEK مع ربطها (AAD) بمعرّف المستخدم والسجل،
  فلا يمكن نقل نص مشفّر من مستخدم لآخر.
- حذف الحساب يحذف الـ DEK، فتصبح أي نسخة متبقية من البيانات غير قابلة للقراءة (crypto-shredding).
"""

import hashlib
import hmac
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .config import get_settings

_NONCE = 12


def _seal(key: bytes, data: bytes, aad: str) -> bytes:
    nonce = os.urandom(_NONCE)
    return nonce + AESGCM(key).encrypt(nonce, data, aad.encode())


def _open(key: bytes, blob: bytes, aad: str) -> bytes:
    return AESGCM(key).decrypt(blob[:_NONCE], blob[_NONCE:], aad.encode())


def new_wrapped_dek(user_id: str) -> bytes:
    dek = AESGCM.generate_key(bit_length=256)
    return _seal(get_settings().master_key_bytes, dek, f"dek:{user_id}")


def unwrap_dek(wrapped: bytes, user_id: str) -> bytes:
    return _open(get_settings().master_key_bytes, wrapped, f"dek:{user_id}")


def encrypt(dek: bytes, text: str, aad: str) -> bytes:
    return _seal(dek, text.encode(), aad)


def decrypt(dek: bytes, blob: bytes, aad: str) -> str:
    return _open(dek, blob, aad).decode()


def keyed_hash(value: str) -> str:
    """تجزئة ذات مفتاح (للجوال ورموز التحقق) — لا يمكن عكسها بدون المفتاح."""
    key = get_settings().phone_hmac_key.encode()
    return hmac.new(key, value.encode(), hashlib.sha256).hexdigest()
