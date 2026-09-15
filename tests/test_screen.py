import pytest
from agent.tools import screen


class _FakeImage:
    def __init__(self, w=800, h=600):
        self.width = w
        self.height = h
        self.saved_to = None

    def save(self, path):
        self.saved_to = str(path)
        # gercek bir dosya olustur ki testler dogrulayabilsin
        with open(path, "wb") as f:
            f.write(b"\x89PNG\r\n")


class _FakeGrab:
    @staticmethod
    def grab(bbox=None, all_screens=True):
        return _FakeImage()


def test_parse_region_valid():
    assert screen._parse_region("10,20,100,50") == (10, 20, 110, 70)


def test_parse_region_empty():
    assert screen._parse_region("") is None
    assert screen._parse_region(None) is None


def test_parse_region_invalid_count():
    with pytest.raises(ValueError):
        screen._parse_region("1,2,3")


def test_parse_region_nonpositive():
    with pytest.raises(ValueError):
        screen._parse_region("0,0,0,10")


def test_screen_capture_no_pillow(monkeypatch):
    monkeypatch.setattr(screen, "_PIL", None)
    res = screen.screen_capture()
    assert res["ok"] is False
    assert "Pillow" in res["error"]


def test_screen_capture_saves_file(monkeypatch, tmp_path):
    monkeypatch.setattr(screen, "_PIL", _FakeGrab)
    out = tmp_path / "shot.png"
    res = screen.screen_capture(save_path=str(out))
    assert res["ok"] is True
    assert res["width"] == 800 and res["height"] == 600
    assert out.exists()


def test_screen_capture_bad_region(monkeypatch):
    monkeypatch.setattr(screen, "_PIL", _FakeGrab)
    res = screen.screen_capture(region="1,2,3")
    assert res["ok"] is False


def test_screen_read_text_no_tesseract(monkeypatch):
    monkeypatch.setattr(screen, "_PIL", _FakeGrab)
    monkeypatch.setattr(screen, "_TESS", None)
    res = screen.screen_read_text()
    assert res["ok"] is False
    assert "pytesseract" in res["error"]


def test_screen_read_text_ok(monkeypatch):
    class _FakeTess:
        @staticmethod
        def image_to_string(img, lang="eng"):
            return "  Merhaba Dunya  "

    monkeypatch.setattr(screen, "_PIL", _FakeGrab)
    monkeypatch.setattr(screen, "_TESS", _FakeTess)
    res = screen.screen_read_text()
    assert res["ok"] is True
    assert res["text"] == "Merhaba Dunya"
    assert res["length"] == len("Merhaba Dunya")


def test_ocr_matches_word_and_phrase():
    data = {
        "text": ["Kaydet", "ve", "Kapat"],
        "left": [10, 80, 120],
        "top": [20, 20, 20],
        "width": [60, 20, 50],
        "height": [16, 16, 16],
    }
    hits = screen._ocr_matches(data, "Kaydet", (0, 0))
    assert hits
    assert hits[0]["x"] == 40
    phrase = screen._ocr_matches(data, "ve Kapat", (0, 0))
    assert phrase and "Kapat" in phrase[0]["text"]


def test_find_on_screen_ok(monkeypatch):
    class _Out:
        DICT = "dict"

    class _FakeTess:
        Output = _Out

        @staticmethod
        def image_to_data(img, lang="eng", output_type=None):
            return {
                "text": ["Tamam"],
                "left": [100],
                "top": [50],
                "width": [40],
                "height": [20],
            }

    monkeypatch.setattr(screen, "_PIL", _FakeGrab)
    monkeypatch.setattr(screen, "_TESS", _FakeTess)
    res = screen.find_on_screen("Tamam")
    assert res["ok"] is True
    assert res["count"] == 1
    assert res["matches"][0]["x"] == 120


def test_click_text_uses_first_match(monkeypatch):
    monkeypatch.setattr(
        screen,
        "find_on_screen",
        lambda text, region=None, lang="tur+eng": {
            "ok": True,
            "matches": [{"text": "Kaydet", "x": 15, "y": 25}],
        },
    )

    def _fake_click(x, y, button="left", clicks=1):
        return {"ok": True, "x": x, "y": y, "button": button}

    monkeypatch.setattr("agent.tools.desktop.mouse_click", _fake_click)
    res = screen.click_text("Kaydet")
    assert res["ok"] is True
    assert res["x"] == 15 and res["clicked"] == "Kaydet"


def test_click_text_double(monkeypatch):
    monkeypatch.setattr(
        screen,
        "find_on_screen",
        lambda text, region=None, lang="tur+eng": {
            "ok": True,
            "matches": [{"text": "Kaydet", "x": 1, "y": 2}],
        },
    )
    seen: list[int] = []

    def _fake_click(x, y, button="left", clicks=1):
        seen.append(clicks)
        return {"ok": True, "x": x, "y": y, "button": button, "clicks": clicks}

    monkeypatch.setattr("agent.tools.desktop.mouse_click", _fake_click)
    res = screen.click_text("Kaydet", clicks=2)
    assert res["ok"] is True
    assert seen == [2]
