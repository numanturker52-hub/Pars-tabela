from unittest.mock import patch

import pytest
from agent.tools.actions import (
    clipboard_read,
    copy_path,
    create_dir,
    delete_path,
    get_processes,
    kill_process,
    list_dir,
    move_path,
    open_app,
    resolve_open_target,
    read_file,
    run_powershell,
    search_files,
    system_info,
    write_file,
)


@patch("agent.tools.actions._run_powershell_proc")
def test_run_powershell_mocked(mock_proc):
    mock_proc.return_value = type("P", (), {"returncode": 0, "stdout": b"ok", "stderr": b""})()
    result = run_powershell("Get-Date")
    assert result["ok"] is True
    assert "ok" in result["stdout"]


@patch("agent.tools.actions._run_powershell_proc")
def test_run_powershell_timeout(mock_proc):
    import subprocess

    mock_proc.side_effect = subprocess.TimeoutExpired(cmd="x", timeout=1, output=b"", stderr=b"")
    result = run_powershell("Start-Sleep 99")
    assert result["ok"] is False
    assert "Zaman asimi" in result["stderr"]


@patch("agent.tools.actions._run_powershell_proc")
def test_system_info_mocked(mock_proc):
    mock_proc.return_value = type(
        "P",
        (),
        {
            "returncode": 0,
            "stdout": b'{"Caption":"Windows"}',
            "stderr": b"",
        },
    )()
    result = system_info()
    assert result["ok"] is True


def test_write_and_read_roundtrip(tmp_path):
    fp = tmp_path / "sub" / "test.txt"
    w = write_file(str(fp), "merhaba")
    assert w["ok"] is True
    r = read_file(str(fp))
    assert r["ok"] is True
    assert r["content"] == "merhaba"


def test_write_append_and_truncate(tmp_path):
    fp = tmp_path / "a.txt"
    write_file(str(fp), "ab")
    write_file(str(fp), "cd", append=True)
    r = read_file(str(fp), max_chars=100)
    assert r["content"] == "abcd"
    big = tmp_path / "big.txt"
    write_file(str(big), "x" * 500)
    trunc = read_file(str(big), max_chars=100)
    assert trunc["truncated"] is True
    assert len(trunc["content"]) == 100


def test_read_file_missing_and_dir(tmp_path):
    assert read_file(str(tmp_path / "yok.txt"))["ok"] is False
    assert read_file(str(tmp_path))["ok"] is False


def test_write_file_atomic_backup(tmp_path):
    fp = tmp_path / "cfg.txt"
    write_file(str(fp), "eski")
    res = write_file(str(fp), "yeni")
    assert res["ok"] is True
    assert res.get("backup")
    assert read_file(str(fp))["content"] == "yeni"
    from pathlib import Path

    assert Path(res["backup"]).read_text(encoding="utf-8") == "eski"


def test_write_file_no_backup_for_new(tmp_path):
    res = write_file(str(tmp_path / "new.txt"), "ilk")
    assert res["ok"] is True
    assert "backup" not in res
    assert res["append"] is False


def test_delete_permanent_removes(tmp_path):
    fp = tmp_path / "x.txt"
    fp.write_text("data", encoding="utf-8")
    res = delete_path(str(fp), permanent=True)
    assert res["ok"] is True
    assert res["trashed"] is False
    assert not fp.exists()


@patch("agent.tools.actions._send_to_trash", return_value=True)
def test_delete_soft_uses_trash(mock_trash, tmp_path):
    fp = tmp_path / "y.txt"
    fp.write_text("data", encoding="utf-8")
    res = delete_path(str(fp))
    assert res["ok"] is True
    assert res["trashed"] is True
    mock_trash.assert_called_once()


@patch("agent.tools.actions._send_to_trash", return_value=False)
def test_delete_soft_falls_back_to_permanent(_mock_trash, tmp_path):
    fp = tmp_path / "z.txt"
    fp.write_text("data", encoding="utf-8")
    res = delete_path(str(fp))
    assert res["ok"] is True
    assert res["trashed"] is False
    assert not fp.exists()


def test_create_dir(tmp_path):
    target = tmp_path / "newdir"
    r = create_dir(str(target))
    assert r["ok"] is True
    assert target.is_dir()


def test_list_dir_missing():
    r = list_dir(r"C:\nonexistent_xyz_agent_test_abc")
    assert r["ok"] is False


def test_list_dir_recursive(tmp_path):
    nested = tmp_path / "a" / "b"
    nested.mkdir(parents=True)
    (nested / "x.txt").write_text("x", encoding="utf-8")
    flat = list_dir(str(tmp_path), recursive=False)
    deep = list_dir(str(tmp_path), recursive=True)
    assert flat["ok"] is True
    assert deep["ok"] is True
    assert deep["recursive"] is True
    assert deep["count"] >= flat["count"]
    assert any(i["name"] == "x.txt" for i in deep["items"])


def test_copy_move_delete(tmp_path):
    src = tmp_path / "a.txt"
    src.write_text("data", encoding="utf-8")
    dst = tmp_path / "b.txt"
    assert copy_path(str(src), str(dst))["ok"] is True
    assert dst.read_text(encoding="utf-8") == "data"

    moved = tmp_path / "c.txt"
    assert move_path(str(dst), str(moved))["ok"] is True
    assert moved.exists()
    assert not dst.exists()

    assert delete_path(str(moved))["ok"] is True
    assert not moved.exists()
    assert delete_path(str(tmp_path / "yok.txt"))["ok"] is False


def test_copy_dir_and_existing(tmp_path):
    d = tmp_path / "src"
    d.mkdir()
    (d / "f.txt").write_text("1", encoding="utf-8")
    out = tmp_path / "dst"
    assert copy_path(str(d), str(out))["ok"] is True
    assert (out / "f.txt").exists()
    assert copy_path(str(d), str(out))["ok"] is False


def test_search_files(tmp_path):
    (tmp_path / "hello_world.txt").write_text("x", encoding="utf-8")
    (tmp_path / "other.md").write_text("y", encoding="utf-8")
    r = search_files(str(tmp_path), "hello")
    assert r["ok"] is True
    assert any("hello_world" in m for m in r["matches"])
    assert search_files(str(tmp_path / "missing"), "x")["ok"] is False


@patch("agent.tools.actions.os.startfile")
def test_open_app_existing_file(mock_start, tmp_path):
    fp = tmp_path / "a.txt"
    fp.write_text("x", encoding="utf-8")
    r = open_app(str(fp))
    assert r["ok"] is True
    mock_start.assert_called_once()


@patch("agent.tools.actions.os.startfile")
@patch("agent.tools.actions.locate_app_executable", return_value=r"C:\Windows\notepad.exe")
def test_open_app_missing_uses_start(mock_loc, mock_start):
    r = open_app("notepad.exe")
    assert r["ok"] is True
    mock_start.assert_called_once()


def test_resolve_open_target_strips_clock_and_chrome():
    assert resolve_open_target("13:15 te  Google Chrome") == "chrome.exe"
    assert resolve_open_target("google chrome") == "chrome.exe"
    assert resolve_open_target("chrome") == "chrome.exe"
    assert resolve_open_target("chorme") == "chrome.exe"


@patch("agent.tools.actions.os.startfile")
@patch(
    "agent.tools.actions.locate_app_executable",
    return_value=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
)
def test_open_app_resolves_clock_prefixed_chrome(mock_loc, mock_start):
    r = open_app("13:15 te Google Chrome")
    assert r["ok"] is True
    assert "chrome.exe" in r["opened"].lower()
    mock_start.assert_called_once()


@patch("agent.tools.actions._run_powershell_proc")
def test_processes_kill_clipboard(mock_proc):
    mock_proc.return_value = type("P", (), {"returncode": 0, "stdout": b"[]", "stderr": b""})()
    assert get_processes(top=5)["ok"] is True
    assert kill_process(1234)["ok"] is True
    assert clipboard_read()["ok"] is True
    from agent.tools.actions import clipboard_write

    assert clipboard_write("hi")["ok"] is True


@patch("agent.tools.actions.run_powershell")
def test_clipboard_write_does_not_embed_raw_text(mock_ps):
    mock_ps.return_value = {"ok": True, "stdout": ""}
    from agent.tools.actions import clipboard_write

    payload = "'; calc; `\nnotepad"
    assert clipboard_write(payload)["ok"] is True
    cmd = mock_ps.call_args[0][0]
    assert "calc" not in cmd
    assert "notepad" not in cmd
    assert "FromBase64String" in cmd


@patch("agent.tools.actions.clipboard_read")
@patch("agent.tools.desktop.press_keys")
def test_read_selection(mock_keys, mock_clip, monkeypatch):
    import agent.tools.actions as actions

    monkeypatch.setattr(actions.time, "sleep", lambda _s: None)
    mock_keys.return_value = {"ok": True, "keys": "ctrl+c"}
    mock_clip.return_value = {"ok": True, "stdout": "secili", "content": "secili"}
    res = actions.read_selection()
    assert res["ok"] is True
    assert res.get("from_selection") is True
    assert res.get("content") == "secili"
    mock_keys.assert_called_once_with("ctrl+c")


def test_run_powershell_rejects_chain():
    result = run_powershell("Get-Date; notepad")
    assert result["ok"] is False


def test_kill_protected_pid():
    assert kill_process(0)["ok"] is False
    assert kill_process(4)["ok"] is False
    assert kill_process(4).get("error_code") == "protected_process"


@patch("agent.tools.actions._run_powershell_proc")
def test_kill_protected_name(mock_proc):
    mock_proc.return_value = type("P", (), {"returncode": 0, "stdout": b"csrss", "stderr": b""})()
    result = kill_process(100)
    assert result["ok"] is False
    assert result.get("error_code") == "protected_process"


def test_lock_workstation_ok(monkeypatch):
    import ctypes

    from agent.tools.actions import lock_workstation

    class User32:
        @staticmethod
        def LockWorkStation():
            return 1

    class Windll:
        user32 = User32()

    monkeypatch.setattr(ctypes, "windll", Windll, raising=False)
    res = lock_workstation()
    assert res["ok"] is True
    assert res.get("locked") is True


