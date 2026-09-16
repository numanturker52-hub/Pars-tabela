from agent.win_tray import format_hotkey, parse_hotkey, supported


def test_parse_hotkey_ctrl_alt_a():
    parsed = parse_hotkey("ctrl+alt+a")
    assert parsed is not None
    mods, vk = parsed
    assert vk == ord("A")
    assert mods & 0x0002  # MOD_CONTROL
    assert mods & 0x0001  # MOD_ALT


def test_parse_hotkey_aliases():
    a = parse_hotkey("control-shift-f12")
    b = parse_hotkey("ctrl+shift+f12")
    assert a is not None and b is not None
    assert a[1] == b[1] == 0x7B


def test_parse_hotkey_rejects_bad():
    assert parse_hotkey("") is None
    assert parse_hotkey("a") is None
    assert parse_hotkey("ctrl+") is None
    assert parse_hotkey("ctrl+foo") is None
    assert parse_hotkey("hyper+a") is None


def test_format_hotkey():
    assert format_hotkey("ctrl+alt+a") == "Ctrl+Alt+A"
    assert format_hotkey("ctrl+shift+space") == "Ctrl+Shift+SPACE"
    assert format_hotkey("bogus") == "bogus"


def test_supported_is_bool():
    assert supported() in {True, False}


def test_tray_host_skips_off_platform(monkeypatch):
    from agent import win_tray

    monkeypatch.setattr(win_tray, "supported", lambda: False)
    host = win_tray.TrayHost(
        marshal=lambda fn: None,
        on_toggle=lambda: None,
        on_show=lambda: None,
        on_hide=lambda: None,
        on_quit=lambda: None,
    )
    assert host.start() is False
    assert host.running is False
