import os
from pathlib import Path

from agent.paths import (
    latest_file,
    project_root,
    resolve_agent_dir,
    resolve_pas_dir,
    resolve_path,
    sanitize_path_input,
    set_config_aliases,
)
from agent.tools.actions import _expand, list_dir


def test_resolve_pas_alias():
    expected = resolve_pas_dir().lower()
    assert resolve_path(r"c:\pas").lower() == expected
    assert resolve_path("pas").lower() == expected


def test_actions_expand_uses_alias():
    assert str(_expand("c pas")).lower() == resolve_pas_dir().lower()


def test_list_dir_pas():
    result = list_dir("pas")
    blob = str(result.get("path") or result.get("error") or "")
    assert "PAS" in blob.upper()


def test_sanitize_step_prefix():
    assert sanitize_path_input(r"ADIM-1: D:\resim").lower() == r"d:\resim"
    assert sanitize_path_input(r"Step 2) C:\foo\bar").lower() == r"c:\foo\bar"


def test_sanitize_drive_space_before_folder():
    assert sanitize_path_input(r"d:\ pas").lower() == r"d:\pas"
    assert "PAS" in resolve_path(r"d:\ pas").upper()
    assert resolve_path(r"d:\ pas").rstrip("\\").upper() != "D:"


def test_sanitize_trailing_junk(tmp_path):
    noisy = f"{tmp_path} bu klasordeki dosyalar"
    assert resolve_path(noisy) == str(tmp_path)


def test_agent_alias_is_existing_dir():
    assert Path(resolve_path("agent")).exists()
    assert Path(resolve_agent_dir()).exists()
    assert Path(project_root()).is_dir()


def test_config_alias_override():
    set_config_aliases({"lab": r"D:\lab-tmp-pc-agent"})
    try:
        assert resolve_path("lab") == r"D:\lab-tmp-pc-agent"
    finally:
        set_config_aliases({})


def test_latest_file_picks_newest(tmp_path):
    old = tmp_path / "old.txt"
    new = tmp_path / "yeni.pdf"
    skip = tmp_path / "desktop.ini"
    old.write_text("a", encoding="utf-8")
    new.write_text("b", encoding="utf-8")
    skip.write_text("x", encoding="utf-8")
    os.utime(old, (1, 1))
    assert Path(latest_file(str(tmp_path))).name == "yeni.pdf"
    assert Path(latest_file(str(tmp_path), suffixes={".pdf"})).name == "yeni.pdf"
    assert latest_file(str(tmp_path), suffixes={".png"}) is None


def test_media_and_temp_aliases():
    pic = resolve_path("resimler")
    assert "Pictures" in pic or "Resimler" in pic
    tmp = resolve_path("temp")
    assert tmp


def test_screenshots_alias_resolves():
    path = resolve_path("ekran_goruntuleri")
    assert "Screenshot" in path or "Ekran" in path or "Pictures" in path
