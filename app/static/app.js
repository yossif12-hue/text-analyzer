"use strict";

const $ = (id) => document.getElementById(id);
const SAMPLES = {
  ar: "تعلمت اليوم الكثير عن معالجة اللغات الطبيعية. المشروع رائع وممتع، والنتائج مذهلة! " +
      "لكن بعض الأخطاء كانت مزعجة وسيئة في البداية. بعد الإصلاح أصبح التطبيق سريعًا وسهلًا. " +
      "معالجة اللغات الطبيعية مجال جميل، وتحليل النصوص يساعدنا على فهم المشاعر والكلمات المفتاحية.",
  en: "I absolutely love this text analyzer! It is fast, simple and wonderful to use. " +
      "However, the first version was slow and the interface was terrible. " +
      "Natural language processing is a fascinating field, and text analysis helps us understand " +
      "sentiment, keywords and the most frequent words in any document.",
};

const fmt = (n) => Number(n).toLocaleString("en-US");
const REQUEST_TIMEOUT_MS = 120_000;
let activeController = null;
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};

function showError(msg) {
  const box = $("error");
  box.textContent = msg || "";
  box.hidden = !msg;
}

function updateCounter() {
  $("counter").textContent = fmt($("text").value.length) + " characters";
}

function errorMessage(data, status) {
  const d = data && data.detail;
  if (typeof d === "string") return d;
  return "Something went wrong (HTTP " + status + ").";
}

async function send(promiseFactory) {
  if (activeController) return null;
  const controller = new AbortController();
  activeController = controller;
  let timedOut = false;
  const btn = $("analyzeBtn");
  btn.disabled = true;
  btn.textContent = "Analyzing…";
  $("fileInput").disabled = true;
  $("uploadLabel").classList.add("is-disabled");
  $("cancelBtn").hidden = false;
  showError("");
  const timer = setTimeout(() => { timedOut = true; controller.abort(); }, REQUEST_TIMEOUT_MS);
  try {
    const res = await promiseFactory(controller.signal);
    let data = null;
    try { data = await res.json(); } catch (_) { /* non-JSON body */ }
    if (!res.ok) throw new Error(errorMessage(data, res.status));
    return data;
  } catch (err) {
    if (err && err.name === "AbortError") {
      showError(timedOut ? "The request timed out after 2 minutes." : "The request was cancelled.");
    } else {
      showError(err instanceof TypeError ? "Could not reach the server. Make sure it is running." : err.message);
    }
    return null;
  } finally {
    clearTimeout(timer);
    activeController = null;
    btn.disabled = false;
    btn.textContent = "Analyze";
    $("fileInput").disabled = false;
    $("uploadLabel").classList.remove("is-disabled");
    $("cancelBtn").hidden = true;
  }
}

function params() {
  const clamp = (v) => Math.max(1, Math.min(100, parseInt(v, 10) || 10));
  return { top_n: clamp($("topN").value), keyword_n: clamp($("keywordN").value),
           include_stopwords: $("stop").checked };
}

async function analyzeText() {
  const text = $("text").value;
  if (!text.trim()) { showError("Type or paste some text first."); return; }
  const data = await send((signal) => fetch("/api/analyze", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, ...params() }),
    signal,
  }));
  if (data) render(data);
}

async function analyzeFile(file) {
  const p = params();
  const form = new FormData();
  form.append("file", file);
  form.append("top_n", p.top_n);
  form.append("keyword_n", p.keyword_n);
  form.append("include_stopwords", p.include_stopwords);
  const data = await send((signal) => fetch("/api/analyze/file", { method: "POST", body: form, signal }));
  if (data) {
    if (data.source) $("text").value = data.source.text;
    updateCounter();
    render(data);
  }
}

