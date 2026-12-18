"""الخطوة ٢: اختبار جودة اللهجة السعودية — نفس الجمل بكل نماذج ElevenLabs.

يولّد ملفات في output/compare/ باسم <النموذج>_<رقم الجملة>.mp3
استمع لها وقيّم كل نموذج في sheet التقييم (انظر README).
"""

import argparse
import time

from common import OUTPUT_DIR, TTS_MODELS, load_voice_id, tts

# جمل باللهجة السعودية تغطي: التحية، الحنان، المزح، الأسئلة، الأرقام والأسماء، والانفعال
TEST_SENTENCES = [
    "هلا والله، وش أخبارك يا بعد عمري؟ وحشتني والله.",
    "لا تشيل هم، كل شي بيتيسّر إن شاء الله، توكل على الله وبس.",
    "وش فيك ساكت؟ علمني وش صاير معك اليوم.",
    "تذكر يوم رحنا البر وخربت السيارة؟ قعدنا نضحك لين الفجر.",
    "يا ولدي، أهم شي صلاتك وأمك، الباقي كله يهون.",
    "الهلال لعب أمس مباراة ولا أروع، ثلاثة واحد!",
    "طيب طيب، ما عليك زود، بس انتبه لنفسك وكل زين.",
    "أنا فخور فيك، والله إنك رجّال.",
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="*", default=TTS_MODELS)
    args = ap.parse_args()

    voice_id = load_voice_id()
    out_dir = OUTPUT_DIR / "compare"
    (out_dir / "sentences.txt").parent.mkdir(parents=True, exist_ok=True)
    (out_dir / "sentences.txt").write_text(
        "\n".join(f"{i}. {s}" for i, s in enumerate(TEST_SENTENCES, 1)), encoding="utf-8"
    )

    for model in args.models:
        print(f"\n🎙️  {model}")
        for i, sentence in enumerate(TEST_SENTENCES, 1):
            t0 = time.perf_counter()
            try:
                path = tts(sentence, voice_id, out_dir / f"{model}_{i:02d}.mp3", model_id=model)
            except RuntimeError as e:
                print(f"   ✗ {i}: {e}")
                continue
            print(f"   ✓ {i}: {time.perf_counter() - t0:.1f}s → {path.name}")

    print(f"\n✅ الملفات في: {out_dir}")


if __name__ == "__main__":
    main()
