from unittest.mock import patch

from agent.coding import CodeMode, _extract_code
from agent.db.database import Database


def test_help_text(cfg):
    db = Database(cfg["database"])
    cm = CodeMode(db, cfg)
    text = cm.help_text()
    assert "Kod Modu" in text
    assert str(cm.project_dir()) in text


def test_try_handle_proje(cfg, tmp_path):
    db = Database(cfg["database"])
    cm = CodeMode(db, cfg)
    out = cm.try_handle(f"proje {tmp_path}")
    assert out is not None
    assert str(tmp_path) in out


def test_try_handle_proje_query(cfg, tmp_path):
    db = Database(cfg["database"])
    cm = CodeMode(db, cfg)
    cm.set_project(str(tmp_path))
    out = cm.try_handle("kod proje")
    assert out is not None
    assert str(tmp_path) in out


def test_try_handle_kod_modu(cfg):
    db = Database(cfg["database"])
    cm = CodeMode(db, cfg)
    out = cm.try_handle("kod modu")
    assert out is not None
    assert "Kod Modu" in out


def test_try_handle_unknown_returns_none(cfg):
    db = Database(cfg["database"])
    cm = CodeMode(db, cfg)
    assert cm.try_handle("normal talimat") is None


def test_extract_code_from_markdown():
    raw = "```python\nprint(1)\n```"
    assert _extract_code(raw) == "print(1)"


def test_extract_code_plain_print():
    raw = "Here is code\nprint(1)\n# Kod ignore\nok"
    assert "print(1)" in _extract_code(raw)


@patch("agent.coding.confirm_action", return_value=True)
@patch("agent.coding.CodeMode.write_and_run", return_value="ok")
def test_try_handle_file_yaz_pattern(mock_war, _confirm, cfg):
    db = Database(cfg["database"])
    cm = CodeMode(db, cfg)
    out = cm.try_handle("demo.py yaz ekrana merhaba yazdir ve calistir")
    assert out == "ok"
    mock_war.assert_called_once()


def test_run_python_missing_file(cfg, tmp_path):
    db = Database(cfg["database"])
    cm = CodeMode(db, cfg)
    r = cm.run_python(tmp_path / "yok.py", skip_confirm=True)
    assert r["ok"] is False
    assert "Dosya yok" in r["error"]


@patch("agent.coding.confirm_action", return_value=True)
@patch("agent.coding.CodeMode.run_python")
@patch("agent.coding.CodeMode.fix_code", return_value='print("x")')
def test_write_and_run_fix_unchanged_stops(mock_fix, mock_run, _confirm, cfg, tmp_path):
    mock_run.return_value = {"ok": False, "stderr": "boom", "exit_code": 1, "error": ""}
    db = Database(cfg["database"])
    cm = CodeMode(db, cfg)
    cm.auto_run = True
    cm.max_fix = 2
    cm.set_project(str(tmp_path))
    out = cm.write_and_run("same.py", 'print("x")', is_description=False)
    assert "Kod degismedi" in out


@patch("agent.coding.confirm_action", return_value=True)
@patch("agent.coding.CodeMode.run_python")
@patch("agent.coding.CodeMode.fix_code", side_effect=['print("a")', 'print("b")', 'print("c")'])
def test_write_and_run_max_fix(mock_fix, mock_run, _confirm, cfg, tmp_path):
    mock_run.return_value = {"ok": False, "stderr": "err", "exit_code": 1, "error": ""}
    db = Database(cfg["database"])
    cm = CodeMode(db, cfg)
    cm.auto_run = True
    cm.max_fix = 1
    cm.set_project(str(tmp_path))
    out = cm.write_and_run("m.py", 'print("0")', is_description=False)
    assert "duzeltme denemesi bitti" in out.lower()


def test_generate_code_fallback_without_brain(cfg):
    db = Database(cfg["database"])
    cm = CodeMode(db, cfg, brain=None)
    code = cm.generate_code("ekrana merhaba yaz")
    assert "RuntimeError" in code or "Ollama" in code


def test_write_code_and_resolve(cfg, tmp_path):
    db = Database(cfg["database"])
    cm = CodeMode(db, cfg)
    cm.set_project(str(tmp_path))
    wr = cm.write_code("hello.py", "print(1)")
    assert wr["ok"] is True
    assert (tmp_path / "hello.py").exists()
    assert cm.resolve_file("hello.py") == tmp_path / "hello.py"


