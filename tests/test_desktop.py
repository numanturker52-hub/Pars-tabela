from agent.tools import desktop


class _FakePg:
    def __init__(self):
        self.calls = []
        self.FAILSAFE = True

    def size(self):
        return (1920, 1080)

    def position(self):
        return (100, 200)

    def moveTo(self, x, y, duration=0):
        self.calls.append(("moveTo", x, y))

    def click(self, x=None, y=None, clicks=1, button="left"):
        self.calls.append(("click", x, y, clicks, button))

    def scroll(self, amount):
        self.calls.append(("scroll", amount))

    def write(self, text, interval=0):
        self.calls.append(("write", text))

    def press(self, key):
        self.calls.append(("press", key))

    def hotkey(self, *keys):
        self.calls.append(("hotkey", keys))


def test_missing_pyautogui(monkeypatch):
    monkeypatch.setattr(desktop, "_pg", None)
    for fn in (desktop.get_screen_size, desktop.get_mouse_position):
        res = fn()
        assert res["ok"] is False
        assert "pyautogui" in res["error"]


def test_get_screen_size(monkeypatch):
    monkeypatch.setattr(desktop, "_pg", _FakePg())
    res = desktop.get_screen_size()
    assert res == {"ok": True, "width": 1920, "height": 1080}


def test_mouse_move(monkeypatch):
    fake = _FakePg()
    monkeypatch.setattr(desktop, "_pg", fake)
    res = desktop.mouse_move(300, 400)
    assert res["ok"] is True
    assert ("moveTo", 300, 400) in fake.calls


def test_mouse_click_invalid_button(monkeypatch):
    monkeypatch.setattr(desktop, "_pg", _FakePg())
    res = desktop.mouse_click(button="scroll")
    assert res["ok"] is False


def test_mouse_click_clamps_clicks(monkeypatch):
    fake = _FakePg()
    monkeypatch.setattr(desktop, "_pg", fake)
    res = desktop.mouse_click(x=10, y=20, clicks=99)
    assert res["ok"] is True
    assert fake.calls[-1] == ("click", 10, 20, 3, "left")


def test_press_keys_hotkey(monkeypatch):
    fake = _FakePg()
    monkeypatch.setattr(desktop, "_pg", fake)
    desktop.press_keys("ctrl+c")
    assert ("hotkey", ("ctrl", "c")) in fake.calls


def test_press_keys_sequence(monkeypatch):
    fake = _FakePg()
    monkeypatch.setattr(desktop, "_pg", fake)
    desktop.press_keys("a,b,c")
    assert ("press", "a") in fake.calls and ("press", "c") in fake.calls


def test_press_keys_single(monkeypatch):
    fake = _FakePg()
    monkeypatch.setattr(desktop, "_pg", fake)
    desktop.press_keys("enter")
    assert ("press", "enter") in fake.calls


def test_type_text(monkeypatch):
    fake = _FakePg()
    monkeypatch.setattr(desktop, "_pg", fake)
    res = desktop.type_text("selam")
    assert res["ok"] is True
    assert ("write", "selam") in fake.calls


def test_start_menu_search(monkeypatch):
    fake = _FakePg()
    monkeypatch.setattr(desktop, "_pg", fake)
    monkeypatch.setattr(desktop.time, "sleep", lambda _s: None)
    res = desktop.start_menu_search("spotify")
    assert res["ok"] is True
    assert res.get("searched") == "spotify"
    assert ("hotkey", ("win", "s")) in fake.calls
    assert ("write", "spotify") in fake.calls
    assert ("press", "enter") in fake.calls
    empty = desktop.start_menu_search("  ")
    assert empty["ok"] is False


class _FakeBox:
    def __init__(self):
        self.left, self.top, self.width, self.height = 0, 0, 640, 480


class _FakeWin:
    def __init__(self, title):
        self.title = title
        self.box = _FakeBox()
        self.isActive = False
        self.isMinimized = False
        self.actions = []

    def activate(self):
        self.actions.append("activate")

    def moveTo(self, x, y):
        self.actions.append(("moveTo", x, y))

    def minimize(self):
        self.actions.append("minimize")