@patch("agent.tools.actions.run_powershell")
def test_empty_recycle_bin(mock_ps):
    from agent.tools.actions import empty_recycle_bin

    mock_ps.return_value = {"ok": True, "stdout": ""}
    res = empty_recycle_bin()
    assert res["ok"] is True
    assert res.get("emptied") is True
    mock_ps.assert_called_once()


def test_zip_and_unzip_roundtrip(tmp_path):
    from agent.tools.actions import unzip_path, zip_path

    src = tmp_path / "notes.txt"
    src.write_text("merhaba", encoding="utf-8")
    zipped = zip_path(str(src))
    assert zipped["ok"] is True
    archive = tmp_path / "notes.txt.zip"
    assert archive.exists()
    dest = tmp_path / "out"
    opened = unzip_path(str(archive), str(dest))
    assert opened["ok"] is True
    assert (dest / "notes.txt").read_text(encoding="utf-8") == "merhaba"


def test_unzip_rejects_zip_slip(tmp_path):
    import zipfile

    from agent.tools.actions import unzip_path

    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as zf:
        zf.writestr("../pwned.txt", "x")
    res = unzip_path(str(evil), str(tmp_path / "out"))
    assert res["ok"] is False
    assert res.get("error_code") == "zip_slip"
    assert not (tmp_path / "pwned.txt").exists()


@patch("agent.tools.actions.run_powershell")
def test_battery_status_absent(mock_ps):
    from agent.tools.actions import battery_status

    mock_ps.return_value = {"ok": True, "stdout": ""}
    res = battery_status()
    assert res["ok"] is True
    assert res.get("present") is False


@patch("agent.tools.actions.run_powershell")
def test_battery_status_percent(mock_ps):
    from agent.tools.actions import battery_status

    mock_ps.return_value = {
        "ok": True,
        "stdout": '{"EstimatedChargeRemaining": 81, "BatteryStatus": 2, "Name": "BAT"}',
    }
    res = battery_status()
    assert res["ok"] is True
    assert res.get("percent") == 81


def test_rename_path_keeps_suffix(tmp_path):
    from agent.tools.actions import rename_path

    src = tmp_path / "eski.txt"
    src.write_text("x", encoding="utf-8")
    res = rename_path(str(src), "yeni")
    assert res["ok"] is True
    dest = tmp_path / "yeni.txt"
    assert dest.exists()
    assert res.get("renamed") is True


def test_rename_path_rejects_existing(tmp_path):
    from agent.tools.actions import rename_path

    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("1", encoding="utf-8")
    b.write_text("2", encoding="utf-8")
    res = rename_path(str(a), "b.txt")
    assert res["ok"] is False
    assert res.get("error_code") == "already_exists"


def test_volume_control_mute(monkeypatch):
    from agent.tools import actions

    monkeypatch.setattr(actions, "_mute_get", lambda: False)
    monkeypatch.setattr(actions, "_mute_set", lambda muted: None)
    res = actions.volume_control("mute")
    assert res["ok"] is True
    assert res.get("volume") == "mute"


def test_volume_control_get(monkeypatch):
    from agent.tools import actions

    monkeypatch.setattr(actions, "_mute_get", lambda: True)
    res = actions.volume_control("get")
    assert res == {"ok": True, "volume": "mute", "read": True}


def test_volume_control_unmute_idempotent(monkeypatch):
    from agent.tools import actions

    calls: list[bool] = []

    monkeypatch.setattr(actions, "_mute_get", lambda: False)
    monkeypatch.setattr(actions, "_mute_set", lambda muted: calls.append(muted))
    res = actions.volume_control("unmute")
    assert res["ok"] is True
    assert res.get("volume") == "unmute"
    assert calls == []


def test_volume_control_up(monkeypatch):
    import ctypes

    from agent.tools.actions import volume_control

    taps: list[int] = []

    def _keybd(vk, scan, flags, extra):
        taps.append(vk)

    class User32:
        keybd_event = staticmethod(_keybd)

    class Windll:
        user32 = User32()

    monkeypatch.setattr(ctypes, "windll", Windll, raising=False)
    res = volume_control("up", 3)
    assert res["ok"] is True
    assert res.get("volume") == "up"
    assert res.get("steps") == 3
    assert taps == [0xAF, 0xAF, 0xAF, 0xAF, 0xAF, 0xAF]


def test_media_control_next(monkeypatch):
    import ctypes

    from agent.tools.actions import media_control

    calls: list[tuple] = []

    def _keybd(vk, scan, flags, extra):
        calls.append((vk, flags))

    class User32:
        keybd_event = staticmethod(_keybd)

    class Windll:
        user32 = User32()

    monkeypatch.setattr(ctypes, "windll", Windll, raising=False)
    res = media_control("next")
    assert res["ok"] is True
    assert res.get("media") == "next"
    assert calls


@patch("agent.tools.actions.run_powershell")
def test_brightness_control_set(mock_ps):
    from agent.tools.actions import brightness_control

    mock_ps.return_value = {"ok": True, "stdout": ""}
    res = brightness_control("set", 40)
    assert res["ok"] is True
    assert res.get("brightness") == 40
    cmd = mock_ps.call_args[0][0]
    assert "WmiSetBrightness(1,40)" in cmd
    assert ";" not in cmd


@patch("agent.tools.actions.run_powershell")
def test_brightness_control_get(mock_ps):
    from agent.tools.actions import brightness_control

    mock_ps.return_value = {"ok": True, "stdout": '{"CurrentBrightness": 70}'}
    res = brightness_control("get")
    assert res == {"ok": True, "brightness": 70, "read": True}


@patch("agent.tools.actions.run_powershell")
def test_brightness_control_up_unread_starts_at_50(mock_ps):
    from agent.tools.actions import brightness_control

    mock_ps.side_effect = [
        {"ok": False, "error": "no wmi"},
        {"ok": True, "stdout": ""},
    ]
    res = brightness_control("up")
    assert res["ok"] is True
    assert res.get("brightness") == 60
    assert "WmiSetBrightness(1,60)" in mock_ps.call_args_list[-1][0][0]


@patch("agent.tools.actions.run_powershell")
def test_wifi_status_up(mock_ps):
    from agent.tools.actions import wifi_status

    mock_ps.return_value = {
        "ok": True,
        "stdout": '{"Name": "Wi-Fi", "Status": "Up", "LinkSpeed": "866 Mbps"}',
    }
    res = wifi_status()
    assert res["ok"] is True
    assert res.get("connected") is True
    assert res["adapters"][0]["name"] == "Wi-Fi"


@patch("agent.tools.actions.run_powershell")
def test_theme_control_dark(mock_ps):
    from agent.tools.actions import theme_control

    mock_ps.return_value = {"ok": True, "stdout": ""}
    res = theme_control("dark")
    assert res["ok"] is True
    assert res.get("theme") == "dark"
    assert mock_ps.call_count == 2
    cmd = mock_ps.call_args_list[0][0][0]
    assert "Set-ItemProperty" in cmd
    assert ";" not in cmd
    assert "AppsUseLightTheme" in cmd


@patch("agent.tools.actions.run_powershell")
def test_theme_control_get(mock_ps):
    from agent.tools.actions import theme_control

    mock_ps.return_value = {"ok": True, "stdout": '{"AppsUseLightTheme": 0}'}
    res = theme_control("get")
    assert res == {"ok": True, "theme": "dark", "read": True}


@patch("agent.tools.actions.run_hidden")
def test_wifi_control_disconnect(mock_hidden):
    from agent.tools.actions import wifi_control

    mock_hidden.return_value = type("P", (), {"returncode": 0, "stdout": b"", "stderr": b""})()
    res = wifi_control("disconnect")
    assert res["ok"] is True
    assert res.get("wifi") == "disconnect"
    args = mock_hidden.call_args[0][0]
    assert args[:3] == ["netsh", "wlan", "disconnect"]


@patch("agent.tools.actions.run_hidden")
def test_wifi_control_connect_first_profile(mock_hidden):
    from agent.tools.actions import wifi_control

    profiles = (
        b"Profile information\n    All User Profile     : EvWifi\n"
        b"    All User Profile     : Other\n"
    )
    calls: list[list[str]] = []

    def _run(cmd, **_k):
        calls.append(list(cmd))
        out = profiles if "show" in cmd else b"ok"
        return type("P", (), {"returncode": 0, "stdout": out, "stderr": b""})()

    mock_hidden.side_effect = _run
    res = wifi_control("connect")
    assert res["ok"] is True
    assert res.get("profile") == "EvWifi"
    assert any("connect" in c for c in calls)


@patch("agent.tools.actions.run_powershell")
@patch(
    "agent.tools.actions.wifi_status",
    return_value={"ok": True, "connected": True, "adapters": [{"name": "Wi-Fi"}]},
)
def test_wifi_control_radio_off(mock_status, mock_ps):
    from agent.tools.actions import wifi_control

    mock_ps.return_value = {"ok": True, "stdout": ""}
    res = wifi_control("off")
    assert res["ok"] is True
    assert res.get("wifi") == "off"
    cmd = mock_ps.call_args[0][0]
    assert "Disable-NetAdapter" in cmd
    assert "Wi-Fi" in cmd


@patch("agent.tools.actions.run_powershell")
def test_bluetooth_control_off(mock_ps):
    from agent.tools.actions import bluetooth_control

    mock_ps.side_effect = [
        {
            "ok": True,
            "stdout": (
                '{"Name": "Bluetooth Network Connection",'
                ' "Status": "Up", "InterfaceDescription": "Bluetooth Adapter"}'
            ),
        },
        {"ok": True, "stdout": ""},
    ]
    res = bluetooth_control("off")
    assert res["ok"] is True
    assert res.get("bluetooth") == "off"
    cmd = mock_ps.call_args_list[1][0][0]
    assert "Disable-NetAdapter" in cmd
    assert ";" not in cmd


_NIGHT_OFF = bytes.fromhex("434201000a0201002a2a000000")


@patch("agent.tools.actions._nightlight_blob", return_value=_NIGHT_OFF)
@patch("agent.tools.actions._gamma_set")
def test_nightlight_control_on(mock_set, _blob):
    from agent.tools.actions import nightlight_control

    mock_set.return_value = None
    res = nightlight_control("on")
    assert res["ok"] is True
    assert res.get("nightlight") == "on"
    assert res.get("gamma") is True
    mock_set.assert_called_once_with(0.55, 0.82)


