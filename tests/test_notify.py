from agent import notify


def test_show_toast_without_winotify(monkeypatch):
    monkeypatch.setattr(notify, "_Notification", None)
    result = notify.show_toast("Baslik", "mesaj")
    assert result["ok"] is False
    assert "winotify" in result["error"]


def test_show_toast_ok(monkeypatch):
    shown: list = []

    class Fake:
        def __init__(self, **kwargs):
            shown.append(kwargs)

        def show(self):
            shown.append("show")

    monkeypatch.setattr(notify, "_Notification", Fake)
    result = notify.show_toast("Baslik", "merhaba\ndunya")
    assert result["ok"] is True
    assert result["title"] == "Baslik"
    assert "\n" not in result["message"]
    assert shown[-1] == "show"


def test_notify_gated_on_config(agent, monkeypatch):
    calls: list = []
    monkeypatch.setattr("agent.orchestrator.show_toast", lambda *a, **k: calls.append(a))
    agent.cfg["notifications"] = False
    agent._notify_task_done({"id": 1}, "ok", "bitti")
    agent._notify_watch_fired({"id": 2}, "C:\\x", "isle")
    assert calls == []
    agent.cfg["notifications"] = True
    agent._notify_task_done({"id": 1}, "ok", "bitti")
    assert calls and "Gorev #1" in calls[0][0]
    calls.clear()
    agent._notify_task_done(
        {"id": 9, "instruction": "bildirim goster kahve"},
        "ok",
        "Bildirim: kahve",
    )
    assert calls == []
