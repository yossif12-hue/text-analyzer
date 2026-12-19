import pytest

from app.analyzer import (analyze, detect_language, split_sentences,
                          strip_diacritics)

EN = ("I absolutely love this product! It is great and wonderful. "
      "But the delivery was terrible and slow. Great product, great price.")
AR = "هذا المنتج رائع جدا وأنا سعيد به. لكن الخدمة سيئة وبطيئة. المنتج ليس جميلا. الحياة جميلة والمنتج رائع."


def test_counts_english():
    r = analyze(EN)
    assert r["stats"]["sentences"] == 4
    assert r["stats"]["words"] == 21
    assert r["stats"]["paragraphs"] == 1


def test_counts_arabic_sentences_question_mark():
    assert len(split_sentences("كيف حالك؟ أنا بخير. شكرا!")) == 3


def test_decimal_numbers_do_not_split():
    assert len(split_sentences("The price is 3.5 dollars. Fine.")) == 2


def test_language_detection():
    assert analyze(EN)["language"]["code"] == "en"
    assert analyze(AR)["language"]["code"] == "ar"
    assert analyze("Ceci est une phrase en français pour tester la détection.")["language"]["code"] == "fr"


def test_language_too_short():
    assert detect_language("a")["code"] == "unknown"
    assert detect_language("123 456")["code"] == "unknown"


def test_top_words_exclude_stopwords():
    words = [w["word"] for w in analyze(EN)["top_words"]]
    assert "product" in words and "the" not in words and "is" not in words
    with_stop = [w["word"] for w in analyze(EN, include_stopwords=True)["top_words"]]
    assert "the" in with_stop or "is" in with_stop


def test_top_n_respected():
    assert len(analyze(EN, top_n=3)["top_words"]) == 3


def test_arabic_diacritics_are_ignored():
    assert strip_diacritics("مُحَمَّد") == "محمد"
    r = analyze("الكِتَابُ جميل. الكتاب مفيد. الكتاب رائع.")
    top = {w["word"]: w["count"] for w in r["top_words"]}
    assert top.get("الكتاب") == 3


def test_keywords():
    kws = [k["keyword"] for k in analyze(EN)["keywords"]]
    assert kws and "product" in " ".join(kws)


def test_sentiment_english():
    assert analyze("I love this, it is wonderful and amazing!")["sentiment"]["label"] == "positive"
    assert analyze("This is awful, terrible and disgusting.")["sentiment"]["label"] == "negative"
    assert analyze("The table is made of wood.")["sentiment"]["label"] == "neutral"


def test_sentiment_arabic_and_negation():
    assert analyze("هذا الفيلم رائع وممتع جدا")["sentiment"]["label"] == "positive"
    assert analyze("الخدمة سيئة والتجربة فظيعة")["sentiment"]["label"] == "negative"
    assert analyze("المنتج ليس جيدا")["sentiment"]["label"] == "negative"


def test_sentiment_unsupported_language():
    s = analyze("Dies ist ein neutraler deutscher Satz über das Wetter heute.")["sentiment"]
    assert s["supported"] is False or s["label"] == "neutral"
    assert analyze("Это очень длинное русское предложение про погоду.")["sentiment"]["supported"] is False


@pytest.mark.parametrize("bad", ["", "   ", "\n\n\t"])
def test_empty_rejected(bad):
    with pytest.raises(ValueError):
        analyze(bad)


def test_symbols_only_does_not_crash():
    r = analyze("!!! ??? ... 12345 ###")
    assert r["top_words"] == [] and r["keywords"] == []
    assert r["language"]["code"] == "unknown"


def test_windows_line_endings_and_paragraphs():
    r = analyze("First paragraph here.\r\n\r\nSecond paragraph here.\r\n")
    assert r["stats"]["paragraphs"] == 2 and r["stats"]["sentences"] == 2


def test_too_long_rejected():
    with pytest.raises(ValueError):
        analyze("a" * 6_000_001)


def test_large_text_is_fast():
    import time
    t = time.time()
    analyze((EN + " ") * 5000)
    assert time.time() - t < 15


def test_short_text_language_marked_unreliable():
    assert analyze("hello")["language"]["reliable"] is False
    assert analyze(EN)["language"]["reliable"] is True


def test_egyptian_negated_praise():
    assert analyze("الفيلم مش عجبني")["sentiment"]["label"] == "negative"


def test_long_unpunctuated_vader_is_chunked_and_fast():
    import time
    from app.analyzer import analyze_sentiment

    text = "good " * 200_000  # one million characters, one apparent sentence
    started = time.perf_counter()
    sentiment = analyze_sentiment([text], {"code": "en", "script": "latin"})
    elapsed = time.perf_counter() - started
    assert elapsed < 8
    assert sentiment["supported"] is True
    assert sentiment["score"] < 0.99


def test_arabic_negation_does_not_flip_later_praise():
    result = analyze("هذا الفيلم غير ممل ورائع")
    assert result["sentiment"]["label"] == "positive"


def test_arabic_exclamatory_ma_is_not_negation():
    result = analyze("ما أجمل هذا اليوم")
    assert result["sentiment"]["label"] == "positive"


def test_arabizi_detection_and_sentiment():
    result = analyze("ana ba7eb el app da")
    assert result["language"]["code"] == "ar"
    assert result["language"]["script"] == "arabizi"
    assert result["language"]["reliable"] is False
    assert result["sentiment"]["label"] == "positive"


def test_bigrams_do_not_bridge_removed_words_or_sentence_boundaries():
    result = analyze("learning the machine. learning the machine.")
    phrases = {item["phrase"] for item in result["top_bigrams"]}
    assert "learning machine" not in phrases


def test_abbreviations_do_not_create_phantom_sentences():
    sentences = split_sentences("Dr. Smith left. It was 5 p.m. Next, e.g. this works. Fine.")
    assert len(sentences) == 4
    assert sentences[0] == "Dr. Smith left."
    assert sentences[1] == "It was 5 p.m."


def test_standalone_ambiguous_pill_word_is_not_positive():
    result = analyze("تناولت حب دواء بلا مشاعر واضحة")
    assert result["sentiment"]["label"] != "positive"


def test_large_unpunctuated_input_uses_streaming_statistics():
    result = analyze("great result " * 50_000)
    assert result["stats"]["words"] == 100_000
    assert result["top_bigrams"][0] == {"phrase": "great result", "count": 50_000}
