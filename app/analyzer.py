"""Core text-analysis logic (no web code here).

Uses streaming counters for word/phrase statistics, langdetect for language
detection, stopwordsiso for stop-word lists, and VADER for English sentiment
(a small built-in lexicon is used for Arabic).  Everything ships inside the
pip packages, so nothing has to be downloaded at run time (important on
locked-down Windows machines).
"""
from __future__ import annotations

import heapq
import math
import re
import threading
from collections import Counter
from typing import Any, Dict, List, Optional, Set, Tuple

import stopwordsiso
from langdetect import DetectorFactory, detect_langs
from langdetect.lang_detect_exception import LangDetectException
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from .arabic_lexicon import NEGATIONS, NEGATIVE, POSITIVE, fold_arabic

DetectorFactory.seed = 0  # deterministic language detection

MAX_CHARS = 6_000_000
WORDS_PER_MINUTE = 200


class AnalysisCancelled(Exception):
    """Raised when the HTTP client cancels a running analysis."""


def _check_cancel(cancel_event: Optional[threading.Event]) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise AnalysisCancelled("Analysis cancelled by client.")

# ---------------------------------------------------------------- regexes
_DIACRITICS = re.compile("[\u0640\u064B-\u065F\u0670\u06D6-\u06ED]")
_ALL_TOKEN = re.compile(r"\w+(?:['\u2019\-]\w+)*", re.UNICODE)
_LETTER_TOKEN = re.compile(r"[^\W\d_]+(?:['\u2019\-][^\W\d_]+)*", re.UNICODE)
_SENT_SPLIT = re.compile(
    r"(?<=[.!?\u061F\u2026])\s+"
    r"|(?<=[.!?\u061F\u2026][\"\u201D\u2019)\]])\s+"
    r"|\n+"
)
_ABBREVIATION_PERIODS = re.compile(
    r"(?i)\b(?:dr|mr|mrs|ms|prof|sr|jr|st|vs|etc|e\.g|i\.e|p\.m|a\.m)\.(?=\s|$)"
)
_ABBREVIATION_MARK = "\uE000"
_ARABIZI_MARKER = re.compile(r"(?i)(?<=[a-z])(?:2|3|5|6|7|8|9)(?=[a-z])")
_PARA_SPLIT = re.compile(r"\n\s*\n")
_CLAUSE_SPLIT = re.compile(
    r"[.!?\u061F\u2026,;:\u060C\u061B()\[\]{}\"\u201C\u201D\u00AB\u00BB\n\u2014\u2013]+"
)
_ARABIC_LETTER = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")
_LATIN_LETTER = re.compile(r"[A-Za-z\u00C0-\u024F]")

LANGUAGE_NAMES: Dict[str, Tuple[str, str]] = {
    "ar": ("العربية", "Arabic"), "en": ("الإنجليزية", "English"),
    "fr": ("الفرنسية", "French"), "de": ("الألمانية", "German"),
    "es": ("الإسبانية", "Spanish"), "it": ("الإيطالية", "Italian"),
    "pt": ("البرتغالية", "Portuguese"), "ru": ("الروسية", "Russian"),
    "tr": ("التركية", "Turkish"), "fa": ("الفارسية", "Persian"),
    "ur": ("الأردية", "Urdu"), "hi": ("الهندية", "Hindi"),
    "zh-cn": ("الصينية", "Chinese"), "zh-tw": ("الصينية", "Chinese"),
    "ja": ("اليابانية", "Japanese"), "ko": ("الكورية", "Korean"),
    "nl": ("الهولندية", "Dutch"), "sv": ("السويدية", "Swedish"),
    "pl": ("البولندية", "Polish"), "he": ("العبرية", "Hebrew"),
    "id": ("الإندونيسية", "Indonesian"), "el": ("اليونانية", "Greek"),
    "uk": ("الأوكرانية", "Ukrainian"), "vi": ("الفيتنامية", "Vietnamese"),
    "th": ("التايلاندية", "Thai"),
}

_vader: Optional[SentimentIntensityAnalyzer] = None


def _get_vader() -> SentimentIntensityAnalyzer:
    global _vader
    if _vader is None:
        _vader = SentimentIntensityAnalyzer()
    return _vader


# ------------------------------------------------------------ small helpers
def strip_diacritics(text: str) -> str:
    return _DIACRITICS.sub("", text)