@patch("agent.tools.actions._nightlight_write", return_value=None)
@patch("agent.tools.actions._gamma_set")
def test_nightlight_control_writes_record(mock_gamma, mock_write):
    from agent.tools.actions import nightlight_control

    blob = bytearray(24)
    blob[18] = 0x13
    with patch("agent.tools.actions._nightlight_blob", return_value=bytes(blob)):
        res = nightlight_control("on")
    assert res == {"ok": True, "nightlight": "on"}
    mock_write.assert_called_once_with(True)
    mock_gamma.assert_not_called()


@patch("agent.tools.actions.run_powershell")
def test_focus_control_on(mock_ps):
    from agent.tools.actions import focus_control

    mock_ps.return_value = {"ok": True, "stdout": ""}
    res = focus_control("on")
    assert res["ok"] is True
    assert res.get("focus") == "on"
    cmd = mock_ps.call_args[0][0]
    assert "Set-ItemProperty" in cmd
    assert "NOC_GLOBAL_SETTING_TOASTS_ENABLED" in cmd
    assert ";" not in cmd


@patch("agent.tools.actions.run_powershell")
def test_focus_control_get(mock_ps):
    from agent.tools.actions import focus_control

    mock_ps.return_value = {
        "ok": True,
        "stdout": '{"NOC_GLOBAL_SETTING_TOASTS_ENABLED": 0}',
    }
    res = focus_control("get")
    assert res == {"ok": True, "focus": "on", "read": True}


@patch("agent.tools.actions.run_powershell")
def test_privacy_control_camera_off(mock_ps):
    from agent.tools.actions import privacy_control

    mock_ps.return_value = {"ok": True, "stdout": ""}
    res = privacy_control("camera", "off")
    assert res["ok"] is True
    assert res.get("privacy") == "off"
    assert res.get("target") == "camera"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("Set-ItemProperty" in c and "Deny" in c and "webcam" in c for c in cmds)
    assert all(";" not in c for c in cmds)


@patch("agent.tools.actions.run_powershell")
def test_privacy_control_mic_get(mock_ps):
    from agent.tools.actions import privacy_control

    mock_ps.return_value = {"ok": True, "stdout": '{"Value": "Deny"}'}
    res = privacy_control("mikrofon", "get")
    assert res == {
        "ok": True,
        "privacy": "off",
        "target": "microphone",
        "read": True,
    }


@patch("agent.tools.actions.run_hidden")
def test_battery_saver_on(mock_hidden):
    from agent.tools.actions import battery_saver_control

    mock_hidden.return_value = type("P", (), {"returncode": 0, "stdout": b"", "stderr": b""})()
    res = battery_saver_control("on")
    assert res["ok"] is True
    assert res.get("battery_saver") == "on"
    assert res.get("threshold") == 100
    cmds = [" ".join(c[0][0]) for c in mock_hidden.call_args_list]
    assert any("setdcvalueindex" in c.lower() and "100" in c for c in cmds)
    assert any("setactive" in c.lower() for c in cmds)
    assert all(";" not in c for c in cmds)


@patch("agent.tools.actions.run_hidden")
def test_battery_saver_get(mock_hidden):
    from agent.tools.actions import battery_saver_control

    mock_hidden.return_value = type(
        "P",
        (),
        {
            "returncode": 0,
            "stdout": b"Current DC Power Setting Index: 0x00000064\n",
            "stderr": b"",
        },
    )()
    res = battery_saver_control("get")
    assert res == {"ok": True, "battery_saver": "on", "threshold": 100, "read": True}


@patch("agent.tools.actions.run_powershell")
def test_nearby_share_off(mock_ps):
    from agent.tools.actions import nearby_share_control

    mock_ps.return_value = {"ok": True, "stdout": ""}
    res = nearby_share_control("off")
    assert res["ok"] is True
    assert res.get("nearby_share") == "off"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("Set-ItemProperty" in c and "0" in c for c in cmds)
    assert all(";" not in c for c in cmds)


@patch("agent.tools.actions.run_powershell")
def test_nearby_share_get(mock_ps):
    from agent.tools.actions import nearby_share_control

    mock_ps.return_value = {
        "ok": True,
        "stdout": '{"CdpSessionUserAuthzPolicy": 1, "NearShareChannelUserAuthZPolicy": 0}',
    }
    res = nearby_share_control("get")
    assert res == {"ok": True, "nearby_share": "on", "read": True}


@patch("agent.tools.actions.run_powershell")
def test_airplane_on(mock_ps):
    from agent.tools.actions import airplane_control

    mock_ps.return_value = {"ok": True, "stdout": ""}
    res = airplane_control("on")
    assert res["ok"] is True
    assert res.get("airplane") == "on"
    cmd = mock_ps.call_args[0][0]
    assert "SystemRadioState" in cmd
    assert "1" in cmd
    assert ";" not in cmd


def test_admin_writes_are_a_fixed_list():
    from agent.tools.actions import ADMIN_MESSAGE, ADMIN_WRITES, _fail_admin

    denied = _fail_admin("Access is denied", "Yazilamadi")
    assert denied["ok"] is False
    assert denied["error_code"] == "admin_required"
    assert denied["error"] == ADMIN_MESSAGE
    other = _fail_admin("disk dolu", "Yazilamadi")
    assert other["error_code"] == "unsupported"
    assert other["error"] == "disk dolu"
    blank = _fail_admin("  ", "Yazilamadi")
    assert blank["error"] == "Yazilamadi"
    names = [name for name, when in ADMIN_WRITES]
    assert names == [
        "wifi_control",
        "bluetooth_control",
        "airplane_control",
        "touchpad_control",
        "touchscreen_control",
        "hotspot_control",
        "metered_control",
    ]
    assert all("get" not in when for _, when in ADMIN_WRITES)


@patch("agent.tools.actions.run_powershell")
def test_airplane_get_does_not_ask_admin(mock_ps):
    from agent.tools.actions import airplane_control

    mock_ps.return_value = {"ok": False, "error": "Access is denied"}
    res = airplane_control("get")
    assert res["ok"] is False
    assert res.get("error_code") == "unsupported"
    assert res.get("error") == "Ucak modu okunamadi"


@patch("agent.tools.actions.run_powershell")
def test_airplane_get(mock_ps):
    from agent.tools.actions import airplane_control

    mock_ps.return_value = {"ok": True, "stdout": '{"(default)": 1}'}
    res = airplane_control("get")
    assert res == {"ok": True, "airplane": "on", "read": True}


@patch("agent.tools.actions.run_powershell")
def test_airplane_write_admin_required(mock_ps):
    from agent.tools.actions import ADMIN_MESSAGE, airplane_control

    mock_ps.return_value = {"ok": False, "error": "Requested registry access is not allowed."}
    res = airplane_control("off")
    assert res["ok"] is False
    assert res.get("error_code") == "admin_required"
    assert res.get("error") == ADMIN_MESSAGE


@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=0)
def test_hotspot_write_admin_required(mock_dw, mock_set):
    from agent.tools.actions import ADMIN_MESSAGE, hotspot_control

    mock_set.return_value = {"ok": False, "stderr": "Erişim engellendi"}
    res = hotspot_control("on")
    assert res["ok"] is False
    assert res.get("error_code") == "admin_required"
    assert res.get("error") == ADMIN_MESSAGE
    mock_dw.assert_called()


@patch("agent.tools.actions.run_powershell")
def test_touchpad_write_admin_required(mock_ps):
    from agent.tools.actions import ADMIN_MESSAGE, touchpad_control

    mock_ps.side_effect = [
        {
            "ok": True,
            "stdout": '{"InstanceId": "HID\\\\TP1", "Status": "OK", "FriendlyName": "Touchpad"}',
        },
        {"ok": False, "error": "Access is denied"},
    ]
    res = touchpad_control("off")
    assert res["ok"] is False
    assert res.get("error_code") == "admin_required"
    assert res.get("error") == ADMIN_MESSAGE


@patch("agent.tools.actions.run_powershell")
def test_explorer_control_hidden_on(mock_ps):
    from agent.tools.actions import explorer_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"Hidden": 2}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = explorer_control("hidden", "on")
    assert res["ok"] is True
    assert res.get("explorer") == "on"
    assert res.get("target") == "hidden"
    assert res.get("read") is not True
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("Set-ItemProperty" in c and "Hidden" in c and "1" in c for c in cmds)
    assert all(";" not in c for c in cmds)


@patch("agent.tools.actions._reg_dword", return_value=1)
def test_explorer_hidden_get(mock_dw):
    from agent.tools.actions import explorer_control

    res = explorer_control("hidden", "get")
    assert res == {"ok": True, "explorer": "on", "target": "hidden", "read": True}
    mock_dw.assert_called()


@patch("agent.tools.actions._contrast_get", return_value=True)
def test_accessibility_contrast_get(mock_get):
    from agent.tools.actions import accessibility_control

    res = accessibility_control("contrast", "get")
    assert res == {"ok": True, "accessibility": "on", "target": "contrast", "read": True}
    mock_get.assert_called_once()


@patch("agent.tools.actions.run_powershell")
def test_touchpad_control_get(mock_ps):
    from agent.tools.actions import touchpad_control

    mock_ps.return_value = {
        "ok": True,
        "stdout": '{"InstanceId": "HID\\\\TP1", "Status": "OK", "FriendlyName": "Touchpad"}',
    }
    res = touchpad_control("get")
    assert res == {"ok": True, "touchpad": "on", "read": True}


@patch("agent.tools.actions._reg_dword", return_value=1)
def test_hotspot_control_get(mock_dw):
    from agent.tools.actions import hotspot_control

    res = hotspot_control("get")
    assert res == {"ok": True, "hotspot": "on", "read": True}
    mock_dw.assert_called()


@patch("agent.tools.actions._contrast_set")
@patch("agent.tools.actions._contrast_get", return_value=False)
def test_accessibility_contrast_on(mock_get, mock_set):
    from agent.tools.actions import accessibility_control

    mock_set.return_value = None
    res = accessibility_control("contrast", "on")
    assert res["ok"] is True
    assert res.get("accessibility") == "on"
    assert res.get("target") == "contrast"
    mock_set.assert_called_once_with(True)


