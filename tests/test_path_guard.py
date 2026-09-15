from pathlib import Path

from agent.path_guard import is_path_allowed, is_unrestricted, validate_paths_in_args
from agent.paths import project_parent_root, project_root


def test_no_roots_uses_safe_defaults(cfg):
    cfg["allowed_roots"] = []
    assert is_unrestricted(cfg) is False
    assert is_path_allowed(r"C:\Windows\System32", cfg) is False
    assert is_path_allowed(str(project_root()), cfg) is True
    parent = project_parent_root()
    if parent:
        assert is_path_allowed(parent, cfg) is True
        assert Path(parent).resolve() != Path(parent).anchor


def test_star_allows_all(cfg):
    cfg["allowed_roots"] = ["*"]
    assert is_path_allowed(r"C:\Windows\System32", cfg) is True
    assert is_unrestricted(cfg) is True


def test_allowed_roots_restricts(cfg, tmp_path):
    allowed = tmp_path / "sandbox"
    allowed.mkdir()
    inside = allowed / "file.txt"
    inside.write_text("x", encoding="utf-8")

    cfg["allowed_roots"] = [str(allowed)]
    assert is_path_allowed(str(inside), cfg) is True
    assert is_path_allowed(r"C:\Windows\System32", cfg) is False


def test_validate_paths_in_args(cfg, tmp_path):
    root = tmp_path / "data"
    root.mkdir()
    cfg["allowed_roots"] = [str(root)]
    err = validate_paths_in_args("read_file", {"path": r"C:\secret"}, cfg)
    assert err is not None
    inside = root / "a.txt"
    inside.write_text("x", encoding="utf-8")
    err_ok = validate_paths_in_args("read_file", {"path": str(inside)}, cfg)
    assert err_ok is None
    assert validate_paths_in_args("list_dir", {"path": r"C:\secret"}, cfg) is None


def test_open_app_target_restricted(cfg, tmp_path):
    root = tmp_path / "apps"
    root.mkdir()
    cfg["allowed_roots"] = [str(root)]
    err = validate_paths_in_args("open_app", {"target": r"C:\Windows\notepad.exe"}, cfg)
    assert err is not None
    err_ok = validate_paths_in_args("open_app", {"target": str(root / "tool.exe")}, cfg)
    assert err_ok is None
    assert validate_paths_in_args("open_app", {"target": "notepad"}, cfg) is None
    outside = tmp_path / "otherdir"
    outside.mkdir()
    assert validate_paths_in_args("open_app", {"target": str(outside)}, cfg) is None


def test_clipboard_sentinel_skips_path_guard(cfg):
    cfg["allowed_roots"] = [r"C:\sandbox"]
    assert validate_paths_in_args("watch_folder", {"path": "clipboard"}, cfg) is None
    assert validate_paths_in_args("open_app", {"target": "shell:RecycleBinFolder"}, cfg) is None