def split_sentences(text: str) -> List[str]:
    def protect_abbreviation(match):
        abbr = match.group(0)[:-1].casefold()
        following = text[match.end():]
        starts_capitalized = re.match(r"\s+[A-Z]", following) is not None
        if abbr in {"p.m", "a.m", "etc", "vs"} and starts_capitalized:
            return match.group(0)
        return match.group(0)[:-1] + _ABBREVIATION_MARK

    protected = _ABBREVIATION_PERIODS.sub(protect_abbreviation, text)
    parts = _SENT_SPLIT.split(protected)
    return [p.replace(_ABBREVIATION_MARK, ".").strip()
            for p in parts if p and re.search(r"\w", p)]


def count_paragraphs(text: str) -> int:
    return len([p for p in _PARA_SPLIT.split(text) if re.search(r"\w", p)])


def letter_tokens(text: str) -> List[str]:
    return [t.lower() for t in _LETTER_TOKEN.findall(strip_diacritics(text))]


# ------------------------------------------------------------- language
def detect_language(text: str) -> Dict[str, Any]:
    total = sum(1 for c in text if c.isalpha())
    result: Dict[str, Any] = {
        "code": "unknown", "name_ar": "غير معروفة", "name_en": "Unknown",
        "confidence": 0.0, "script": "unknown", "alternatives": [],
        "reliable": False,
    }
    if total < 3:
        return result

    arabic = sum(1 for _ in _ARABIC_LETTER.finditer(text))
    latin = sum(1 for _ in _LATIN_LETTER.finditer(text))
    if arabic / total >= 0.5:
        result["script"] = "arabic"
    elif latin / total >= 0.5:
        result["script"] = "latin"
    else:
        result["script"] = "other"

    if result["script"] == "latin":
        has_arabizi_marker = any(
            _ARABIZI_MARKER.search(match.group(0).lower())
            for match in _ALL_TOKEN.finditer(text)
        )
        if has_arabizi_marker:
            result.update(
                code="ar", name_ar=LANGUAGE_NAMES["ar"][0],
                name_en="Arabic (Arabizi)", confidence=0.8,
                script="arabizi", reliable=False, alternatives=[],
            )
            return result

    try:
        guesses = detect_langs(text[:20000])
    except LangDetectException:
        return result
    if not guesses:
        return result

    best = guesses[0]
    names = LANGUAGE_NAMES.get(best.lang, (best.lang, best.lang))
    result.update(
        code=best.lang, name_ar=names[0], name_en=names[1],
        confidence=round(best.prob, 3),
        # very short texts give unreliable guesses
        reliable=total >= 20 and best.prob >= 0.7,
        alternatives=[
            {"code": g.lang, "confidence": round(g.prob, 3)} for g in guesses[1:3]
        ],
    )
    return result


# ------------------------------------------------------------ stop words
def get_stopwords(lang_code: str) -> Set[str]:
    base = lang_code.split("-")[0]
    if lang_code != "unknown" and stopwordsiso.has_lang(base):
        words = set(stopwordsiso.stopwords(base))
    else:
        words = set(stopwordsiso.stopwords("en")) | set(stopwordsiso.stopwords("ar"))
    return {strip_diacritics(w).lower() for w in words}


def _make_stop_checker(stop: Set[str]):
    folded = {fold_arabic(w) for w in stop}

    def is_stop(token: str) -> bool:
        if token in stop:
            return True
        f = fold_arabic(token)
        if f in folded:
            return True
        # Arabic conjunction glued to the word, e.g. "وأنا" -> "انا"
        return len(f) > 2 and f[0] in "وف" and f[1:] in folded

    return is_stop


