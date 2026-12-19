"""Small Arabic sentiment lexicon (Modern Standard + common Egyptian words).

Words are stored folded (see fold_arabic) so matching ignores diacritics and
spelling variants of alef / yaa / taa-marbuta.
"""
from __future__ import annotations

import re
from typing import Dict

_DIACRITICS = re.compile("[\u0640\u064B-\u065F\u0670\u06D6-\u06ED]")
_FOLD_TABLE = str.maketrans(
    {"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي"}
)


def fold_arabic(word: str) -> str:
    """Lowercase, drop diacritics/tatweel and unify common letter variants."""
    return _DIACRITICS.sub("", word.lower()).translate(_FOLD_TABLE)


_POS_RAW = """
جميل رائع ممتاز عظيم حلو تحفه مذهل ممتع سعيد سعاده فرح فرحان محبوب احب يحب بحب اجمل
جيد حسن طيب لطيف ناجح نجاح نجح فوز فاز افضل احسن مفيد مفيده مبهر مدهش خيالي
ابداع مبدع مبدعه شكرا شكر امتنان ممنون راضي رضا مرتاح راحه سهل سهله بسيط
مشرق مشرف فخر فخور تفاؤل متفائل امل جذاب ساحر عبقري قوي ممتازه رائعه رايق
مبسوط تمام جامد كويس كويسه هايل جميله احترام صادق امين كريم شجاع نظيف نضيف
عجبني اعجبني عجبتني يعجبني مريح مرحب اهلا مرحبا بركه مبارك تهنئه تحسن تطور ازدهار انجاز متميز مميز
""".split()

_NEG_RAW = """
سيء سيئ رديء وحش فظيع مروع سيئه سيئة قبيح كريه مزعج ممل مملة حزين حزن زعلان
غضب غاضب كره اكره يكره فشل فاشل خساره خسر خاسر اسوا اسوء ضعيف سخيف تافه
مشكله مشاكل خطا خطر خطير كارثه كارثي كارثية مؤسف مؤلم الم ألم تعب تعيس تعاسه
بائس يائس احباط محبط خيبه خيبة زفت قرف مقرف عفن قذر متسخ بطيء بطئ معقد
مستحيل رفض مرفوض كذب كاذب خداع غش سرقه ظلم ظالم عنف قتل خوف خايف قلق
مخيف رعب مرعب فساد تدهور انهيار مرض ضرر
""".split()

_STRONG_POS = {fold_arabic(w) for w in "رائع ممتاز مذهل عظيم مبهر مدهش تحفه عبقري هايل".split()}
_STRONG_NEG = {fold_arabic(w) for w in "فظيع مروع كارثه كارثي كارثيه زفت قرف مقرف اسوا اسوء".split()}

POSITIVE: Dict[str, float] = {
    fold_arabic(w): (2.0 if fold_arabic(w) in _STRONG_POS else 1.3) for w in _POS_RAW
}
NEGATIVE: Dict[str, float] = {
    fold_arabic(w): (2.0 if fold_arabic(w) in _STRONG_NEG else 1.3) for w in _NEG_RAW
}
# A word that is both would be ambiguous; negative list wins nothing, drop it.
for _w in set(POSITIVE) & set(NEGATIVE):
    POSITIVE.pop(_w)
    NEGATIVE.pop(_w)

# The standalone noun "حب" is ambiguous (love vs. a pill/seed); keep clearer
# verbal forms rather than assigning positive polarity to every occurrence.
POSITIVE.pop(fold_arabic("حب"), None)

NEGATIONS = {fold_arabic(w) for w in "لا لم لن ليس ليست ما مش غير بدون عدم مو".split()}