class _FakeGw:
    def __init__(self, wins):
        self._wins = wins

    def getAllWindows(self):
        return self._wins

    def getWindowsWithTitle(self, title):
        return [w for w in self._wins if w.title == title]


def test_list_windows(monkeypatch):
    monkeypatch.setattr(desktop, "_gw", _FakeGw([_FakeWin("Not Defteri"), _FakeWin("")]))
    res = desktop.list_windows()
    assert res["ok"] is True
    assert res["count"] == 1  # bos baslik atlanir


def test_activate_window_fuzzy(monkeypatch):
    win = _FakeWin("Google Chrome")
    monkeypatch.setattr(desktop, "_gw", _FakeGw([win]))
    res = desktop.activate_window("chrome")
    assert res["ok"] is True
    assert "activate" in win.actions


def test_activate_window_not_found(monkeypatch):
    monkeypatch.setattr(desktop, "_gw", _FakeGw([_FakeWin("Firefox")]))
    res = desktop.activate_window("chrome")
    assert res["ok"] is False


def test_window_action_invalid(monkeypatch):
    monkeypatch.setattr(desktop, "_gw", _FakeGw([_FakeWin("X")]))
    res = desktop.window_action("X", "explode")
    assert res["ok"] is False


def test_get_mouse_position(monkeypatch):
    monkeypatch.setattr(desktop, "_pg", _FakePg())
    assert desktop.get_mouse_position() == {"ok": True, "x": 100, "y": 200}


def test_mouse_scroll(monkeypatch):
    fake = _FakePg()
    monkeypatch.setattr(desktop, "_pg", fake)
    res = desktop.mouse_scroll(-3)
    assert res["ok"] is True
    assert ("scroll", -3) in fake.calls


def test_mouse_click_no_coords(monkeypatch):
    fake = _FakePg()
    monkeypatch.setattr(desktop, "_pg", fake)
    res = desktop.mouse_click()
    assert res["ok"] is True
    assert fake.calls[-1] == ("click", None, None, 1, "left")


def test_missing_pygetwindow(monkeypatch):
    monkeypatch.setattr(desktop, "_gw", None)
    res = desktop.list_windows()
    assert res["ok"] is False
    assert "pygetwindow" in res["error"]


def test_move_and_resize_window(monkeypatch):
    win = _FakeWin("Editor")

    def _resize(w, h):
        win.actions.append(("resizeTo", w, h))

    win.resizeTo = _resize
    monkeypatch.setattr(desktop, "_gw", _FakeGw([win]))
    r1 = desktop.move_window("Editor", 50, 60)
    assert r1["ok"] is True and ("moveTo", 50, 60) in win.actions
    r2 = desktop.resize_window("Editor", 800, 600)
    assert r2["ok"] is True and ("resizeTo", 800, 600) in win.actions


def test_window_action_minimize(monkeypatch):
    win = _FakeWin("Editor")
    monkeypatch.setattr(desktop, "_gw", _FakeGw([win]))
    res = desktop.window_action("Editor", "minimize")
    assert res["ok"] is True
    assert "minimize" in win.actions


def test_minimize_all_windows(monkeypatch):
    a = _FakeWin("A")
    b = _FakeWin("B")
    empty = _FakeWin("")
    monkeypatch.setattr(desktop, "_gw", _FakeGw([a, b, empty]))
    res = desktop.minimize_all_windows()
    assert res["ok"] is True
    assert res["minimized"] == 2
    assert "minimize" in a.actions and "minimize" in b.actions
    assert empty.actions == []


def test_activate_restores_minimized(monkeypatch):
    win = _FakeWin("Editor")
    win.isMinimized = True

    def _restore():
        win.actions.append("restore")

    win.restore = _restore
    monkeypatch.setattr(desktop, "_gw", _FakeGw([win]))
    res = desktop.activate_window("Editor")
    assert res["ok"] is True
    assert "restore" in win.actions and "activate" in win.actions