# ------------------------------------------------------------- keywords
def extract_keywords(
    text: str, is_stop, limit: int = 10,
    cancel_event: Optional[threading.Event] = None,
) -> List[Dict[str, Any]]:
    """RAKE-style keyword/phrase extraction (language independent)."""
    freq: Counter[str] = Counter()
    degree: Counter[str] = Counter()
    counts: Counter[Tuple[str, ...]] = Counter()

    def add_phrase(phrase: Tuple[str, ...]) -> None:
        counts[phrase] += 1
        for word in phrase:
            freq[word] += 1
            degree[word] += len(phrase)

    def process_clause(clause: str) -> None:
        run: List[str] = []
        previous: Optional[str] = None
        long_run = False
        for idx, match in enumerate(_LETTER_TOKEN.finditer(strip_diacritics(clause))):
            if idx % 1024 == 0:
                _check_cancel(cancel_event)
            token = match.group(0).lower()
            if len(token) < 2 or is_stop(token):
                if run:
                    add_phrase(tuple(run))
                    run.clear()
                previous = None
                long_run = False
                continue
            if long_run:
                add_phrase((previous, token))
                previous = token
            else:
                run.append(token)
                if len(run) == 4:
                    add_phrase((run[0], run[1]))
                    add_phrase((run[1], run[2]))
                    add_phrase((run[2], run[3]))
                    previous = run[3]
                    run.clear()
                    long_run = True
        if run:
            add_phrase(tuple(run))

    start = 0
    for delimiter in _CLAUSE_SPLIT.finditer(text):
        _check_cancel(cancel_event)
        process_clause(text[start:delimiter.start()])
        start = delimiter.end()
    process_clause(text[start:])
    if not counts:
        return []

    word_score = {w: degree[w] / freq[w] for w in freq}
    scored = heapq.nsmallest(
        limit,
        ((sum(word_score[w] for w in phrase) * (1 + math.log(count)), phrase, count)
         for phrase, count in counts.items()),
        key=lambda item: (-item[0], -item[2], item[1]),
    )
    return [
        {"keyword": " ".join(p), "score": round(s, 2), "count": c}
        for s, p, c in scored[:limit]
    ]


# ------------------------------------------------------------ sentiment
def _label(score: float) -> str:
    if score >= 0.05:
        return "positive"
    if score <= -0.05:
        return "negative"
    return "neutral"


_AR_PREFIXES = ("وال", "بال", "لل", "كال", "فال", "ال", "و", "ب", "ل", "ف")
_AR_SUFFIXES = ("ا", "ه", "ان", "ين", "ون", "ات", "ها")


def _lex_weight(tok: str) -> float:
    """Signed lexicon weight for a folded Arabic token (0 if unknown)."""
    def direct(t: str) -> float:
        return POSITIVE.get(t) or -NEGATIVE.get(t, 0.0)

    w = direct(tok)
    if w:
        return w
    stems = [tok]
    for pre in _AR_PREFIXES:
        if tok.startswith(pre) and len(tok) - len(pre) >= 2:
            stems.append(tok[len(pre):])
    for stem in list(stems):
        for suf in _AR_SUFFIXES:
            if stem.endswith(suf) and len(stem) - len(suf) >= 2:
                stems.append(stem[: -len(suf)])
    for stem in stems[1:]:
        w = direct(stem)
        if w:
            return w
    return 0.0


def _arabic_sentence_score(
    sentence: str, cancel_event: Optional[threading.Event] = None,
) -> Tuple[float, int]:
    matches = iter(_LETTER_TOKEN.finditer(strip_diacritics(sentence)))
    current_match = next(matches, None)
    following_match = next(matches, None)
    current = fold_arabic(current_match.group(0).lower()) if current_match else None
    following = fold_arabic(following_match.group(0).lower()) if following_match else None
    total, hits = 0.0, 0
    negation_remaining = 0
    i = 0
    while current is not None:
        if i % 1024 == 0:
            _check_cancel(cancel_event)
        tok = current
        if tok in NEGATIONS:
            if not (tok == "ما" and following in {"اجمل", "احلي", "اروع"}):
                negation_remaining = 3
        else:
            weight = _lex_weight(tok)
            if weight:
                hits += 1
                if negation_remaining:
                    weight = -weight * 0.8
                    negation_remaining = 0
                total += weight
            elif negation_remaining:
                negation_remaining -= 1
        current_match = following_match
        following_match = next(matches, None)
        current = following
        following = fold_arabic(following_match.group(0).lower()) if following_match else None
        i += 1
    return total / math.sqrt(total * total + 15) if total else 0.0, hits


