"""الخطوة ١: استنساخ الصوت من تسجيلات في مجلد samples/.

الاستخدام:
    python clone_voice.py            # يستخدم كل الملفات الصوتية في samples/
    python clone_voice.py --name "أبوي"
"""

import argparse

from common import ROOT, VOICE_ID_FILE, clone_voice

AUDIO_EXT = {".mp3", ".m4a", ".wav", ".ogg", ".opus", ".aac", ".flac"}

CONSENT_TEXT = """
⚠️  إقرار قبل الاستنساخ:
   - أنا من أهل صاحب الصوت أو لديّ إذنه باستخدامه.
   - الصوت ليس لشخصية عامة أو مشهورة.
   - لن أستخدم الصوت المولَّد لانتحال الشخصية أو خداع أي أحد.
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="persona-voice", help="اسم الصوت في حساب ElevenLabs")
    args = ap.parse_args()

    samples = sorted(p for p in (ROOT / "samples").iterdir() if p.suffix.lower() in AUDIO_EXT)
    if not samples:
        raise SystemExit("❌ ضع تسجيلات الصوت في poc/samples/ (يفضّل ١-٣ دقائق نظيفة بدون ضوضاء).")

    print("📂 التسجيلات:")
    for p in samples:
        print(f"   - {p.name} ({p.stat().st_size // 1024} KB)")

    print(CONSENT_TEXT)
    if input("اكتب «أقر» للمتابعة: ").strip() != "أقر":
        raise SystemExit("تم الإلغاء.")

    voice_id = clone_voice(args.name, samples, description="Saudi Arabic voice - grief PoC")
    VOICE_ID_FILE.write_text(voice_id)
    print(f"✅ تم الاستنساخ. voice_id = {voice_id} (محفوظ في voice_id.txt)")
    print("   الخطوة التالية: python compare_tts.py")


if __name__ == "__main__":
    main()