function render(d) {
  $("results").hidden = false;
  const s = d.stats;
  const t = s.reading_time_seconds;
  const reading = t >= 60 ? (t / 60).toFixed(1) + " min" : t + " sec";
  const cards = [
    ["Words", fmt(s.words)], ["Sentences", fmt(s.sentences)], ["Paragraphs", fmt(s.paragraphs)],
    ["Unique words", fmt(s.unique_words)], ["Characters", fmt(s.characters)],
    ["Without spaces", fmt(s.characters_no_spaces)], ["Avg. word length", s.avg_word_length],
    ["Words / sentence", s.avg_sentence_length], ["Lexical diversity", s.lexical_diversity],
    ["Reading time", reading],
  ];
  $("stats").replaceChildren(...cards.map(([label, val]) => {
    const c = el("div", "stat");
    c.append(el("b", null, String(val)), el("span", null, label));
    return c;
  }));

  const L = d.language, lang = $("language");
  lang.replaceChildren();
  if (L.code === "unknown") {
    lang.append(el("div", "empty", "Could not detect the language (the text is too short)."));
  } else {
    lang.append(el("span", "badge", L.name_en + " (" + L.code + ")"));
    lang.append(el("div", "kv", "Confidence: " + Math.round(L.confidence * 100) + "%"));
    if (!L.reliable) lang.append(el("div", "kv", "The text is short, so this guess may be wrong."));
    if (L.alternatives.length) {
      lang.append(el("div", "kv", "Other candidates: " +
        L.alternatives.map((a) => a.code + " " + Math.round(a.confidence * 100) + "%").join(", ")));
    }
  }

  renderSentiment(d.sentiment);
  renderBars(d.top_words);
  renderChips($("keywords"), d.keywords.map((k) => [k.keyword, k.count > 1 ? String(k.count) : ""]));
  renderChips($("bigrams"), d.top_bigrams.map((b) => [b.phrase, String(b.count)]));
  $("results").scrollIntoView({ behavior: "smooth", block: "start" });
}

function renderSentiment(S) {
  const box = $("sentiment");
  box.replaceChildren();
  if (!S.supported) { box.append(el("div", "empty", S.note)); return; }
  const names = { positive: ["Positive", "label-pos"], negative: ["Negative", "label-neg"], neutral: ["Neutral", "label-neu"] };
  const [name, cls] = names[S.label];
  box.append(el("div", "big-label " + cls, name + "  (" + S.score + ")"));
  const meter = el("div", "meter");
  const mark = el("i");
  mark.style.left = ((S.score + 1) / 2 * 100) + "%";
  meter.append(mark);
  box.append(meter);
  box.append(el("div", "kv", "Sentences: " + S.positive_percent + "% positive · " + S.negative_percent +
    "% negative · " + S.neutral_percent + "% neutral"));
  box.append(el("div", "kv", "Method: " + S.method));
  if (S.note) box.append(el("div", "kv", S.note));
}

function renderBars(words) {
  const box = $("topWords");
  box.replaceChildren();
  if (!words.length) { box.append(el("div", "empty", "No words found.")); return; }
  const max = words[0].count;
  for (const w of words) {
    const row = el("div", "bar-row");
    const bar = el("div", "bar");
    const fill = el("i");
    fill.style.width = (w.count / max * 100) + "%";
    bar.append(fill);
    row.append(el("span", "w", w.word), bar, el("span", "n", w.count + " · " + w.percent + "%"));
    row.querySelector(".w").title = w.word;
    box.append(row);
  }
}

function renderChips(box, items) {
  box.replaceChildren();
  if (!items.length) { box.append(el("span", "empty", "—")); return; }
  for (const [text, extra] of items) {
    const c = el("span", "chip", text);
    if (extra) c.append(el("small", null, extra));
    box.append(c);
  }
}

$("analyzeBtn").addEventListener("click", analyzeText);
$("cancelBtn").addEventListener("click", () => {
  if (activeController) activeController.abort();
});
$("text").addEventListener("input", updateCounter);
$("text").addEventListener("keydown", (e) => {
  if (e.ctrlKey && e.key === "Enter") analyzeText();
});
$("fileInput").addEventListener("change", (e) => {
  const f = e.target.files[0];
  e.target.value = "";
  if (f && !activeController) analyzeFile(f);
});
$("sampleAr").addEventListener("click", () => { $("text").value = SAMPLES.ar; updateCounter(); });
$("sampleEn").addEventListener("click", () => { $("text").value = SAMPLES.en; updateCounter(); });
$("clearBtn").addEventListener("click", () => {
  $("text").value = ""; updateCounter(); showError(""); $("results").hidden = true;
});
updateCounter();