@patch("agent.tools.actions.popen_hidden")
@patch("agent.tools.actions._a11y_proc_running", return_value=False)
def test_accessibility_narrator_on(mock_run, mock_popen):
    from agent.tools.actions import accessibility_control

    res = accessibility_control("narrator", "on")
    assert res["ok"] is True
    assert res.get("accessibility") == "on"
    mock_popen.assert_called_once()
    assert mock_popen.call_args[0][0][0] == "narrator.exe"


@patch("agent.tools.actions._colorfilter_set")
@patch("agent.tools.actions._colorfilter_get", return_value=False)
def test_accessibility_colorfilter_on(mock_get, mock_set):
    from agent.tools.actions import accessibility_control

    mock_set.return_value = None
    res = accessibility_control("colorfilter", "on")
    assert res["ok"] is True
    assert res.get("accessibility") == "on"
    assert res.get("target") == "colorfilter"
    mock_set.assert_called_once_with(True)


@patch("agent.tools.actions._taskbar_autohide_set")
@patch("agent.tools.actions._taskbar_autohide_get", return_value=False)
def test_taskbar_autohide_on(mock_get, mock_set):
    from agent.tools.actions import taskbar_control

    mock_set.return_value = None
    res = taskbar_control("autohide", "on")
    assert res["ok"] is True
    assert res.get("taskbar") == "on"
    assert res.get("target") == "autohide"
    mock_set.assert_called_once_with(True)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_taskbar_widgets_off(mock_ps, mock_refresh):
    from agent.tools.actions import taskbar_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"TaskbarDa": 1}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = taskbar_control("widgets", "off")
    assert res["ok"] is True
    assert res.get("taskbar") == "off"
    assert res.get("target") == "widgets"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("Set-ItemProperty" in c and "TaskbarDa" in c and "0" in c for c in cmds)
    mock_refresh.assert_called_once()


def test_nightlight_blob_states():
    from agent.tools.actions import _nightlight_from_blob

    off = bytes.fromhex("434201000a0201002a2a000000")
    assert _nightlight_from_blob(off) is False
    long_off = bytearray(24)
    long_off[18] = 0x13
    assert _nightlight_from_blob(bytes(long_off)) is False
    long_on = bytearray(24)
    long_on[18] = 0x15
    assert _nightlight_from_blob(bytes(long_on)) is True
    assert _nightlight_from_blob(b"\x00" * 30) is None
    assert _nightlight_from_blob(b"") is None


def test_nightlight_apply_known_layout():
    from agent.tools.actions import _nightlight_apply, _nightlight_from_blob

    off = bytearray(24)
    off[18] = 0x13
    turned = _nightlight_apply(bytes(off), True)
    assert turned is not None
    assert _nightlight_from_blob(turned) is True
    back = _nightlight_apply(turned, False)
    assert back is not None
    assert _nightlight_from_blob(back) is False
    factory = bytes.fromhex("434201000a0201002a2a000000")
    assert _nightlight_apply(factory, True) is None


@patch("agent.tools.actions._nightlight_enabled", return_value=False)
def test_nightlight_get_reads_record(mock_state):
    from agent.tools.actions import nightlight_control

    res = nightlight_control("get")
    assert res["ok"] is True
    assert res.get("nightlight") == "off"
    assert res.get("record") is True
    mock_state.assert_called_once()


@patch("agent.tools.actions._nightlight_enabled", return_value=None)
def test_nightlight_get_unknown_layout(mock_state):
    from agent.tools.actions import nightlight_control

    res = nightlight_control("durum")
    assert res["ok"] is False
    assert res.get("error_code") == "unsupported"
    mock_state.assert_called_once()


@patch("agent.tools.actions._display_topology", return_value="internal")
def test_display_get_reads_topology(mock_topo):
    from agent.tool_schemas import DisplayArgs
    from agent.tools.actions import display_control

    assert DisplayArgs(mode="durum").mode == "get"
    res = display_control("get")
    assert res == {"ok": True, "display": "internal", "read": True}
    mock_topo.assert_called_once()


@patch("agent.tools.actions._display_topology", return_value=None)
def test_display_get_unreadable(mock_topo):
    from agent.tools.actions import display_control

    res = display_control("status")
    assert res["ok"] is False
    assert res.get("error_code") == "unsupported"
    mock_topo.assert_called_once()


def test_playback_marks_default_only():
    from agent.tools.actions import _playback_stamp_default

    rows = [
        {"id": "{0.0.0.00000000}.{AAA}", "name": "Speakers"},
        {"id": "{0.0.0.00000000}.{BBB}", "name": "Headphones"},
    ]
    _playback_stamp_default(rows, "{0.0.0.00000000}.{bbb}")
    assert "default" not in rows[0]
    assert rows[1]["default"] is True
    fresh = [{"id": "{0.0.0.00000000}.{AAA}", "name": "Speakers"}]
    _playback_stamp_default(fresh, None)
    assert "default" not in fresh[0]


@patch("agent.tools.actions.popen_hidden")
def test_display_control_extend(mock_popen):
    from agent.tools.actions import display_control

    res = display_control("extend")
    assert res["ok"] is True
    assert res.get("display") == "extend"
    mock_popen.assert_called_once()
    cmd = mock_popen.call_args[0][0]
    assert cmd[0] == "DisplaySwitch.exe"
    assert "/extend" in cmd


@patch("agent.tools.actions._playback_set")
@patch("agent.tools.actions._playback_devices")
def test_playback_control_speaker(mock_devs, mock_set):
    from agent.tools.actions import playback_control

    mock_devs.return_value = [{"id": "dev1", "name": "Speakers (Realtek)"}]
    mock_set.return_value = None
    res = playback_control("speaker")
    assert res["ok"] is True
    assert res.get("playback") == "speaker"
    assert res.get("device") == "Speakers (Realtek)"
    mock_set.assert_called_once_with("dev1")


@patch("agent.tools.actions.run_powershell")
def test_touchpad_control_off(mock_ps):
    from agent.tools.actions import touchpad_control

    mock_ps.side_effect = [
        {
            "ok": True,
            "stdout": '{"InstanceId": "HID\\\\TP1", "Status": "OK", "FriendlyName": "Touchpad"}',
        },
        {"ok": True, "stdout": ""},
    ]
    res = touchpad_control("off")
    assert res["ok"] is True
    assert res.get("touchpad") == "off"
    assert "Disable-PnpDevice" in mock_ps.call_args_list[-1][0][0]


@patch("agent.tools.actions.run_powershell")
@patch("agent.tools.actions._reg_dword", return_value=0)
def test_hotspot_control_on(mock_dw, mock_ps):
    from agent.tools.actions import hotspot_control

    mock_ps.return_value = {"ok": True, "stdout": ""}
    res = hotspot_control("on")
    assert res["ok"] is True
    assert res.get("hotspot") == "on"
    cmds = [c.args[0] for c in mock_ps.call_args_list]
    assert any("EnabledTethering" in c and "-Value 1" in c for c in cmds)
    assert any("Start-Service icssvc" in c for c in cmds)


@patch("agent.tools.actions._powercfg")
def test_powerplan_control_high(mock_pc):
    from agent.tools.actions import powerplan_control

    mock_pc.return_value = {"ok": True, "stdout": ""}
    res = powerplan_control("high")
    assert res["ok"] is True
    assert res.get("powerplan") == "high"
    mock_pc.assert_called_once_with(["/setactive", "SCHEME_MAX"])


@patch("agent.tools.actions._powercfg")
def test_powerplan_control_get(mock_pc):
    from agent.tools.actions import powerplan_control

    mock_pc.return_value = {"ok": True, "stdout": "Power Scheme GUID: xx (High performance)"}
    res = powerplan_control("get")
    assert res == {"ok": True, "powerplan": "high", "read": True}
    mock_pc.assert_called_once_with(["/getactivescheme"])


@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=None)
def test_appearance_transparency_missing_is_on(mock_dw, mock_set):
    from agent.tools.actions import appearance_control

    res = appearance_control("transparency", "get")
    assert res == {
        "ok": True,
        "appearance": "on",
        "target": "transparency",
        "read": True,
    }
    mock_set.assert_not_called()


@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=1)
def test_appearance_transparency_off(mock_dw, mock_set):
    from agent.tools.actions import appearance_control

    mock_set.return_value = {"ok": True}
    res = appearance_control("seffaflik", "off")
    assert res["ok"] is True
    assert res.get("appearance") == "off"
    assert res.get("target") == "transparency"
    assert mock_set.call_args[0][1] == "EnableTransparency"
    assert mock_set.call_args[0][2] == 0


@patch("agent.tools.actions._animation_set")
@patch("agent.tools.actions._animation_get", return_value=True)
def test_appearance_animation_off(mock_get, mock_set):
    from agent.tools.actions import appearance_control

    mock_set.return_value = None
    res = appearance_control("animation", "off")
    assert res["ok"] is True
    assert res.get("appearance") == "off"
    mock_set.assert_called_once_with(False)


@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=1)
def test_notification_control_off(mock_dw, mock_set):
    from agent.tools.actions import notification_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = notification_control("off")
    assert res["ok"] is True
    assert res.get("notifications") == "off"
    mock_set.assert_called_once_with(
        r"HKCU:\Software\Microsoft\Windows\CurrentVersion\PushNotifications",
        "ToastEnabled",
        0,
    )


@patch("agent.tools.actions._idle_apply")
def test_idle_control_never(mock_apply):
    from agent.tools.actions import idle_control

    mock_apply.return_value = {"ok": True, "stdout": ""}
    res = idle_control("display", "never")
    assert res["ok"] is True
    assert res.get("idle") == "never"
    assert res.get("target") == "display"
    assert res.get("seconds") == 0
    mock_apply.assert_called_once_with("SUB_VIDEO", "VIDEOIDLE", 0)


@patch("agent.tools.actions._powercfg")
def test_idle_control_get(mock_pc):
    from agent.tools.actions import idle_control

    mock_pc.return_value = {
        "ok": True,
        "stdout": "Current AC Power Setting Index: 0x00000000",
    }
    res = idle_control("display", "get")
    assert res == {
        "ok": True,
        "idle": "never",
        "target": "display",
        "seconds": 0,
        "read": True,
    }
    mock_pc.assert_called_once()


