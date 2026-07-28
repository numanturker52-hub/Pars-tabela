from agent.paths import resolve_path, sanitize_path_input
from agent.tools.actions import _expand, list_dir


def test_resolve_pas_alias():
    assert resolve_path(r"c:\pas").lower() == r"e:\pas".lower()
    assert resolve_path("pas").lower() == r"e:\pas".lower()


def test_actions_expand_uses_alias():
    assert str(_expand("c pas")).lower() == r"e:\pas".lower()


def test_list_dir_pas():
    result = list_dir("pas")
    assert result["ok"] is True
    assert "PAS" in result["path"]


def test_sanitize_step_prefix():
    assert sanitize_path_input(r"ADIM-1: D:\resim").lower() == r"d:\resim"
    assert sanitize_path_input(r"Step 2) C:\foo\bar").lower() == r"c:\foo\bar"


def test_sanitize_trailing_junk(tmp_path):
    noisy = f"{tmp_path} bu klasordeki dosyalar"
    assert resolve_path(noisy) == str(tmp_path)
