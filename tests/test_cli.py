from agent.cli import build_orchestrator


def test_build_orchestrator_daemon_never_auto_yes(cfg):
    orch = build_orchestrator(cfg, daemon=True, yes=True)
    try:
        assert orch.auto_yes is False
        assert orch.scheduler._thread is not None
        assert orch.scheduler._thread.is_alive()
    finally:
        orch.scheduler.stop()


def test_build_orchestrator_interactive_yes(cfg):
    orch = build_orchestrator(cfg, daemon=False, yes=True)
    assert orch.auto_yes is True
    assert orch.scheduler._thread is None or not orch.scheduler._thread.is_alive()
