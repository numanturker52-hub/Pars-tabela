from agent.db.database import Database
from agent.learner import Learner


def test_correction_derken_kastettim(cfg):
    db = Database(cfg["database"])
    learner = Learner(db)
    out = learner.before_run("pas derken E:\\PAS kastettim")
    assert out is not None
    assert "Anladim" in out or "kayit" in out.lower() or "Duzeltme" in out


def test_ne_ogrendin(cfg):
    db = Database(cfg["database"])
    learner = Learner(db)
    db.upsert_learned("path_alias", "pas", r"E:\PAS", bump=1)
    out = learner.before_run("ne ogrendin")
    assert out is not None
    assert "pas" in out.lower() or "PAS" in out


def test_context_block_includes_aliases(cfg):
    db = Database(cfg["database"])
    learner = Learner(db)
    db.upsert_learned("path_alias", "testalias", r"D:\Test", bump=2)
    learner.refresh_path_aliases()
    ctx = learner.context_block()
    assert "testalias" in ctx


def test_after_run_logs_usage(cfg):
    db = Database(cfg["database"])
    learner = Learner(db)
    learner.after_run(
        "listele pas",
        "ok",
        [("list_dir", {"path": r"E:\PAS"})],
        True,
    )
    paths = db.top_used_paths(limit=5)
    assert paths


def test_guess_wrong_from_structured_error(cfg):
    db = Database(cfg["database"])
    learner = Learner(db)
    learner.after_run(
        "listele yanlis",
        "Hata: Klasor yok: D:\\missing",
        [("list_dir", {"path": r"D:\missing"})],
        False,
        last_error={"ok": False, "error_code": "path_not_found", "path": r"D:\missing"},
    )
    out = learner.before_run("dogru degil, aslinda E:\\PAS")
    assert out is not None