@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=0)
def test_gamemode_control_on(mock_dw, mock_set):
    from agent.tools.actions import gamemode_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = gamemode_control("on")
    assert res["ok"] is True
    assert res.get("gamemode") == "on"
    assert [c.args[1] for c in mock_set.call_args_list] == [
        "AllowAutoGameMode",
        "AutoGameModeEnabled",
    ]


@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=0)
def test_snippingkey_control_on(mock_dw, mock_set):
    from agent.tools.actions import snippingkey_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = snippingkey_control("on")
    assert res["ok"] is True
    assert res.get("snippingkey") == "on"
    mock_set.assert_called_once_with(
        r"HKCU:\Control Panel\Keyboard",
        "PrintScreenKey",
        1,
    )


@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=0)
def test_storage_sense_control_on(mock_dw, mock_set):
    from agent.tools.actions import storage_sense_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = storage_sense_control("on")
    assert res["ok"] is True
    assert res.get("storage_sense") == "on"
    assert mock_set.call_args[0][1] == "01"


@patch("agent.tools.actions._rotation_lock_set")
@patch("agent.tools.actions._rotation_lock_get", return_value=False)
def test_rotation_control_on(mock_get, mock_set):
    from agent.tools.actions import rotation_control

    mock_set.return_value = None
    res = rotation_control("on")
    assert res["ok"] is True
    assert res.get("rotation") == "on"
    mock_set.assert_called_once_with(True)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions._preview_pane_set")
@patch("agent.tools.actions._preview_pane_get", return_value=True)
def test_explorer_preview_off(mock_get, mock_set, mock_refresh):
    from agent.tools.actions import explorer_control

    mock_set.return_value = None
    res = explorer_control("preview", "off")
    assert res["ok"] is True
    assert res.get("explorer") == "off"
    mock_set.assert_called_once_with(False)
    mock_refresh.assert_called_once()


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_taskbar_taskview_off(mock_ps, mock_refresh):
    from agent.tools.actions import taskbar_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"ShowTaskViewButton": 1}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = taskbar_control("taskview", "off")
    assert res["ok"] is True
    assert res.get("target") == "taskview"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("ShowTaskViewButton" in c and "0" in c for c in cmds)


@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=1)
def test_metered_control_on(mock_dw, mock_set):
    from agent.tools.actions import metered_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = metered_control("on")
    assert res["ok"] is True
    assert res.get("metered") == "on"
    assert mock_set.call_args[0][2] == 2


@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=1)
def test_snap_control_off(mock_dw, mock_set):
    from agent.tools.actions import snap_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = snap_control("off")
    assert res["ok"] is True
    assert res.get("snap") == "off"


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=0)
def test_clockseconds_control_on(mock_dw, mock_set, mock_refresh):
    from agent.tools.actions import clockseconds_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = clockseconds_control("on")
    assert res["ok"] is True
    assert res.get("clockseconds") == "on"
    mock_refresh.assert_called_once()


@patch("agent.tools.actions.run_powershell")
def test_touchscreen_control_off(mock_ps):
    from agent.tools.actions import touchscreen_control

    mock_ps.side_effect = [
        {
            "ok": True,
            "stdout": (
                '{"InstanceId": "HID\\\\TS1", "Status": "OK",'
                ' "FriendlyName": "Touch screen"}'
            ),
        },
        {"ok": True, "stdout": ""},
    ]
    res = touchscreen_control("off")
    assert res["ok"] is True
    assert res.get("touchscreen") == "off"
    assert "Disable-PnpDevice" in mock_ps.call_args_list[-1][0][0]


@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=1)
def test_capture_control_off(mock_dw, mock_set):
    from agent.tools.actions import capture_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = capture_control("off")
    assert res["ok"] is True
    assert res.get("capture") == "off"
    assert [c.args[1] for c in mock_set.call_args_list] == [
        "AppCaptureEnabled",
        "GameDVR_Enabled",
    ]


@patch("agent.tools.actions._mouseacc_set")
@patch("agent.tools.actions._mouseacc_get", return_value=True)
def test_mouseacc_control_off(mock_get, mock_set):
    from agent.tools.actions import mouseacc_control

    mock_set.return_value = None
    res = mouseacc_control("off")
    assert res["ok"] is True
    assert res.get("mouseacc") == "off"
    mock_set.assert_called_once_with(False)


@patch("agent.tools.actions._filter_set")
@patch("agent.tools.actions._filter_get", return_value=False)
def test_accessibility_filter_on(mock_get, mock_set):
    from agent.tools.actions import accessibility_control

    mock_set.return_value = None
    res = accessibility_control("filter", "on")
    assert res["ok"] is True
    assert res.get("accessibility") == "on"
    assert res.get("target") == "filter"
    mock_set.assert_called_once_with(True)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=0)
def test_taskbar_combine_off(mock_dw, mock_set, mock_refresh):
    from agent.tools.actions import taskbar_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = taskbar_control("combine", "off")
    assert res["ok"] is True
    assert res.get("taskbar") == "off"
    assert res.get("target") == "combine"
    assert [(c[0][1], c[0][2]) for c in mock_set.call_args_list] == [
        ("TaskbarGlomLevel", 2),
        ("TaskbarGlomming", 0),
    ]
    mock_refresh.assert_called_once()


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_explorer_checkbox_on(mock_ps, mock_refresh):
    from agent.tools.actions import explorer_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"AutoCheckSelect": 0}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = explorer_control("checkbox", "on")
    assert res["ok"] is True
    assert res.get("explorer") == "on"
    assert res.get("target") == "checkbox"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("AutoCheckSelect" in c and "1" in c for c in cmds)
    mock_refresh.assert_called_once()


@patch("agent.tools.actions._togglekeys_set")
@patch("agent.tools.actions._togglekeys_get", return_value=False)
def test_accessibility_togglekeys_on(mock_get, mock_set):
    from agent.tools.actions import accessibility_control

    mock_set.return_value = None
    res = accessibility_control("togglekeys", "on")
    assert res["ok"] is True
    assert res.get("target") == "togglekeys"
    mock_set.assert_called_once_with(True)


@patch("agent.tools.actions._mousekeys_set")
@patch("agent.tools.actions._mousekeys_get", return_value=True)
def test_accessibility_mousekeys_off(mock_get, mock_set):
    from agent.tools.actions import accessibility_control

    mock_set.return_value = None
    res = accessibility_control("mousekeys", "off")
    assert res["ok"] is True
    assert res.get("target") == "mousekeys"
    mock_set.assert_called_once_with(False)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=1)
def test_taskbar_align_left(mock_dw, mock_set, mock_refresh):
    from agent.tools.actions import taskbar_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = taskbar_control("align", "left")
    assert res["ok"] is True
    assert res.get("taskbar") == "left"
    assert res.get("target") == "align"
    mock_set.assert_called_once()
    assert mock_set.call_args[0][1] == "TaskbarAl"
    assert mock_set.call_args[0][2] == 0
    mock_refresh.assert_called_once()


@patch("agent.tools.actions._reg_dword", return_value=0)
def test_taskbar_align_get(mock_dw):
    from agent.tools.actions import taskbar_control

    res = taskbar_control("align", "get")
    assert res == {"ok": True, "taskbar": "left", "target": "align", "read": True}
    mock_dw.assert_called()


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=1)
def test_appearance_scrollbar_on(mock_dw, mock_set, mock_refresh):
    from agent.tools.actions import appearance_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = appearance_control("scrollbar", "on")
    assert res["ok"] is True
    assert res.get("target") == "scrollbar"
    assert mock_set.call_args[0][1] == "DynamicScrollbars"
    assert mock_set.call_args[0][2] == 0
    mock_refresh.assert_called_once()


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=0)
def test_appearance_shake_off(mock_dw, mock_set, mock_refresh):
    from agent.tools.actions import appearance_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = appearance_control("shake", "off")
    assert res["ok"] is True
    assert res.get("appearance") == "off"
    assert res.get("target") == "shake"
    assert mock_set.call_args[0][1] == "DisallowShaking"
    assert mock_set.call_args[0][2] == 1


@patch("agent.tools.actions._vanish_set")
@patch("agent.tools.actions._vanish_get", return_value=False)
def test_pointerfx_vanish_on(mock_get, mock_set):
    from agent.tools.actions import pointerfx_control

    mock_set.return_value = None
    res = pointerfx_control("vanish", "on")
    assert res["ok"] is True
    assert res.get("pointerfx") == "on"
    assert res.get("target") == "vanish"
    mock_set.assert_called_once_with(True)


@patch("agent.tools.actions._trails_set")
@patch("agent.tools.actions._trails_get", return_value=True)
def test_pointerfx_trails_off(mock_get, mock_set):
    from agent.tools.actions import pointerfx_control

    mock_set.return_value = None
    res = pointerfx_control("trails", "off")
    assert res["ok"] is True
    assert res.get("target") == "trails"
    mock_set.assert_called_once_with(False)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=0)
def test_appearance_accent_on(mock_dw, mock_set, mock_refresh):
    from agent.tools.actions import appearance_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = appearance_control("accent", "on")
    assert res["ok"] is True
    assert res.get("target") == "accent"
    assert mock_set.call_args[0][1] == "ColorPrevalence"
    assert mock_set.call_args[0][2] == 1


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=1)
def test_appearance_peek_off(mock_dw, mock_set, mock_refresh):
    from agent.tools.actions import appearance_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = appearance_control("peek", "off")
    assert res["ok"] is True
    assert res.get("target") == "peek"
    assert mock_set.call_args[0][1] == "EnableAeroPeek"
    assert mock_set.call_args[0][2] == 0


@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=0)
def test_autoplay_control_off(mock_dw, mock_set):
    from agent.tools.actions import autoplay_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = autoplay_control("off")
    assert res["ok"] is True
    assert res.get("autoplay") == "off"
    assert mock_set.call_args[0][1] == "DisableAutoplay"
    assert mock_set.call_args[0][2] == 1


@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=0)
def test_mono_control_on(mock_dw, mock_set):
    from agent.tools.actions import mono_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = mono_control("on")
    assert res["ok"] is True
    assert res.get("mono") == "on"
    assert mock_set.call_args[0][1] == "AccessibilityMonoMixState"
    assert mock_set.call_args[0][2] == 1


