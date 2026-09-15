import agent.watcher as watcher_mod
from agent.watcher import WatchManager, clipboard_text_matches, event_matches


def test_event_matches_type_and_pattern():
    assert event_matches("created,modified", "*.txt", "created", r"C:\x\a.txt") is True
    assert event_matches("created", "*.txt", "modified", r"C:\x\a.txt") is False
    assert event_matches("created", "*.log", "created", r"C:\x\a.txt") is False


def test_event_matches_defaults_on_empty():
    # bos events -> created,modified varsayilir; bos patterns -> *
    assert event_matches("", "", "created", "a.py") is True
    assert event_matches("", "", "deleted", "a.py") is False


def test_event_matches_multi_pattern():
    assert event_matches("created", "*.png,*.jpg", "created", "foto.jpg") is True
    assert event_matches("created", "*.png,*.jpg", "created", "foto.gif") is False


class _FakeDB:
    def __init__(self):
        self.fired = []

    def mark_watch_fired(self, wid):
        self.fired.append(wid)


def test_debounce_blocks_rapid_events():
    mgr = WatchManager(_FakeDB(), runner=lambda *a, **k: "")
    assert mgr._should_fire(1, 5, now=100.0) is True
    assert mgr._should_fire(1, 5, now=102.0) is False  # 2s < 5s debounce
    assert mgr._should_fire(1, 5, now=106.0) is True  # 6s >= 5s


def test_debounce_per_watch_independent():
    mgr = WatchManager(_FakeDB(), runner=lambda *a, **k: "")
    assert mgr._should_fire(1, 5, now=100.0) is True
    assert mgr._should_fire(2, 5, now=100.0) is True  # farkli watch


def test_handle_event_triggers_runner(monkeypatch):
    calls = []
    db = _FakeDB()
    mgr = WatchManager(db, runner=lambda instr, **k: calls.append((instr, k)) or "")
    # thread yerine senkron calistir (deterministik test)
    monkeypatch.setattr(
        "agent.watcher.threading.Thread",
        lambda target, args, daemon, name: type("T", (), {"start": lambda self: target(*args)})(),
    )
    watch = {
        "id": 3,
        "instruction": "isle {path}",
        "events": "created",
        "patterns": "*",
        "debounce_secs": 0,
        "auto_confirm": 1,
    }
    mgr.handle_event(watch, r"C:\dosya.txt")
    assert db.fired == [3]
    assert calls and calls[0][0] == r"isle C:\dosya.txt"
    assert calls[0][1]["source"] == "watch#3"
    assert calls[0][1]["auto_confirm"] is True


def test_handle_event_on_fire(monkeypatch):
    fired: list = []
    db = _FakeDB()
    mgr = WatchManager(
        db,
        runner=lambda *a, **k: "",
        on_fire=lambda watch, src, instr: fired.append((watch["id"], src, instr)),
    )
    monkeypatch.setattr(
        "agent.watcher.threading.Thread",
        lambda target, args, daemon, name: type("T", (), {"start": lambda self: None})(),
    )
    watch = {
        "id": 8,
        "instruction": "isle {path}",
        "events": "created",
        "patterns": "*",
        "debounce_secs": 0,
        "auto_confirm": 0,
    }
    mgr.handle_event(watch, r"C:\a.txt")
    assert fired == [(8, r"C:\a.txt", r"isle C:\a.txt")]


def test_handle_event_debounced_no_run(monkeypatch):
    calls = []
    mgr = WatchManager(_FakeDB(), runner=lambda *a, **k: calls.append(1) or "")
    monkeypatch.setattr(
        watcher_mod.threading,
        "Thread",
        lambda target, args, daemon, name: type("T", (), {"start": lambda self: target(*args)})(),
    )
    watch = {
        "id": 1,
        "instruction": "x",
        "events": "created",
        "patterns": "*",
        "debounce_secs": 999,
    }
    mgr.handle_event(watch, "a.txt")
    mgr.handle_event(watch, "a.txt")  # debounce ile atlanir
    assert len(calls) == 1


