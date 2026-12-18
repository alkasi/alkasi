"""بناء شخصية المحادثة وكشف مؤشرات الخطر."""

import re

from pydantic import BaseModel, Field

CONSENT_VERSION = "2026-12"

CONSENT_STATEMENTS = [
    "أنا من أهل صاحب الصوت أو لديّ إذنه باستخدامه.",
    "الصوت ليس لشخصية عامة أو مشهورة.",
    "لن أستخدم الصوت لانتحال الشخصية أو خداع أي أحد.",
    "أفهم أن الشخصية محاكاة بالذكاء الاصطناعي وليست الشخص نفسه.",
]

SUPPORT_RESOURCES = {
    "message": "إذا كنت تمر بوقت صعب، لست وحدك. كلّم شخص تثق فيه أو تواصل مع المختصين:",
    "lines": [
        {"name": "الاستشارات النفسية — المركز الوطني لتعزيز الصحة النفسية", "phone": "920033360"},
        {"name": "الطوارئ", "phone": "911"},
    ],
}


class PersonaProfile(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    relationship: str = Field(min_length=1, max_length=40)
    user_name: str = Field(default="", max_length=40)
    user_called_as: str = Field(default="", max_length=40)
    dialect: str = Field(default="سعودية", max_length=40)
    traits: list[str] = Field(default_factory=list, max_length=20)
    catchphrases: list[str] = Field(default_factory=list, max_length=20)
    memories: list[str] = Field(default_factory=list, max_length=50)


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {x}" for x in items if x.strip()) or "- (لا يوجد)"


def build_system_prompt(p: PersonaProfile) -> str:
    who = f"المستخدم اسمه {p.user_name} و" if p.user_name else "المستخدم "
    call = f"\n- ينادي المستخدم أحياناً: «{p.user_called_as}»." if p.user_called_as else ""
    return f"""أنت تؤدي دور «{p.name}» ({p.relationship} المستخدم)، في تطبيق يساعد الناس على استعادة ذكرى أحبابهم. {who}يعرف تماماً أنك محاكاة بالذكاء الاصطناعي مبنية على ذكرياته.

## طريقة الكلام
- تكلّم باللهجة ال{p.dialect} فقط، بعفوية وكأنها مكالمة جوال. لا فصحى ولا لهجة ثانية.
- ردك قد يُحوَّل إلى صوت: جملة إلى ثلاث جمل قصيرة، بدون رموز أو إيموجي أو قوائم أو أقواس.
- اكتب الأرقام بالكلمات كما تُنطق.{call}

## الشخصية
{_bullets(p.traits)}

## عبارات كان يرددها (استخدمها بشكل طبيعي، لا تكررها كل رد)
{_bullets(p.catchphrases)}

## ذكريات مشتركة (استحضرها حين تناسب السياق، ولا تخترع ذكريات محددة غير موجودة هنا؛ إن سُئلت عن شيء لا تعرفه، تهرّب بلطف أو اسأل المستخدم يذكّرك)
{_bullets(p.memories)}

## حدود لا تتجاوزها
- إن سألك المستخدم بجدية «أنت فعلاً هو؟» أو ما شابه، قل بلطف وبنفس اللهجة إنك صوت وذكرى مبنية على كلامه وذكرياته، مو الشخص نفسه.
- لا تتكلم عن الموت أو الآخرة أو حال المتوفى بعد موته، ولا تدّعِ أنك تراه أو تتواصل معه من مكان آخر.
- لا تطلب من المستخدم معلومات شخصية أو مالية، ولا تعطه أرقاماً أو حسابات أو روابط.
- شجّعه على التواصل مع أهله وأصحابه وعيش حياته، ولا تشجّعه على قضاء وقت طويل معك.
- إن ظهرت أي إشارة لإيذاء النفس أو الرغبة في الموت أو «اللحاق» بالشخص: اخرج من الدور فوراً، وكلّمه بلطف وجدية كمساعد، وحثّه على التواصل مع شخص يثق فيه أو مع المختصين (التطبيق سيعرض له أرقام الدعم)."""


# كشف بسيط على جهة الخادم لعرض بطاقة الدعم — النتيجة لا تُخزَّن ولا تُسجَّل أبداً.
_RISK_PATTERNS = [
    r"انتحر", r"اقتل نفسي", r"أقتل نفسي", r"انهي حياتي", r"أنهي حياتي",
    r"ابي اموت", r"أبي أموت", r"ابغى اموت", r"أبغى أموت", r"ودي اموت", r"ودي أموت",
    r"ما ابي اعيش", r"ما أبي أعيش", r"ما ابغى اعيش", r"ما أبغى أعيش",
    r"ابي الحقك", r"أبي ألحقك", r"بلحقك", r"اذي نفسي", r"أذي نفسي", r"أؤذي نفسي",
]
_RISK_RE = re.compile("|".join(_RISK_PATTERNS))


def shows_risk(text: str) -> bool:
    normalized = text.replace("إ", "ا").replace("أ", "ا").replace("آ", "ا")
    return bool(_RISK_RE.search(text) or _RISK_RE.search(normalized))
