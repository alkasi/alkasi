import base64
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # مفتاح التشفير الرئيسي (KEK): يغلّف مفتاح كل مستخدم. base64 لـ 32 بايت.
    master_key: str
    jwt_secret: str
    # يُستخدم لتجزئة رقم الجوال، فلا نخزّن الرقم نفسه أبداً
    phone_hmac_key: str

    database_url: str = "sqlite:///./dev.db"
    elevenlabs_api_key: str = ""
    tts_model: str = "eleven_v3"
    llm_model: str = "claude-opus-5-5"
    sms_provider: str = "console"

    session_days: int = 30
    otp_ttl_seconds: int = 300
    otp_max_attempts: int = 5
    otp_max_requests_per_10min: int = 3
    speak_token_ttl_seconds: int = 600
    default_retention_days: int = 90
    max_voice_upload_mb: int = 25
    max_history_messages: int = 20

    # المكالمات الصوتية
    call_tts_model: str = "eleven_flash_v2_5"  # الأسرع، مهم لزمن الاستجابة
    call_reminder_minutes: int = 15
    call_max_minutes: int = 30
    call_max_utterance_seconds: int = 60

    @property
    def master_key_bytes(self) -> bytes:
        key = base64.b64decode(self.master_key)
        if len(key) != 32:
            raise ValueError("MASTER_KEY must be base64 of exactly 32 bytes")
        return key


@lru_cache
def get_settings() -> Settings:
    return Settings()
