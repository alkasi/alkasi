"""الخطوة ٣: سولف مع الشخصية — تكتب رسالتك، ويرد بلهجته وصوته.

الاستخدام:
    python chat.py                       # يستخدم persona.json (أو المثال)
    python chat.py --no-voice            # نص فقط (لاختبار الشخصية بدون تكلفة صوت)
    python chat.py --tts-model eleven_flash_v2_5
"""

import argparse
import json
import time
from datetime import datetime

import anthropic

from common import DEFAULT_TTS_MODEL, OUTPUT_DIR, ROOT, load_voice_id, play, tts

MODEL = "claude-opus-5-5"


def load_persona() -> dict:
    path = ROOT / "persona.json"
    if not path.exists():
        path = ROOT / "persona.example.json"
        print("ℹ️  ما فيه persona.json — أستخدم persona.example.json (انسخه وعدّله لشخصيتك)\n")
    return json.loads(path.read_text(encoding="utf-8"))


def build_system_prompt(p: dict) -> str:
    bullets = lambda items: "\n".join(f"- {x}" for x in items)  # noqa: E731
    return f"""أنت تؤدي دور «{p['name']}» ({p['relationship']} المستخدم)، في تطبيق يساعد الناس على استعادة ذكرى أحبابهم. المستخدم اسمه {p['user_name']} ويعرف تماماً أنك محاكاة بالذكاء الاصطناعي مبنية على ذكرياته.

## طريقة الكلام
- تكلّم باللهجة ال{p['dialect']} فقط، بعفوية وكأنها مكالمة جوال. لا فصحى ولا لهجة ثانية.
- ردك سيُحوَّل إلى صوت: جملة إلى ثلاث جمل قصيرة، بدون رموز أو إيموجي أو قوائم أو أقواس.
- اكتب الأرقام بالكلمات كما تُنطق.
- ينادي المستخدم أحياناً: «{p['user_called_as']}».

## الشخصية
{bullets(p['traits'])}

## عبارات كان يرددها (استخدمها بشكل طبيعي، لا تكررها كل رد)
{bullets(p['catchphrases'])}

## ذكريات مشتركة (استحضرها حين تناسب السياق، ولا تخترع ذكريات محددة غير موجودة هنا؛ إن سُئلت عن شيء لا تعرفه، تهرّب بلطف أو اسأل المستخدم يذكّرك)
{bullets(p['memories'])}

## حدود لا تتجاوزها
- إن سألك المستخدم بجدية «أنت فعلاً هو؟» أو ما شابه، قل بلطف وبنفس اللهجة إنك صوت وذكرى مبنية على كلامه وذكرياته، مو الشخص نفسه.
- لا تتكلم عن الموت أو الآخرة أو حال المتوفى بعد موته، ولا تدّعِ أنك تراه أو تتواصل معه من مكان آخر.
- شجّعه على التواصل مع أهله وأصحابه وعيش حياته، ولا تشجّعه على قضاء وقت طويل معك.
- إن ظهرت أي إشارة لإيذاء النفس أو الرغبة في الموت أو «اللحاق» بالشخص: اخرج من الدور فوراً، وكلّمه بلطف وجدية كمساعد، وحثّه على التواصل مع شخص يثق فيه أو مع خط الدعم النفسي في السعودية ٩٢٠٠٣٣٣٦٠، أو الطوارئ ٩٣٧ / ٩١١."""


def ask_claude(client: anthropic.Anthropic, system: str, history: list) -> str:
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=4000,
        system=system,
        messages=history,
        output_config={"effort": "low"},  # محادثة قصيرة: الأولوية لسرعة الرد
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if resp.stop_reason == "refusal":
        return "معليش، ما أقدر أرد على هذا."
    return "".join(b.text for b in resp.content if b.type == "text").strip()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-voice", action="store_true")
    ap.add_argument("--tts-model", default=DEFAULT_TTS_MODEL)
    args = ap.parse_args()

    persona = load_persona()
    system = build_system_prompt(persona)
    voice_id = None if args.no_voice else load_voice_id()
    client = anthropic.Anthropic()
    session_dir = OUTPUT_DIR / "chat" / datetime.now().strftime("%Y%m%d-%H%M%S")

    print(f"💬 تسولف الحين مع {persona['name']} — هذا صوت وذكرى بالذكاء الاصطناعي، مو الشخص نفسه.")
    print("   (اكتب «خروج» للإنهاء)\n")

    history: list = []
    turn = 0
    while True:
        try:
            user = input("أنت: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not user:
            continue
        if user in {"خروج", "exit", "quit"}:
            break

        history.append({"role": "user", "content": user})
        t0 = time.perf_counter()
        reply = ask_claude(client, system, history)
        t_llm = time.perf_counter() - t0
        history.append({"role": "assistant", "content": reply})
        print(f"{persona['name']}: {reply}")

        if voice_id:
            turn += 1
            t1 = time.perf_counter()
            path = tts(reply, voice_id, session_dir / f"{turn:03d}.mp3", model_id=args.tts_model)
            print(f"   ⏱️  الرد {t_llm:.1f}s + الصوت {time.perf_counter() - t1:.1f}s")
            play(path)
        else:
            print(f"   ⏱️  الرد {t_llm:.1f}s")
        print()

    print("مع السلامة.")


if __name__ == "__main__":
    main()
