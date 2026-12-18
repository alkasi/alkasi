"""الخدمات الخارجية: الرسائل النصية، Claude، ElevenLabs.

كل خدمة لها واجهة بسيطة حتى يمكن استبدالها في الاختبارات.
مبدأ الخصوصية: لا نرسل لأي مزود معرّف المستخدم أو رقمه، فقط النص اللازم للرد.
"""

import logging
from collections.abc import AsyncIterator

import anthropic
import httpx

from .config import get_settings

log = logging.getLogger("salif")
ELEVEN = "https://api.elevenlabs.io/v1"


# ---------- الرسائل النصية ----------
class ConsoleSms:
    """للتطوير فقط: يطبع الرمز في الطرفية. في الإنتاج: Unifonic أو Twilio وغيرها."""

    def send_otp(self, phone: str, code: str) -> None:
        print(f"[DEV SMS] رمز التحقق: {code}")


# ---------- Claude ----------
class ClaudeLLM:
    def __init__(self) -> None:
        self.client = anthropic.AsyncAnthropic()

    async def reply(self, system: str, messages: list[dict]) -> str:
        resp = await self.client.beta.messages.create(
            model=get_settings().llm_model,
            max_tokens=4000,
            system=system,
            messages=messages,
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if resp.stop_reason == "refusal":
            return "معليش، ما أقدر أرد على هذا."
        return "".join(b.text for b in resp.content if b.type == "text").strip()

    async def stream_reply(self, system: str, messages: list[dict]) -> AsyncIterator[str]:
        """يبث الرد قطعة قطعة — للمكالمات حتى يبدأ الصوت قبل اكتمال الرد."""
        async with self.client.beta.messages.stream(
            model=get_settings().llm_model,
            max_tokens=4000,
            system=system,
            messages=messages,
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        ) as stream:
            async for text in stream.text_stream:
                yield text
            final = await stream.get_final_message()
        if final.stop_reason == "refusal":
            yield " معليش، ما أقدر أرد على هذا."


# ---------- ElevenLabs ----------
class VoiceError(Exception):
    pass


class ElevenLabsVoice:
    def _headers(self) -> dict:
        key = get_settings().elevenlabs_api_key
        if not key:
            raise VoiceError("ELEVENLABS_API_KEY not configured")
        return {"xi-api-key": key}

    async def clone(self, name: str, samples: list[tuple[str, bytes, str]]) -> str:
        """samples: (اسم الملف, البايتات, نوع المحتوى). التسجيلات تمر من الذاكرة فقط."""
        files = [("files", (fn, data, ctype)) for fn, data, ctype in samples]
        async with httpx.AsyncClient(timeout=300) as c:
            r = await c.post(f"{ELEVEN}/voices/add", headers=self._headers(),
                             data={"name": name}, files=files)
        if r.status_code >= 400:
            raise VoiceError(f"clone failed: {r.status_code}")
        return r.json()["voice_id"]

    async def delete(self, voice_id: str) -> bool:
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.delete(f"{ELEVEN}/voices/{voice_id}", headers=self._headers())
        return r.status_code < 400 or r.status_code == 404

    async def transcribe(self, wav: bytes) -> str:
        """تحويل كلام المستخدم إلى نص (ElevenLabs Scribe). الصوت يمر من الذاكرة ولا يُحفظ."""
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.post(f"{ELEVEN}/speech-to-text", headers=self._headers(),
                             data={"model_id": "scribe_v1", "tag_audio_events": "false"},
                             files={"file": ("turn.wav", wav, "audio/wav")})
        if r.status_code >= 400:
            raise VoiceError(f"stt failed: {r.status_code}")
        return (r.json().get("text") or "").strip()

    async def tts_bytes(self, voice_id: str, text: str, model: str) -> bytes:
        body = {"text": text, "model_id": model}
        if model.endswith("_v2_5"):
            body["language_code"] = "ar"
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.post(f"{ELEVEN}/text-to-speech/{voice_id}",
                             headers={**self._headers(), "Accept": "audio/mpeg"},
                             params={"output_format": "mp3_22050_32"}, json=body)
        if r.status_code >= 400:
            raise VoiceError(f"tts failed: {r.status_code}")
        return r.content

    async def stream_tts(self, voice_id: str, text: str) -> AsyncIterator[bytes]:
        model = get_settings().tts_model
        body = {"text": text, "model_id": model}
        if model.endswith("_v2_5"):
            body["language_code"] = "ar"
        async with httpx.AsyncClient(timeout=120) as c:
            async with c.stream(
                "POST", f"{ELEVEN}/text-to-speech/{voice_id}/stream",
                headers={**self._headers(), "Accept": "audio/mpeg"},
                params={"output_format": "mp3_44100_128"}, json=body,
            ) as r:
                if r.status_code >= 400:
                    raise VoiceError(f"tts failed: {r.status_code}")
                async for chunk in r.aiter_bytes():
                    yield chunk
