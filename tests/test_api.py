from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_and_index():
    assert client.get("/api/health").json()["status"] == "ok"
    r = client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/style.css").status_code == 200


def test_analyze_ok():
    r = client.post("/api/analyze", json={"text": "I love it. It is great!"})
    assert r.status_code == 200
    assert r.json()["language"]["code"] == "en"


def test_analyze_empty_is_400():
    r = client.post("/api/analyze", json={"text": "   "})
    assert r.status_code == 400 and "empty" in r.json()["detail"]


def test_analyze_validation_errors():
    assert client.post("/api/analyze", json={}).status_code == 422
    assert client.post("/api/analyze", json={"text": "hi there", "top_n": 0}).status_code == 422
    assert client.post("/api/analyze", json={"text": "hi there", "top_n": 1000}).status_code == 422


def test_unicode_roundtrip():
    r = client.post("/api/analyze", json={"text": "الحياة جميلة جدا."})
    assert r.status_code == 200 and r.json()["language"]["code"] == "ar"


def _upload(name, data, **form):
    return client.post("/api/analyze/file", files={"file": (name, data)}, data=form)


def test_file_utf8_bom():
    r = _upload("a.txt", "\ufeffهذا اختبار جميل.".encode("utf-8"))
    assert r.status_code == 200 and r.json()["language"]["code"] == "ar"
    assert r.json()["source"]["text"].startswith("هذا")


def test_file_cp1256():
    r = _upload("a.txt", "الحياة جميلة والمنتج رائع جدا".encode("cp1256"))
    assert r.status_code == 200 and r.json()["language"]["code"] == "ar"


def test_file_utf16():
    r = _upload("a.txt", "I love this great product.".encode("utf-16"))
    assert r.status_code == 200 and r.json()["language"]["code"] == "en"


def test_file_rejections():
    assert _upload("a.exe", b"hello world").status_code == 400
    assert _upload("a.txt", b"").status_code == 400
    assert _upload("a.txt", b"abc\x00\x01\x02def").status_code == 400
    assert _upload("a.txt", b"x" * (7 * 1024 * 1024 + 1)).status_code in (400, 413)
    assert _upload("a.txt", b"hello", top_n="0").status_code == 422


def test_file_options():
    r = _upload("a.txt", b"apples bananas apples cherries apples bananas", top_n="1")
    assert r.status_code == 200 and len(r.json()["top_words"]) == 1


def test_validation_error_is_short_and_arabic():
    r = client.post("/api/analyze", json={"text": "x" * 6_000_001})
    assert r.status_code == 422
    assert len(r.content) < 1000 and "too long" in r.json()["detail"]
    r = client.post("/api/analyze", content="{bad", headers={"Content-Type": "application/json"})
    assert r.status_code == 422 and "JSON" in r.json()["detail"]
    r = client.post("/api/analyze", json={"text": "hello world", "top_n": 0})
    assert r.status_code == 422 and isinstance(r.json()["detail"], str)
