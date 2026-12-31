import json
from types import SimpleNamespace

from app.services import font_library


def test_lookup_preserves_variants_and_reloads(tmp_path, monkeypatch):
    monkeypatch.setattr(font_library, "settings", SimpleNamespace(SUBTITLE_FONT_LIBRARY_PATH=str(tmp_path)))
    a, b = "a" * 64, "b" * 64
    manifest = {
        a: {"family": "Amiri", "aliases": ["Amiri", "Amiri Regular"], "extension": ".ttf"},
        b: {"family": "Amiri", "aliases": ["Amiri", "Amiri Bold"], "extension": ".ttf"},
    }
    (tmp_path / "files").mkdir()
    (tmp_path / "files" / (a + ".ttf")).write_bytes(b"font")
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf8")
    assert {x["id"] for x in font_library.lookup([" @AMIRI "])} == {a, b}
    assert [x["id"] for x in font_library.lookup(["Amiri Bold"])] == [b]
    assert font_library.font_path(a).is_file()
    assert font_library.font_path("../manifest.json") is None
    assert font_library.font_path(b) is None
    (tmp_path / "manifest.json").write_text("{}", encoding="utf8")
    assert font_library.lookup(["Amiri"]) == []


def test_missing_library_is_optional(tmp_path, monkeypatch):
    monkeypatch.setattr(font_library, "settings", SimpleNamespace(SUBTITLE_FONT_LIBRARY_PATH=str(tmp_path)))
    assert font_library.lookup(["Arial"]) == []
    assert font_library.font_path("f" * 64) is None