_ARABIZI_POSITIVE = {
    "ba7eb": 1.8, "ba7ib": 1.8, "b7eb": 1.8, "bahib": 1.8,
    "3agabni": 1.5, "3agabny": 1.5, "7elw": 1.3, "helw": 1.3,
    "gamed": 1.5, "gameel": 1.3,
}
_ARABIZI_NEGATIVE = {"wa7esh": 1.6, "we7esh": 1.6, "seye2": 1.4, "baye5": 1.4}
_ARABIZI_NEGATIONS = {"mesh", "mish", "msh", "m4", "la", "ma"}
_ARABIZI_STOPWORDS = {
    "ana", "enta", "enti", "ehna", "howa", "heya", "el", "al", "da", "di",
    "dol", "fi", "men", "min", "3ala", "ala", "w", "we", "ya", "b", "lel",
}


def _arabizi_sentence_score(
    sentence: str, cancel_event: Optional[threading.Event] = None,
) -> Tuple[float, int]:
    toks = [t.lower() for t in _ALL_TOKEN.findall(sentence)]
    total, hits, negate_next = 0.0, 0, False
    for i, tok in enumerate(toks):
        if i % 1024 == 0:
            _check_cancel(cancel_event)
        if tok in _ARABIZI_NEGATIONS:
            negate_next = True
            continue
        weight = _ARABIZI_POSITIVE.get(tok, 0.0) - _ARABIZI_NEGATIVE.get(tok, 0.0)
        if weight:
            hits += 1
            if negate_next:
                weight = -weight * 0.8
            total += weight
            negate_next = False
        elif negate_next and tok not in _ARABIZI_STOPWORDS:
            negate_next = False
    return total / math.sqrt(total * total + 15) if total else 0.0, hits


def _vader_chunks(sentence: str, words_per_chunk: int = 10) -> List[str]:
    """Bound VADER's quadratic punctuation/negation work for unpunctuated input."""
    chunks = []
    start = None
    count = 0
    for match in re.finditer(r"\S+", sentence):
        if start is None:
            start = match.start()
        count += 1
        if count == words_per_chunk:
            chunks.append(sentence[start:match.end()])
            start, count = None, 0
    if start is None:
        return chunks or [sentence]
    chunks.append(sentence[start:])
    return chunks if len(chunks) > 1 else [sentence]


def analyze_sentiment(
    sentences: List[str], language: Dict[str, Any],
    cancel_event: Optional[threading.Event] = None,
) -> Dict[str, Any]:
    code, script = language["code"], language["script"]
    scores: List[float] = []
    hits = 0
    approximate = False

    if script == "arabic":
        method = "Arabic lexicon (built-in)"
        for s in sentences:
            _check_cancel(cancel_event)
            sc, h = _arabic_sentence_score(s, cancel_event)
            scores.append(sc)
            hits += h
    elif script == "arabizi":
        method = "Arabizi lexicon (built-in, approximate)"
        approximate = True
        for s in sentences:
            _check_cancel(cancel_event)
            sc, h = _arabizi_sentence_score(s, cancel_event)
            scores.append(sc)
            hits += h
    elif code == "en" or script == "latin":
        method = "VADER"
        vader = _get_vader()
        lex = vader.lexicon
        for s in sentences:
            for chunk in _vader_chunks(s):
                _check_cancel(cancel_event)
                scores.append(vader.polarity_scores(chunk)["compound"])
                hits += sum(1 for t in letter_tokens(chunk) if t in lex)
        approximate = code != "en"
        if approximate and hits == 0:
            return _unsupported(code)
    else:
        return _unsupported(code)

    if not scores:
        return _unsupported(code)

    overall = sum(scores) / len(scores)
    labels = [_label(s) for s in scores]
    n = len(scores)
    note = ""
    if hits == 0:
        note = "No known sentiment words were found, so the result is probably neutral."
    elif approximate:
        note = "The text is not English, so this score is approximate."
    return {
        "supported": True,
        "method": method,
        "label": _label(overall),
        "score": round(overall, 3),
        "positive_sentences": labels.count("positive"),
        "negative_sentences": labels.count("negative"),
        "neutral_sentences": labels.count("neutral"),
        "positive_percent": round(100 * labels.count("positive") / n, 1),
        "negative_percent": round(100 * labels.count("negative") / n, 1),
        "neutral_percent": round(100 * labels.count("neutral") / n, 1),
        "sentiment_words_found": hits,
        "note": note,
    }


def _unsupported(code: str) -> Dict[str, Any]:
    return {
        "supported": False, "method": None, "label": "unsupported", "score": 0.0,
        "positive_sentences": 0, "negative_sentences": 0, "neutral_sentences": 0,
        "positive_percent": 0.0, "negative_percent": 0.0, "neutral_percent": 0.0,
        "sentiment_words_found": 0,
        "note": "Sentiment analysis is available for English and Arabic only.",
    }