@patch("agent.coding.confirm_action", return_value=True)
@patch("agent.coding.run_hidden")
def test_run_python_success(mock_run, _confirm, cfg, tmp_path):
    mock_run.return_value = type(
        "P",
        (),
        {"returncode": 0, "stdout": "hi\n", "stderr": ""},
    )()
    db = Database(cfg["database"])
    cm = CodeMode(db, cfg)
    fp = tmp_path / "x.py"
    fp.write_text("print(1)", encoding="utf-8")
    result = cm.run_python(fp)
    assert result["ok"] is True
    assert "hi" in result["stdout"]


@patch("agent.coding.confirm_action", return_value=True)
@patch("agent.coding.CodeMode.run_python")
@patch("agent.coding.CodeMode.generate_code", return_value='print("hi")')
def test_write_and_run_with_confirm(mock_gen, mock_run, _confirm, cfg, tmp_path):
    mock_run.return_value = {"ok": True, "stdout": "hi", "stderr": ""}
    db = Database(cfg["database"])
    cm = CodeMode(db, cfg)
    cm.auto_run = True
    cm.set_project(str(tmp_path))
    out = cm.write_and_run("test.py", "hello", is_description=True)
    assert "BASARILI" in out or "yazildi" in out.lower()


@patch("agent.coding.confirm_action", return_value=True)
@patch("agent.coding.CodeMode.run_python")
def test_try_handle_kod_yaz_literal(mock_run, _confirm, cfg, tmp_path):
    mock_run.return_value = {"ok": True, "stdout": "ok", "stderr": "", "path": "t.py"}
    db = Database(cfg["database"])
    cm = CodeMode(db, cfg)
    cm.auto_run = True
    cm.set_project(str(tmp_path))
    out = cm.try_handle('kod yaz demo.py: print("x")')
    assert out is not None
    assert (tmp_path / "demo.py").exists() or "yazildi" in out.lower() or "BASARILI" in out


@patch("agent.coding.confirm_action", return_value=True)
@patch("agent.coding.run_hidden")
def test_try_handle_kod_calistir(mock_run, _confirm, cfg, tmp_path):
    mock_run.return_value = type(
        "P",
        (),
        {"returncode": 0, "stdout": "42\n", "stderr": ""},
    )()
    db = Database(cfg["database"])
    cm = CodeMode(db, cfg)
    cm.set_project(str(tmp_path))
    (tmp_path / "runme.py").write_text("print(42)", encoding="utf-8")
    out = cm.try_handle("kod calistir runme.py")
    assert out is not None
    assert "Basarili" in out or "42" in out


def test_write_and_run_no_autorun(cfg, tmp_path):
    db = Database(cfg["database"])
    cm = CodeMode(db, cfg)
    cm.auto_run = False
    cm.set_project(str(tmp_path))
    out = cm.write_and_run("n.py", "print(1)", is_description=False, auto_fix=False)
    assert "Otomatik calistirma kapali" in out


def test_fix_code_without_brain_returns_source(cfg):
    db = Database(cfg["database"])
    cm = CodeMode(db, cfg, brain=None)
    src = "print(1)"
    assert cm.fix_code(src, "err", "a.py") == src


@patch("agent.coding.confirm_action", return_value=True)
@patch("agent.coding.CodeMode.run_python")
@patch("agent.coding.CodeMode.fix_code")
def test_write_and_run_fix_loop(mock_fix, mock_run, _confirm, cfg, tmp_path):
    mock_run.side_effect = [
        {"ok": False, "stderr": "boom", "exit_code": 1, "error": ""},
        {"ok": True, "stdout": "fixed", "stderr": ""},
    ]
    mock_fix.return_value = 'print("fixed")'
    db = Database(cfg["database"])
    cm = CodeMode(db, cfg)
    cm.auto_run = True
    cm.max_fix = 2
    cm.set_project(str(tmp_path))
    out = cm.write_and_run("f.py", 'print("x")', is_description=False)
    assert "Duzeltme" in out
    assert "BASARILI" in out