@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=2)
def test_pointerfx_inactive_off(mock_dw, mock_set):
    from agent.tools.actions import pointerfx_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = pointerfx_control("inactive", "off")
    assert res["ok"] is True
    assert res.get("target") == "inactive"
    assert mock_set.call_args[0][1] == "MouseWheelRouting"
    assert mock_set.call_args[0][2] == 0


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=0)
def test_appearance_drag_on(mock_dw, mock_set, mock_refresh):
    from agent.tools.actions import appearance_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = appearance_control("drag", "on")
    assert res["ok"] is True
    assert res.get("target") == "drag"
    assert mock_set.call_args[0][1] == "DragFullWindows"
    assert mock_set.call_args[0][2] == 1


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_explorer_launch_on(mock_ps, mock_refresh):
    from agent.tools.actions import explorer_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"LaunchTo": 2}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = explorer_control("launch", "on")
    assert res["ok"] is True
    assert res.get("target") == "launch"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("LaunchTo" in c and "1" in c for c in cmds)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_taskbar_endtask_on(mock_ps, mock_refresh):
    from agent.tools.actions import taskbar_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"TaskbarDeveloperSettings": 0}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = taskbar_control("endtask", "on")
    assert res["ok"] is True
    assert res.get("target") == "endtask"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("TaskbarDeveloperSettings" in c and "1" in c for c in cmds)


@patch("agent.tools.actions._clicklock_set")
@patch("agent.tools.actions._clicklock_get", return_value=False)
def test_pointerfx_clicklock_on(mock_get, mock_set):
    from agent.tools.actions import pointerfx_control

    mock_set.return_value = None
    res = pointerfx_control("clicklock", "on")
    assert res["ok"] is True
    assert res.get("target") == "clicklock"
    mock_set.assert_called_once_with(True)


@patch("agent.tools.actions._swap_set")
@patch("agent.tools.actions._swap_get", return_value=True)
def test_pointerfx_swap_off(mock_get, mock_set):
    from agent.tools.actions import pointerfx_control

    mock_set.return_value = None
    res = pointerfx_control("swap", "off")
    assert res["ok"] is True
    assert res.get("target") == "swap"
    mock_set.assert_called_once_with(False)


@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=0)
def test_pointerfx_reverse_on(mock_dw, mock_set):
    from agent.tools.actions import pointerfx_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = pointerfx_control("reverse", "on")
    assert res["ok"] is True
    assert res.get("target") == "reverse"
    assert mock_set.call_args[0][1] == "FlipFlopWheel"
    assert mock_set.call_args[0][2] == 1


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_explorer_superhidden_on(mock_ps, mock_refresh):
    from agent.tools.actions import explorer_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"ShowSuperHidden": 0}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = explorer_control("superhidden", "on")
    assert res["ok"] is True
    assert res.get("target") == "superhidden"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("ShowSuperHidden" in c and "1" in c for c in cmds)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_taskbar_copilot_off(mock_ps, mock_refresh):
    from agent.tools.actions import taskbar_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"ShowCopilotButton": 1}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = taskbar_control("copilot", "off")
    assert res["ok"] is True
    assert res.get("target") == "copilot"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("ShowCopilotButton" in c and "0" in c for c in cmds)


@patch("agent.tools.actions._taskbar_tray_refresh")
@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=0)
def test_taskbar_touchkb_on(mock_dw, mock_set, mock_refresh):
    from agent.tools.actions import taskbar_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = taskbar_control("touchkb", "on")
    assert res["ok"] is True
    assert res.get("target") == "touchkb"
    assert mock_set.call_args[0][1] == "TipbandDesiredVisibility"
    assert mock_set.call_args[0][2] == 1
    mock_refresh.assert_called_once()


@patch("agent.tools.actions._screensaver_set")
@patch("agent.tools.actions._screensaver_get", return_value=True)
def test_appearance_screensaver_off(mock_get, mock_set):
    from agent.tools.actions import appearance_control

    mock_set.return_value = None
    res = appearance_control("screensaver", "off")
    assert res["ok"] is True
    assert res.get("target") == "screensaver"
    mock_set.assert_called_once_with(False)


@patch("agent.tools.actions._sonar_set")
@patch("agent.tools.actions._sonar_get", return_value=False)
def test_pointerfx_sonar_on(mock_get, mock_set):
    from agent.tools.actions import pointerfx_control

    mock_set.return_value = None
    res = pointerfx_control("sonar", "on")
    assert res["ok"] is True
    assert res.get("target") == "sonar"
    mock_set.assert_called_once_with(True)


@patch("agent.tools.actions._cues_set")
@patch("agent.tools.actions._cues_get", return_value=False)
def test_appearance_cues_on(mock_get, mock_set):
    from agent.tools.actions import appearance_control

    mock_set.return_value = None
    res = appearance_control("cues", "on")
    assert res["ok"] is True
    assert res.get("target") == "cues"
    mock_set.assert_called_once_with(True)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_explorer_menus_on(mock_ps, mock_refresh):
    from agent.tools.actions import explorer_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"AlwaysShowMenus": 0}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = explorer_control("menus", "on")
    assert res["ok"] is True
    assert res.get("target") == "menus"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("AlwaysShowMenus" in c and "1" in c for c in cmds)


@patch("agent.tools.actions._taskbar_tray_refresh")
@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=0)
def test_taskbar_pen_on(mock_dw, mock_set, mock_refresh):
    from agent.tools.actions import taskbar_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = taskbar_control("pen", "on")
    assert res["ok"] is True
    assert res.get("target") == "pen"
    assert mock_set.call_args[0][1] == "PenWorkspaceButtonDesiredVisibility"
    assert mock_set.call_args[0][2] == 1
    mock_refresh.assert_called_once()


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_taskbar_chat_off(mock_ps, mock_refresh):
    from agent.tools.actions import taskbar_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"TaskbarMn": 1}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = taskbar_control("chat", "off")
    assert res["ok"] is True
    assert res.get("target") == "chat"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("TaskbarMn" in c and "0" in c for c in cmds)


@patch("agent.tools.actions._beep_set")
@patch("agent.tools.actions._beep_get", return_value=False)
def test_appearance_beep_on(mock_get, mock_set):
    from agent.tools.actions import appearance_control

    mock_set.return_value = None
    res = appearance_control("beep", "on")
    assert res["ok"] is True
    assert res.get("target") == "beep"
    mock_set.assert_called_once_with(True)


@patch("agent.tools.actions._cleartype_set")
@patch("agent.tools.actions._cleartype_get", return_value=True)
def test_appearance_cleartype_off(mock_get, mock_set):
    from agent.tools.actions import appearance_control

    mock_set.return_value = None
    res = appearance_control("cleartype", "off")
    assert res["ok"] is True
    assert res.get("target") == "cleartype"
    mock_set.assert_called_once_with(False)


@patch("agent.tools.actions._hover_set")
@patch("agent.tools.actions._hover_get", return_value=False)
def test_pointerfx_hover_on(mock_get, mock_set):
    from agent.tools.actions import pointerfx_control

    mock_set.return_value = None
    res = pointerfx_control("hover", "on")
    assert res["ok"] is True
    assert res.get("target") == "hover"
    mock_set.assert_called_once_with(True)


@patch("agent.tools.actions._shadow_set")
@patch("agent.tools.actions._shadow_get", return_value=True)
def test_appearance_shadow_off(mock_get, mock_set):
    from agent.tools.actions import appearance_control

    mock_set.return_value = None
    res = appearance_control("shadow", "off")
    assert res["ok"] is True
    assert res.get("target") == "shadow"
    mock_set.assert_called_once_with(False)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_explorer_row_on(mock_ps, mock_refresh):
    from agent.tools.actions import explorer_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"FullRowSelect": 0}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = explorer_control("row", "on")
    assert res["ok"] is True
    assert res.get("target") == "row"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("FullRowSelect" in c and "1" in c for c in cmds)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=0)
def test_explorer_confirm_on(mock_dw, mock_set, mock_refresh):
    from agent.tools.actions import explorer_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = explorer_control("confirm", "on")
    assert res["ok"] is True
    assert res.get("target") == "confirm"
    assert mock_set.call_args[0][1] == "ConfirmFileDelete"
    assert mock_set.call_args[0][2] == 1


@patch("agent.tools.actions._numlock_set")
@patch("agent.tools.actions._numlock_get", return_value=False)
def test_accessibility_numlock_on(mock_get, mock_set):
    from agent.tools.actions import accessibility_control

    mock_set.return_value = None
    res = accessibility_control("numlock", "on")
    assert res["ok"] is True
    assert res.get("target") == "numlock"
    mock_set.assert_called_once_with(True)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_explorer_tips_off(mock_ps, mock_refresh):
    from agent.tools.actions import explorer_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"ShowInfoTip": 1}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = explorer_control("tips", "off")
    assert res["ok"] is True
    assert res.get("target") == "tips"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("ShowInfoTip" in c and "0" in c for c in cmds)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_explorer_separate_on(mock_ps, mock_refresh):
    from agent.tools.actions import explorer_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"SeparateProcess": 0}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = explorer_control("separate", "on")
    assert res["ok"] is True
    assert res.get("target") == "separate"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("SeparateProcess" in c and "1" in c for c in cmds)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_explorer_compcolor_off(mock_ps, mock_refresh):
    from agent.tools.actions import explorer_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"ShowCompColor": 1}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = explorer_control("compcolor", "off")
    assert res["ok"] is True
    assert res.get("target") == "compcolor"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("ShowCompColor" in c and "0" in c for c in cmds)


@patch("agent.tools.actions._hottrack_set")
@patch("agent.tools.actions._hottrack_get", return_value=False)
def test_appearance_hottrack_on(mock_get, mock_set):
    from agent.tools.actions import appearance_control

    mock_set.return_value = None
    res = appearance_control("hottrack", "on")
    assert res["ok"] is True
    assert res.get("target") == "hottrack"
    mock_set.assert_called_once_with(True)


@patch("agent.tools.actions._cursorshadow_set")
@patch("agent.tools.actions._cursorshadow_get", return_value=True)
def test_pointerfx_cursorshadow_off(mock_get, mock_set):
    from agent.tools.actions import pointerfx_control

    mock_set.return_value = None
    res = pointerfx_control("cursorshadow", "off")
    assert res["ok"] is True
    assert res.get("target") == "cursorshadow"
    mock_set.assert_called_once_with(False)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=0)