class _ListDB:
    def __init__(self, watches):
        self._w = watches

    def list_watches(self, enabled_only=False):
        return [w for w in self._w if (not enabled_only or w["enabled"])]


def test_start_without_watchdog(monkeypatch):
    monkeypatch.setattr(watcher_mod, "_wd", None)
    monkeypatch.setattr(watcher_mod, "_Observer", None)
    mgr = WatchManager(_ListDB([]), runner=lambda *a, **k: "")
    assert mgr.start() is False


def test_start_no_enabled_watches():
    mgr = WatchManager(_ListDB([]), runner=lambda *a, **k: "")
    # watchdog kurulu ama etkin watch yok
    assert mgr.start() is False


def test_start_and_stop_with_valid_dir(monkeypatch, tmp_path):
    scheduled = []

    class _FakeObserver:
        def schedule(self, handler, path, recursive=False):
            scheduled.append((path, recursive))

        def start(self):
            self.started = True

        def stop(self):
            self.stopped = True

        def join(self, timeout=None):
            pass

    monkeypatch.setattr(watcher_mod, "_wd", True)
    monkeypatch.setattr(watcher_mod, "_Observer", _FakeObserver)
    watches = [
        {
            "id": 1,
            "path": str(tmp_path),
            "recursive": 1,
            "events": "created",
            "patterns": "*",
            "instruction": "x",
            "enabled": 1,
        },
        {
            "id": 2,
            "path": r"C:\yok_boyle_klasor_xyz",
            "recursive": 0,
            "events": "created",
            "patterns": "*",
            "instruction": "y",
            "enabled": 1,
        },
    ]
    mgr = WatchManager(_ListDB(watches), runner=lambda *a, **k: "")
    assert mgr.start() is True
    assert scheduled == [(str(tmp_path), True)]  # olmayan klasor atlandi
    mgr.stop()
    assert mgr._observer is None


def test_clipboard_text_matches():
    assert clipboard_text_matches("*", "her sey") is True
    assert clipboard_text_matches("http", "https://x.com") is True
    assert clipboard_text_matches("pdf", "merhaba") is False


class _ClipDB(_ListDB):
    def __init__(self, watches):
        super().__init__(watches)
        self.fired = []
        self.clips = []

    def mark_watch_fired(self, wid):
        self.fired.append(wid)

    def add_clip(self, text):
        self.clips.append(text)


def test_poll_clipboard_fires_on_change(monkeypatch):
    calls = []
    db = _ClipDB(
        [
            {
                "id": 8,
                "path": "clipboard",
                "patterns": "http",
                "instruction": "oku {text}",
                "debounce_secs": 0,
                "enabled": 1,
                "auto_confirm": 0,
            }
        ]
    )
    seq = iter(["eski", "https://ornek.com"])
    mgr = WatchManager(db, runner=lambda instr, **k: calls.append(instr) or "")
    mgr._clipboard_reader = lambda: next(seq)
    monkeypatch.setattr(
        watcher_mod.threading,
        "Thread",
        lambda target, args, daemon, name: type("T", (), {"start": lambda self: target(*args)})(),
    )
    mgr.poll_clipboard()  # baseline
    mgr.poll_clipboard()  # change
    assert db.fired == [8]
    assert calls and "https://ornek.com" in calls[0]
    assert db.clips == ["https://ornek.com"]


def test_start_clipboard_without_watchdog(monkeypatch):
    monkeypatch.setattr(watcher_mod, "_wd", None)
    monkeypatch.setattr(watcher_mod, "_Observer", None)
    started = []

    class _T:
        def __init__(self, target=None, daemon=False, name=""):
            started.append(name)

        def start(self):
            return None

        def is_alive(self):
            return False

        def join(self, timeout=None):
            return None

    monkeypatch.setattr(watcher_mod.threading, "Thread", _T)
    mgr = WatchManager(
        _ListDB(
            [
                {
                    "id": 1,
                    "path": "clipboard",
                    "enabled": 1,
                    "instruction": "x",
                    "patterns": "*",
                }
            ]
        ),
        runner=lambda *a, **k: "",
    )
    assert mgr.start() is True
    assert "ClipboardWatch" in started
    mgr.stop()
