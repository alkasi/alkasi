"""أدوات مشتركة: استنساخ الصوت وتوليد الكلام عبر ElevenLabs REST API."""

import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")

ELEVEN_BASE = "https://api.elevenlabs.io/v1"
VOICE_ID_FILE = ROOT / "voice_id.txt"
OUTPUT_DIR = ROOT / "output"

# نماذج ElevenLabs التي تدعم العربية — نقارن بينها في compare_tts.py
TTS_MODELS = [
    "eleven_v3",              # الأحدث والأكثر تعبيراً
    "eleven_multilingual_v2",  # الأكثر ثباتاً
    "eleven_flash_v2_5",       # الأسرع (مهم للمحادثة الفورية)
]
DEFAULT_TTS_MODEL = os.getenv("TTS_MODEL", "eleven_v3")


def eleven_key() -> str:
    key = os.getenv("ELEVENLABS_API_KEY")
    if not key:
        sys.exit("❌ ELEVENLABS_API_KEY غير موجود. انسخ .env.example إلى .env وضع المفتاح.")
    return key


def clone_voice(name: str, sample_paths: list[Path], description: str = "") -> str:
    """ينشئ صوتاً مستنسخاً (Instant Voice Cloning) ويعيد voice_id."""
    files = [("files", (p.name, p.open("rb"))) for p in sample_paths]
    try:
        r = requests.post(
            f"{ELEVEN_BASE}/voices/add",
            headers={"xi-api-key": eleven_key()},
            data={"name": name, "description": description},
            files=files,
            timeout=300,
        )
    finally:
        for _, (_, fh) in files:
            fh.close()
    if not r.ok:
        sys.exit(f"❌ فشل الاستنساخ ({r.status_code}): {r.text}")
    return r.json()["voice_id"]


def load_voice_id() -> str:
    if not VOICE_ID_FILE.exists():
        sys.exit("❌ لا يوجد صوت مستنسخ بعد. شغّل أولاً: python clone_voice.py")
    return VOICE_ID_FILE.read_text().strip()


def tts(text: str, voice_id: str, out_path: Path, model_id: str = DEFAULT_TTS_MODEL) -> Path:
    """يحوّل النص إلى كلام بالصوت المستنسخ ويحفظه mp3."""
    body = {"text": text, "model_id": model_id}
    if model_id.endswith("_v2_5"):
        # فرض اللغة مدعوم فقط في نماذج v2.5 (والنماذج الأخرى ترفضه)
        body["language_code"] = "ar"
    r = requests.post(
        f"{ELEVEN_BASE}/text-to-speech/{voice_id}",
        headers={"xi-api-key": eleven_key(), "Accept": "audio/mpeg"},
        params={"output_format": "mp3_44100_128"},
        json=body,
        timeout=120,
    )
    if not r.ok:
        raise RuntimeError(f"TTS فشل ({model_id}, {r.status_code}): {r.text[:300]}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(r.content)
    return out_path


def play(path: Path) -> None:
    """يشغّل الملف الصوتي إن وُجد مشغّل على الجهاز، وإلا يطبع المسار فقط."""
    import shutil
    import subprocess

    for cmd in (["afplay"], ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"], ["mpg123", "-q"]):
        if shutil.which(cmd[0]):
            subprocess.run([*cmd, str(path)], check=False)
            return
    print(f"   (شغّل الملف يدوياً: {path})")