def test_explorer_recent_on(mock_dw, mock_set, mock_refresh):
    from agent.tools.actions import explorer_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = explorer_control("recent", "on")
    assert res["ok"] is True
    assert res.get("target") == "recent"
    assert mock_set.call_args[0][1] == "ShowRecent"
    assert mock_set.call_args[0][2] == 1


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions._reg_set_dword")
@patch("agent.tools.actions._reg_dword", return_value=0)
def test_explorer_frequent_on(mock_dw, mock_set, mock_refresh):
    from agent.tools.actions import explorer_control

    mock_set.return_value = {"ok": True, "stdout": ""}
    res = explorer_control("frequent", "on")
    assert res["ok"] is True
    assert res.get("target") == "frequent"
    assert mock_set.call_args[0][1] == "ShowFrequent"
    assert mock_set.call_args[0][2] == 1


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_explorer_navexpand_on(mock_ps, mock_refresh):
    from agent.tools.actions import explorer_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"NavPaneExpandToCurrentFolder": 0}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = explorer_control("navexpand", "on")
    assert res["ok"] is True
    assert res.get("target") == "navexpand"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("NavPaneExpandToCurrentFolder" in c and "1" in c for c in cmds)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_explorer_allfolders_off(mock_ps, mock_refresh):
    from agent.tools.actions import explorer_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"NavPaneShowAllFolders": 1}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = explorer_control("allfolders", "off")
    assert res["ok"] is True
    assert res.get("target") == "allfolders"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("NavPaneShowAllFolders" in c and "0" in c for c in cmds)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_explorer_emptydrives_hide(mock_ps, mock_refresh):
    from agent.tools.actions import explorer_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"HideDrivesWithNoMedia": 0}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = explorer_control("emptydrives", "off")
    assert res["ok"] is True
    assert res.get("target") == "emptydrives"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("HideDrivesWithNoMedia" in c and "1" in c for c in cmds)


@patch("agent.tools.actions._menuanim_set")
@patch("agent.tools.actions._menuanim_get", return_value=True)
def test_appearance_menuanim_off(mock_get, mock_set):
    from agent.tools.actions import appearance_control

    mock_set.return_value = None
    res = appearance_control("menuanim", "off")
    assert res["ok"] is True
    assert res.get("target") == "menuanim"
    mock_set.assert_called_once_with(False)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_explorer_iconshadow_on(mock_ps, mock_refresh):
    from agent.tools.actions import explorer_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"ListviewShadow": 0}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = explorer_control("iconshadow", "on")
    assert res["ok"] is True
    assert res.get("target") == "iconshadow"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("ListviewShadow" in c and "1" in c for c in cmds)


@patch("agent.tools.actions._comboanim_set")
@patch("agent.tools.actions._comboanim_get", return_value=True)
def test_appearance_comboanim_off(mock_get, mock_set):
    from agent.tools.actions import appearance_control

    mock_set.return_value = None
    res = appearance_control("comboanim", "off")
    assert res["ok"] is True
    assert res.get("target") == "comboanim"
    mock_set.assert_called_once_with(False)


@patch("agent.tools.actions._tooltipanim_set")
@patch("agent.tools.actions._tooltipanim_get", return_value=True)
def test_appearance_tooltipanim_off(mock_get, mock_set):
    from agent.tools.actions import appearance_control

    mock_set.return_value = None
    res = appearance_control("tooltipanim", "off")
    assert res["ok"] is True
    assert res.get("target") == "tooltipanim"
    mock_set.assert_called_once_with(False)


@patch("agent.tools.actions._selfade_set")
@patch("agent.tools.actions._selfade_get", return_value=True)
def test_appearance_selfade_off(mock_get, mock_set):
    from agent.tools.actions import appearance_control

    mock_set.return_value = None
    res = appearance_control("selfade", "off")
    assert res["ok"] is True
    assert res.get("target") == "selfade"
    mock_set.assert_called_once_with(False)


@patch("agent.tools.actions._smoothscroll_set")
@patch("agent.tools.actions._smoothscroll_get", return_value=True)
def test_appearance_smoothscroll_off(mock_get, mock_set):
    from agent.tools.actions import appearance_control

    mock_set.return_value = None
    res = appearance_control("smoothscroll", "off")
    assert res["ok"] is True
    assert res.get("target") == "smoothscroll"
    mock_set.assert_called_once_with(False)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_explorer_sharewizard_on(mock_ps, mock_refresh):
    from agent.tools.actions import explorer_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"SharingWizardOn": 0}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = explorer_control("sharewizard", "on")
    assert res["ok"] is True
    assert res.get("target") == "sharewizard"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("SharingWizardOn" in c and "1" in c for c in cmds)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_taskbar_tbanim_off(mock_ps, mock_refresh):
    from agent.tools.actions import taskbar_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"TaskbarAnimations": 1}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = taskbar_control("tbanim", "off")
    assert res["ok"] is True
    assert res.get("target") == "tbanim"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("TaskbarAnimations" in c and "0" in c for c in cmds)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_explorer_alphasel_off(mock_ps, mock_refresh):
    from agent.tools.actions import explorer_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"ListviewAlphaSelect": 1}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = explorer_control("alphasel", "off")
    assert res["ok"] is True
    assert res.get("target") == "alphasel"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("ListviewAlphaSelect" in c and "0" in c for c in cmds)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_explorer_thumbs_on(mock_ps, mock_refresh):
    from agent.tools.actions import explorer_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"IconsOnly": 1}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = explorer_control("thumbs", "on")
    assert res["ok"] is True
    assert res.get("target") == "thumbs"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("IconsOnly" in c and "0" in c for c in cmds)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_explorer_overlay_off(mock_ps, mock_refresh):
    from agent.tools.actions import explorer_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"ShowTypeOverlay": 1}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = explorer_control("overlay", "off")
    assert res["ok"] is True
    assert res.get("target") == "overlay"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("ShowTypeOverlay" in c and "0" in c for c in cmds)


@patch("agent.tools.actions._tooltipfade_set")
@patch("agent.tools.actions._tooltipfade_get", return_value=True)
def test_appearance_tooltipfade_off(mock_get, mock_set):
    from agent.tools.actions import appearance_control

    mock_set.return_value = None
    res = appearance_control("tooltipfade", "off")
    assert res["ok"] is True
    assert res.get("target") == "tooltipfade"
    mock_set.assert_called_once_with(False)


@patch("agent.tools.actions._menufade_set")
@patch("agent.tools.actions._menufade_get", return_value=True)
def test_appearance_menufade_off(mock_get, mock_set):
    from agent.tools.actions import appearance_control

    mock_set.return_value = None
    res = appearance_control("menufade", "off")
    assert res["ok"] is True
    assert res.get("target") == "menufade"
    mock_set.assert_called_once_with(False)


@patch("agent.tools.actions._flatmenu_set")
@patch("agent.tools.actions._flatmenu_get", return_value=False)
def test_appearance_flatmenu_on(mock_get, mock_set):
    from agent.tools.actions import appearance_control

    mock_set.return_value = None
    res = appearance_control("flatmenu", "on")
    assert res["ok"] is True
    assert res.get("target") == "flatmenu"
    mock_set.assert_called_once_with(True)


@patch("agent.tools.actions._sssecure_set")
@patch("agent.tools.actions._sssecure_get", return_value=False)
def test_appearance_sssecure_on(mock_get, mock_set):
    from agent.tools.actions import appearance_control

    mock_set.return_value = None
    res = appearance_control("sssecure", "on")
    assert res["ok"] is True
    assert res.get("target") == "sssecure"
    mock_set.assert_called_once_with(True)


@patch("agent.tools.actions._explorer_refresh")
@patch("agent.tools.actions.run_powershell")
def test_explorer_persist_on(mock_ps, mock_refresh):
    from agent.tools.actions import explorer_control

    mock_ps.side_effect = [
        {"ok": True, "stdout": '{"PersistBrowsers": 0}'},
        {"ok": True, "stdout": ""},
        {"ok": True, "stdout": ""},
    ]
    res = explorer_control("persist", "on")
    assert res["ok"] is True
    assert res.get("target") == "persist"
    cmds = [c[0][0] for c in mock_ps.call_args_list]
    assert any("PersistBrowsers" in c and "1" in c for c in cmds)


@patch("agent.tools.actions._showsounds_set")
@patch("agent.tools.actions._showsounds_get", return_value=False)
def test_accessibility_showsounds_on(mock_get, mock_set):
    from agent.tools.actions import accessibility_control

    mock_set.return_value = None
    res = accessibility_control("showsounds", "on")
    assert res["ok"] is True
    assert res.get("target") == "showsounds"
    mock_set.assert_called_once_with(True)


@patch("agent.tools.actions._autocorrect_set")
@patch("agent.tools.actions._autocorrect_get", return_value=False)
def test_accessibility_autocorrect_on(mock_get, mock_set):
    from agent.tools.actions import accessibility_control

    mock_set.return_value = None
    res = accessibility_control("autocorrect", "on")
    assert res["ok"] is True
    assert res.get("target") == "autocorrect"
    mock_set.assert_called_once_with(True)


@patch("agent.tools.actions._predict_set")
@patch("agent.tools.actions._predict_get", return_value=True)
def test_accessibility_predict_off(mock_get, mock_set):
    from agent.tools.actions import accessibility_control

    mock_set.return_value = None
    res = accessibility_control("predict", "off")
    assert res["ok"] is True
    assert res.get("target") == "predict"
    mock_set.assert_called_once_with(False)


@patch("agent.tools.actions._dblspace_set")
@patch("agent.tools.actions._dblspace_get", return_value=False)
def test_accessibility_dblspace_on(mock_get, mock_set):
    from agent.tools.actions import accessibility_control

    mock_set.return_value = None
    res = accessibility_control("dblspace", "on")
    assert res["ok"] is True
    assert res.get("target") == "dblspace"
    mock_set.assert_called_once_with(True)


