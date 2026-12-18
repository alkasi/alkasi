import base64
import os
import secrets

os.environ.setdefault("MASTER_KEY", base64.b64encode(secrets.token_bytes(32)).decode())
os.environ.setdefault("JWT_SECRET", secrets.token_urlsafe(32))
os.environ.setdefault("PHONE_HMAC_KEY", secrets.token_urlsafe(32))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import create_app  # noqa: E402
from app.services import VoiceError  # noqa: E402


class FakeSms:
    def __init__(self):
        self.codes: dict[str, str] = {}

    def send_otp(self, phone, code):
        self.codes[phone] = code


class FakeLLM:
    def __init__(self):
        self.calls: list[tuple[str, list]] = []
        self.answer = "هلا والله يا بعد عمري"

    async def reply(self, system, messages):
        self.calls.append((system, messages))
        return self.answer

    async def stream_reply(self, system, messages):
        self.calls.append((system, messages))
        for piece in ["هلا والله", " يا بعد عمري. ", "وش أخبارك", " اليوم؟"]:
            yield piece


class FakeVoice:
    def __init__(self):
        self.voices: set[str] = set()
        self.deleted: list[str] = []
        self.spoken: list[str] = []
        self.fail_delete = False
        self.heard = "هلا يبه"
        self.transcribed = 0
        self._n = 0

    async def clone(self, name, samples):
        self._n += 1
        vid = f"voice{self._n}"
        self.voices.add(vid)
        return vid

    async def delete(self, voice_id):
        if self.fail_delete:
            return False
        self.voices.discard(voice_id)
        self.deleted.append(voice_id)
        return True

    async def transcribe(self, wav):
        assert wav[:4] == b"RIFF"
        self.transcribed += 1
        return self.heard

    async def tts_bytes(self, voice_id, text, model):
        self.spoken.append(text)
        return b"ID3" + text.encode()

    async def stream_tts(self, voice_id, text):
        if voice_id not in self.voices:
            raise VoiceError("unknown")
        self.spoken.append(text)
        yield b"ID3fake-mp3"


@pytest.fixture
def env(tmp_path):
    db_file = tmp_path / "test.db"
    fakes = {"llm": FakeLLM(), "voice": FakeVoice(), "sms": FakeSms()}
    app = create_app(**fakes, database_url=f"sqlite:///{db_file}", background=False)
    with TestClient(app) as client:
        yield {"client": client, "db_file": db_file, **fakes}


def login(env, phone="0551234567") -> dict:
    c = env["client"]
    assert c.post("/auth/otp/request", json={"phone": phone}).status_code == 204
    code = env["sms"].codes["+966" + phone[-9:]]
    r = c.post("/auth/otp/verify", json={"phone": phone, "code": code})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


PROFILE = {
    "name": "أبو فهد",
    "relationship": "أبوي",
    "user_name": "فهد",
    "traits": ["حنون"],
    "catchphrases": ["توكل على الله"],
    "memories": ["رحلة البر السرية في الشتاء"],
}


def make_persona(env, headers) -> str:
    c = env["client"]
    consent = c.get("/personas/consent").json()
    r = c.post("/personas", headers=headers, json={
        "profile": PROFILE, "consent_version": consent["version"], "consent_accepted": True})
    assert r.status_code == 201, r.text
    return r.json()["id"]