# ------------------------------------------------------------- main entry
def analyze(
    text: str,
    top_n: int = 10,
    keyword_n: int = 10,
    include_stopwords: bool = False,
    cancel_event: Optional[threading.Event] = None,
) -> Dict[str, Any]:
    _check_cancel(cancel_event)
    if text is None or not text.strip():
        raise ValueError("The text is empty. Type or paste some text first.")
    if len(text) > MAX_CHARS:
        raise ValueError(f"The text is too long (maximum {MAX_CHARS:,} characters).")
    top_n = max(1, min(int(top_n), 100))
    keyword_n = max(1, min(int(keyword_n), 100))

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    clean = strip_diacritics(text)

    sentences = split_sentences(text)
    _check_cancel(cancel_event)
    language = detect_language(text)
    stop = get_stopwords(language["code"])
    if language["script"] == "arabizi":
        stop.update(_ARABIZI_STOPWORDS)
    is_stop = _make_stop_checker(stop)

    word_count = 0
    total_word_length = 0
    unique_words: Set[str] = set()
    for idx, match in enumerate(_ALL_TOKEN.finditer(clean)):
        if idx % 4096 == 0:
            _check_cancel(cancel_event)
        token = match.group(0).lower()
        word_count += 1
        total_word_length += len(token)
        unique_words.add(token)
    avg_len = total_word_length / word_count if word_count else 0.0
    stats = {
        "characters": len(text),
        "characters_no_spaces": len(re.sub(r"\s", "", text)),
        "words": word_count,
        "unique_words": len(unique_words),
        "sentences": len(sentences),
        "paragraphs": count_paragraphs(text),
        "avg_word_length": round(avg_len, 2),
        "avg_sentence_length": round(word_count / len(sentences), 2) if sentences else 0.0,
        "lexical_diversity": round(len(unique_words) / word_count, 3) if word_count else 0.0,
        "reading_time_seconds": round(word_count / WORDS_PER_MINUTE * 60),
    }

    candidate_counts: Counter[str] = Counter()
    total_c = 0
    for idx, match in enumerate(_LETTER_TOKEN.finditer(clean)):
        if idx % 1024 == 0:
            _check_cancel(cancel_event)
        token = match.group(0).lower()
        if len(token) >= 2 and (include_stopwords or not is_stop(token)):
            candidate_counts[token] += 1
            total_c += 1
    total_c = total_c or 1
    top_words = [
        {"word": w, "count": c, "percent": round(100 * c / total_c, 2)}
        for w, c in candidate_counts.most_common(top_n)
    ]

    bigram_counts: Counter[str] = Counter()
    start = 0
    pair_count = 0
    for delimiter in _CLAUSE_SPLIT.finditer(text):
        clause = strip_diacritics(text[start:delimiter.start()])
        start = delimiter.end()
        previous = None
        for match in _LETTER_TOKEN.finditer(clause):
            token = match.group(0).lower()
            if previous is not None:
                pair_count += 1
                if pair_count % 1024 == 0:
                    _check_cancel(cancel_event)
                if (len(previous) >= 2 and len(token) >= 2
                        and not is_stop(previous) and not is_stop(token)):
                    bigram_counts[f"{previous} {token}"] += 1
            previous = token
    clause = strip_diacritics(text[start:])
    previous = None
    for match in _LETTER_TOKEN.finditer(clause):
        token = match.group(0).lower()
        if previous is not None:
            pair_count += 1
            if pair_count % 1024 == 0:
                _check_cancel(cancel_event)
            if (len(previous) >= 2 and len(token) >= 2
                    and not is_stop(previous) and not is_stop(token)):
                bigram_counts[f"{previous} {token}"] += 1
        previous = token
    top_bigrams = [
        {"phrase": p, "count": c}
        for p, c in bigram_counts.most_common(top_n) if c > 1
    ]

    return {
        "stats": stats,
        "language": language,
        "top_words": top_words,
        "top_bigrams": top_bigrams,
        "keywords": extract_keywords(text, is_stop, keyword_n, cancel_event),
        "sentiment": analyze_sentiment(sentences, language, cancel_event),
    }