@patch("agent.tools.actions._clientanim_set")
@patch("agent.tools.actions._clientanim_get", return_value=True)
def test_appearance_clientanim_off(mock_get, mock_set):
    from agent.tools.actions import appearance_control

    mock_set.return_value = None
    res = appearance_control("clientanim", "off")
    assert res["ok"] is True
    assert res.get("target") == "clientanim"
    mock_set.assert_called_once_with(False)


def test_duplicate_path(tmp_path):
    from pathlib import Path

    from agent.tools.actions import duplicate_path

    src = tmp_path / "not.txt"
    src.write_text("x", encoding="utf-8")
    res = duplicate_path(str(src))
    assert res["ok"] is True
    assert res.get("duplicated") is True
    dest = Path(res["destination"])
    assert dest.exists()
    assert "kopya" in dest.name
    res2 = duplicate_path(str(src))
    dest2 = Path(res2["destination"])
    assert dest2.exists()
    assert dest2 != dest


def test_reveal_in_explorer(monkeypatch, tmp_path):
    from agent.tools import actions

    f = tmp_path / "a.txt"
    f.write_text("x", encoding="utf-8")
    calls: list[list[str]] = []

    def _popen(cmd):
        calls.append(list(cmd))
        return None

    monkeypatch.setattr(actions, "popen_hidden", _popen)
    res = actions.reveal_in_explorer(str(f))
    assert res["ok"] is True
    assert calls and calls[0][0] == "explorer"
    assert "/select," in calls[0][1]


def test_sleep_workstation_ok(monkeypatch):
    import ctypes

    from agent.tools.actions import sleep_workstation

    class Powr:
        @staticmethod
        def SetSuspendState(hibernate, force, disable):
            return 1

    class Windll:
        powrprof = Powr()

    monkeypatch.setattr(ctypes, "windll", Windll, raising=False)
    res = sleep_workstation()
    assert res["ok"] is True
    assert res.get("sleeping") is True


def test_hibernate_workstation_ok(monkeypatch):
    import ctypes

    from agent.tools.actions import hibernate_workstation

    seen: list[bool] = []

    class Powr:
        @staticmethod
        def SetSuspendState(hibernate, force, disable):
            seen.append(bool(hibernate))
            return 1

    class Windll:
        powrprof = Powr()

    monkeypatch.setattr(ctypes, "windll", Windll, raising=False)
    res = hibernate_workstation()
    assert res["ok"] is True
    assert res.get("hibernating") is True
    assert seen == [True]


def test_monitor_off_ok(monkeypatch):
    import ctypes

    from agent.tools.actions import monitor_off

    calls: list[tuple] = []

    class User32:
        @staticmethod
        def SendMessageW(hwnd, msg, wparam, lparam):
            calls.append((hwnd, msg, wparam, lparam))
            return 1

    class Windll:
        user32 = User32()

    monkeypatch.setattr(ctypes, "windll", Windll, raising=False)
    res = monitor_off()
    assert res["ok"] is True
    assert res.get("monitor_off") is True
    assert calls


@patch("agent.tools.actions.clipboard_write")
def test_copy_path_clipboard(mock_clip, tmp_path):
    from agent.tools.actions import copy_path_clipboard

    mock_clip.return_value = {"ok": True, "stdout": ""}
    f = tmp_path / "a.txt"
    f.write_text("x", encoding="utf-8")
    res = copy_path_clipboard(str(f))
    assert res["ok"] is True
    assert str(f) in res.get("copied_path", "")


def test_file_info(tmp_path):
    from agent.tools.actions import file_info

    f = tmp_path / "a.txt"
    f.write_text("hello", encoding="utf-8")
    res = file_info(str(f))
    assert res["ok"] is True
    assert res.get("info") is True
    assert res.get("size") == 5
    assert res.get("is_dir") is False


def test_open_with(monkeypatch, tmp_path):
    from agent.tools import actions

    f = tmp_path / "a.txt"
    f.write_text("x", encoding="utf-8")
    calls: list[list[str]] = []

    def _popen(cmd):
        calls.append(list(cmd))
        return None

    monkeypatch.setattr(actions, "popen_hidden", _popen)
    res = actions.open_with(str(f), "notepad")
    assert res["ok"] is True
    assert res.get("app") == "notepad.exe"
    assert calls and "notepad.exe" in calls[0]


def test_print_path(monkeypatch, tmp_path):
    import os

    from agent.tools.actions import print_path

    f = tmp_path / "a.txt"
    f.write_text("x", encoding="utf-8")
    seen: list[tuple] = []

    def _start(path, operation="open"):
        seen.append((path, operation))

    monkeypatch.setattr(os, "startfile", _start, raising=False)
    res = print_path(str(f))
    assert res["ok"] is True
    assert res.get("printed")
    assert seen and seen[0][1] == "print"


def test_save_clipboard_image(monkeypatch, tmp_path):
    from pathlib import Path

    pytest.importorskip("PIL")
    from agent.tools.actions import save_clipboard_image
    from PIL import ImageGrab

    class Im:
        def save(self, p):
            Path(p).write_bytes(b"png")

    monkeypatch.setattr(ImageGrab, "grabclipboard", lambda: Im())
    res = save_clipboard_image(str(tmp_path))
    assert res["ok"] is True
    assert res.get("saved_image") is True
    assert Path(res["path"]).exists()


def test_save_clipboard_image_empty(monkeypatch):
    pytest.importorskip("PIL")
    from agent.tools.actions import save_clipboard_image
    from PIL import ImageGrab

    monkeypatch.setattr(ImageGrab, "grabclipboard", lambda: None)
    res = save_clipboard_image()
    assert res["ok"] is False
    assert res.get("error_code") == "empty_clipboard"


def test_create_shortcut(tmp_path):
    from agent.tools.actions import create_shortcut

    src = tmp_path / "a.txt"
    src.write_text("x", encoding="utf-8")
    dest_dir = tmp_path / "desk"
    dest_dir.mkdir()
    res = create_shortcut(str(src), str(dest_dir))
    assert res["ok"] is True
    shortcut = tmp_path / "desk" / "a.txt.url"
    assert shortcut.exists()
    assert "InternetShortcut" in shortcut.read_text(encoding="utf-8")
    assert "file:" in shortcut.read_text(encoding="utf-8")


def test_empty_temp(monkeypatch, tmp_path):
    from agent.tools.actions import empty_temp

    junk = tmp_path / "junk.txt"
    junk.write_text("x", encoding="utf-8")
    monkeypatch.setenv("TEMP", str(tmp_path))
    monkeypatch.setenv("TMP", str(tmp_path))
    res = empty_temp()
    assert res["ok"] is True
    assert res.get("emptied_temp") is True
    assert res.get("count", 0) >= 1
    assert not junk.exists()


def test_disk_usage(tmp_path):
    from agent.tools.actions import disk_usage

    res = disk_usage(str(tmp_path))
    assert res["ok"] is True
    assert res.get("disk") is True
    assert res["total"] >= res["free"] >= 0


def test_copy_text_clipboard(tmp_path, monkeypatch):
    from agent.tools.actions import copy_text_clipboard

    fp = tmp_path / "a.txt"
    fp.write_text("merhaba", encoding="utf-8")
    monkeypatch.setattr(
        "agent.tools.actions.clipboard_write",
        lambda text: {"ok": True, "stdout": text},
    )
    res = copy_text_clipboard(str(fp))
    assert res["ok"] is True
    assert res.get("copied_text") is True
    assert res["chars"] == 7


def test_copy_text_clipboard_binary(tmp_path):
    from agent.tools.actions import copy_text_clipboard

    fp = tmp_path / "a.bin"
    fp.write_bytes(b"\x00\x01\x02\xff")
    res = copy_text_clipboard(str(fp))
    assert res["ok"] is False
    assert res.get("error_code") == "not_text"


@pytest.mark.parametrize(
    ("word", "result"),
    [
        ("", "mute"),
        ("sessiz", "mute"),
        ("ac", "unmute"),
        ("aç", "unmute"),
        ("enable", "enable"),
        ("durum", "get"),
    ],
)
def test_volume_words(word, result):
    from agent.tools.actions import _VOLUME_ACT, _act

    assert _act(word, _VOLUME_ACT, default="mute") == result


@pytest.mark.parametrize(
    ("word", "bright", "theme"),
    [
        ("status", "get", "get"),
        ("read", "get", "get"),
        ("durum", "durum", None),
        ("dark", "dark", "off"),
        ("on", "on", None),
        ("", "get", "get"),
    ],
)
def test_theme_and_brightness_words(word, bright, theme):
    from agent.tools.actions import _BRIGHT_ACT, _THEME_ACT, _THEME_ALLOW, _act

    assert _act(word, _BRIGHT_ACT, default="get") == bright
    assert _act(word, _THEME_ACT, default="get", allow=_THEME_ALLOW) == theme


def test_radio_caret_is_optional():
    from agent.tools.actions import _radio_act

    assert _radio_act("aç") == "on"
    assert _radio_act("aç", on={"ac", "enable"}) == "aç"
    assert _radio_act("ac", on={"ac", "enable"}) == "on"
    assert _radio_act("durum", on={"ac"}) == "get"


def test_schema_uses_shared_words():
    from agent.tool_schemas import RadioToggleArgs, VolumeArgs, WifiControlArgs

    assert WifiControlArgs(action="baglan").action == "connect"
    assert RadioToggleArgs(action="baglan").action == "on"
    assert VolumeArgs(action="sessiz").action == "mute"
    assert VolumeArgs(action="aç").action == "unmute"


def test_theme_rejects_bare_on():
    from agent.tools.actions import theme_control

    res = theme_control("on")
    assert res["ok"] is False
    assert res.get("error_code") == "invalid_action"


def test_brightness_durum_rejected():
    from agent.tools.actions import brightness_control

    res = brightness_control("durum")
    assert res["ok"] is False
    assert res.get("error_code") == "invalid_action"


def test_shutdown_workstation_mocked(monkeypatch):
    from agent.tools import actions as act

    class P:
        returncode = 0
        stdout = b""
        stderr = b""

    monkeypatch.setattr(act, "run_hidden", lambda *a, **k: P())
    off = act.shutdown_workstation()
    assert off["ok"] is True and off.get("shutting_down")
    rst = act.restart_workstation()
    assert rst["ok"] is True and rst.get("restarting")
    ab = act.abort_shutdown()
    assert ab["ok"] is True and ab.get("shutdown_aborted")
