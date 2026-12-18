"""يولّد مفاتيح عشوائية لملف .env:  python -m app.keys"""

import base64
import secrets

if __name__ == "__main__":
    print(f"MASTER_KEY={base64.b64encode(secrets.token_bytes(32)).decode()}")
    print(f"JWT_SECRET={secrets.token_urlsafe(48)}")
    print(f"PHONE_HMAC_KEY={secrets.token_urlsafe(48)}")
