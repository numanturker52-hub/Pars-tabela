from unittest.mock import patch

from agent.safety import (
    RiskLevel,
    check_python_run,
    check_tool,
    classify_shell,
    is_readonly_shell,
    scan_python_code,
    validate_shell_target,
)


class TestNewCapabilityTools:
    def test_screen_read_tools_no_confirm(self):
        for name in (
            "screen_capture",
            "screen_read_text",
            "screen_describe",
            "find_on_screen",
            "get_screen_size",
            "get_mouse_position",
            "list_windows",
        ):
            d = check_tool(name, {}, {})
            assert d.allowed is True and d.needs_confirm is False

    def test_gui_actions_need_confirm(self):
        for name in (
            "mouse_move",
            "mouse_click",
            "type_text",
            "press_keys",
            "click_text",
            "activate_window",
            "window_action",
        ):
            d = check_tool(name, {}, {})
            assert d.allowed is True and d.needs_confirm is True

    def test_gui_auto_confirm(self):
        d = check_tool("type_text", {"text": "x"}, {"auto_confirm_gui": True})
        assert d.needs_confirm is False
        d2 = check_tool("mouse_click", {}, {"auto_confirm_exec": True})
        assert d2.needs_confirm is False
        d3 = check_tool("click_text", {"text": "x"}, {"hands_free": True})
        assert d3.needs_confirm is True
        d4 = check_tool("mouse_scroll", {"amount": -5}, {"hands_free": True})
        assert d4.needs_confirm is True
        d_hf_auto = check_tool(
            "click_text",
            {"text": "x"},
            {"hands_free": True, "auto_confirm_gui": True},
        )
        assert d_hf_auto.needs_confirm is False
        d_sms = check_tool("start_menu_search", {"query": "calc"}, {})
        assert d_sms.needs_confirm is True
        d_sms_hf = check_tool("start_menu_search", {"query": "calc"}, {"hands_free": True})
        assert d_sms_hf.needs_confirm is True

    def test_notify_no_confirm(self):
        d = check_tool("notify", {"message": "x"}, {})
        assert d.allowed is True and d.needs_confirm is False
        d2 = check_tool("startup_status", {}, {})
        assert d2.allowed is True and d2.needs_confirm is False
        d_lock = check_tool("lock_workstation", {}, {})
        assert d_lock.allowed is True and d_lock.needs_confirm is False
        d_bin = check_tool("empty_recycle_bin", {}, {})
        assert d_bin.allowed is True and d_bin.needs_confirm is True
        d_bin2 = check_tool("empty_recycle_bin", {}, {"auto_confirm_delete": True})
        assert d_bin2.needs_confirm is False
        d_zip = check_tool("zip_path", {"path": r"C:\t\a.txt"}, {})
        assert d_zip.allowed is True and d_zip.needs_confirm is True
        d_unzip = check_tool(
            "unzip_path",
            {"path": r"C:\t\a.zip"},
            {"auto_confirm_write": True},
        )
        assert d_unzip.needs_confirm is False
        d_min = check_tool("minimize_all_windows", {}, {})
        assert d_min.allowed is True and d_min.needs_confirm is True
        d_bat = check_tool("battery_status", {}, {})
        assert d_bat.allowed is True and d_bat.needs_confirm is False
        d_vol = check_tool("volume_control", {"action": "mute"}, {})
        assert d_vol.allowed is True and d_vol.needs_confirm is True
        d_media = check_tool("media_control", {"action": "next"}, {})
        assert d_media.allowed is True and d_media.needs_confirm is True
        d_br = check_tool("brightness_control", {"action": "up"}, {})
        assert d_br.allowed is True and d_br.needs_confirm is True
        d_wifi = check_tool("wifi_status", {}, {})
        assert d_wifi.allowed is True and d_wifi.needs_confirm is False
        d_wific = check_tool("wifi_control", {"action": "disconnect"}, {})
        assert d_wific.allowed is True and d_wific.needs_confirm is True
        d_wific_hf = check_tool(
            "wifi_control",
            {"action": "disconnect"},
            {"hands_free": True},
        )
        assert d_wific_hf.needs_confirm is True
        d_wific_read = check_tool(
            "wifi_control",
            {"action": "get"},
            {"hands_free": True},
        )
        assert d_wific_read.needs_confirm is False
        d_theme = check_tool("theme_control", {"action": "dark"}, {})
        assert d_theme.allowed is True and d_theme.needs_confirm is True
        d_bt = check_tool("bluetooth_control", {"action": "off"}, {})
        assert d_bt.allowed is True and d_bt.needs_confirm is True
        d_nl = check_tool("nightlight_control", {"action": "on"}, {})
        assert d_nl.allowed is True and d_nl.needs_confirm is True
        d_fo = check_tool("focus_control", {"action": "on"}, {})
        assert d_fo.allowed is True and d_fo.needs_confirm is True
        d_priv = check_tool("privacy_control", {"target": "camera", "action": "off"}, {})
        assert d_priv.allowed is True and d_priv.needs_confirm is True
        d_bs = check_tool("battery_saver_control", {"action": "on"}, {})
        assert d_bs.allowed is True and d_bs.needs_confirm is True
        d_ns = check_tool("nearby_share_control", {"action": "off"}, {})
        assert d_ns.allowed is True and d_ns.needs_confirm is True
        d_air = check_tool("airplane_control", {"action": "on"}, {})
        assert d_air.allowed is True and d_air.needs_confirm is True
        d_ex = check_tool("explorer_control", {"target": "hidden", "action": "on"}, {})
        assert d_ex.allowed is True and d_ex.needs_confirm is True
        d_a11y = check_tool("accessibility_control", {"target": "narrator", "action": "on"}, {})
        assert d_a11y.allowed is True and d_a11y.needs_confirm is True
        d_cf = check_tool("accessibility_control", {"target": "colorfilter", "action": "on"}, {})
        assert d_cf.allowed is True and d_cf.needs_confirm is True
        d_tb = check_tool("taskbar_control", {"target": "autohide", "action": "on"}, {})
        assert d_tb.allowed is True and d_tb.needs_confirm is True
        d_disp = check_tool("display_control", {"mode": "extend"}, {})
        assert d_disp.allowed is True and d_disp.needs_confirm is True
        d_pb = check_tool("playback_control", {"target": "speaker"}, {})
        assert d_pb.allowed is True and d_pb.needs_confirm is True
        d_tp = check_tool("touchpad_control", {"action": "off"}, {})
        assert d_tp.allowed is True and d_tp.needs_confirm is True
        d_hs = check_tool("hotspot_control", {"action": "on"}, {})
        assert d_hs.allowed is True and d_hs.needs_confirm is True
        d_pp = check_tool("powerplan_control", {"plan": "balanced"}, {})
        assert d_pp.allowed is True and d_pp.needs_confirm is True
        d_ap = check_tool("appearance_control", {"target": "transparency", "action": "off"}, {})
        assert d_ap.allowed is True and d_ap.needs_confirm is True
        d_nt = check_tool("notification_control", {"action": "off"}, {})
        assert d_nt.allowed is True and d_nt.needs_confirm is True
        d_id = check_tool("idle_control", {"target": "display", "action": "never"}, {})
        assert d_id.allowed is True and d_id.needs_confirm is True
        d_gm = check_tool("gamemode_control", {"action": "on"}, {})
        assert d_gm.allowed is True and d_gm.needs_confirm is True
        d_sk = check_tool("snippingkey_control", {"action": "on"}, {})
        assert d_sk.allowed is True and d_sk.needs_confirm is True
        d_ss = check_tool("storage_sense_control", {"action": "on"}, {})
        assert d_ss.allowed is True and d_ss.needs_confirm is True
        d_rot = check_tool("rotation_control", {"action": "on"}, {})
        assert d_rot.allowed is True and d_rot.needs_confirm is True
        d_tv = check_tool("taskbar_control", {"target": "taskview", "action": "off"}, {})
        assert d_tv.allowed is True and d_tv.needs_confirm is True
        d_cp = check_tool("explorer_control", {"target": "compact", "action": "on"}, {})
        assert d_cp.allowed is True and d_cp.needs_confirm is True
        d_mt = check_tool("metered_control", {"action": "on"}, {})
        assert d_mt.allowed is True and d_mt.needs_confirm is True
        d_sn = check_tool("snap_control", {"action": "off"}, {})
        assert d_sn.allowed is True and d_sn.needs_confirm is True
        d_cs = check_tool("clockseconds_control", {"action": "on"}, {})
        assert d_cs.allowed is True and d_cs.needs_confirm is True
        d_ts = check_tool("touchscreen_control", {"action": "off"}, {})
        assert d_ts.allowed is True and d_ts.needs_confirm is True
        d_cap = check_tool("capture_control", {"action": "off"}, {})
        assert d_cap.allowed is True and d_cap.needs_confirm is True
        d_ma = check_tool("mouseacc_control", {"action": "off"}, {})
        assert d_ma.allowed is True and d_ma.needs_confirm is True
        d_fl = check_tool("accessibility_control", {"target": "filter", "action": "on"}, {})
        assert d_fl.allowed is True and d_fl.needs_confirm is True
        d_cm = check_tool("taskbar_control", {"target": "combine", "action": "off"}, {})
        assert d_cm.allowed is True and d_cm.needs_confirm is True
        d_cb = check_tool("explorer_control", {"target": "checkbox", "action": "on"}, {})
        assert d_cb.allowed is True and d_cb.needs_confirm is True
        d_tk = check_tool("accessibility_control", {"target": "togglekeys", "action": "on"}, {})
        assert d_tk.allowed is True and d_tk.needs_confirm is True
        d_mk = check_tool("accessibility_control", {"target": "mousekeys", "action": "off"}, {})
        assert d_mk.allowed is True and d_mk.needs_confirm is True
        d_al = check_tool("taskbar_control", {"target": "align", "action": "left"}, {})
        assert d_al.allowed is True and d_al.needs_confirm is True
        d_sb = check_tool("appearance_control", {"target": "scrollbar", "action": "on"}, {})
        assert d_sb.allowed is True and d_sb.needs_confirm is True
        d_sk2 = check_tool("appearance_control", {"target": "shake", "action": "off"}, {})
        assert d_sk2.allowed is True and d_sk2.needs_confirm is True
        d_vn = check_tool("pointerfx_control", {"target": "vanish", "action": "on"}, {})
        assert d_vn.allowed is True and d_vn.needs_confirm is True
        d_tr = check_tool("pointerfx_control", {"target": "trails", "action": "off"}, {})
        assert d_tr.allowed is True and d_tr.needs_confirm is True
        d_ac = check_tool("appearance_control", {"target": "accent", "action": "on"}, {})
        assert d_ac.allowed is True and d_ac.needs_confirm is True
        d_pk = check_tool("appearance_control", {"target": "peek", "action": "off"}, {})
        assert d_pk.allowed is True and d_pk.needs_confirm is True
        d_aply = check_tool("autoplay_control", {"action": "off"}, {})
        assert d_aply.allowed is True and d_aply.needs_confirm is True
        d_mo = check_tool("mono_control", {"action": "on"}, {})
        assert d_mo.allowed is True and d_mo.needs_confirm is True
        d_in = check_tool("pointerfx_control", {"target": "inactive", "action": "off"}, {})
        assert d_in.allowed is True and d_in.needs_confirm is True
        d_dg = check_tool("appearance_control", {"target": "drag", "action": "on"}, {})
        assert d_dg.allowed is True and d_dg.needs_confirm is True
        d_ln = check_tool("explorer_control", {"target": "launch", "action": "on"}, {})
        assert d_ln.allowed is True and d_ln.needs_confirm is True
        d_et = check_tool("taskbar_control", {"target": "endtask", "action": "on"}, {})
        assert d_et.allowed is True and d_et.needs_confirm is True
        d_cl = check_tool("pointerfx_control", {"target": "clicklock", "action": "on"}, {})
        assert d_cl.allowed is True and d_cl.needs_confirm is True
        d_sw = check_tool("pointerfx_control", {"target": "swap", "action": "off"}, {})
        assert d_sw.allowed is True and d_sw.needs_confirm is True
        d_rv = check_tool("pointerfx_control", {"target": "reverse", "action": "on"}, {})
        assert d_rv.allowed is True and d_rv.needs_confirm is True
        d_sh = check_tool("explorer_control", {"target": "superhidden", "action": "on"}, {})
        assert d_sh.allowed is True and d_sh.needs_confirm is True
        d_cp = check_tool("taskbar_control", {"target": "copilot", "action": "off"}, {})
        assert d_cp.allowed is True and d_cp.needs_confirm is True
        d_tkb = check_tool("taskbar_control", {"target": "touchkb", "action": "on"}, {})
        assert d_tkb.allowed is True and d_tkb.needs_confirm is True
        d_ss = check_tool("appearance_control", {"target": "screensaver", "action": "off"}, {})
        assert d_ss.allowed is True and d_ss.needs_confirm is True
        d_sn = check_tool("pointerfx_control", {"target": "sonar", "action": "on"}, {})
        assert d_sn.allowed is True and d_sn.needs_confirm is True
        d_cu = check_tool("appearance_control", {"target": "cues", "action": "on"}, {})
        assert d_cu.allowed is True and d_cu.needs_confirm is True
        d_mn = check_tool("explorer_control", {"target": "menus", "action": "on"}, {})
        assert d_mn.allowed is True and d_mn.needs_confirm is True
        d_pen = check_tool("taskbar_control", {"target": "pen", "action": "on"}, {})
        assert d_pen.allowed is True and d_pen.needs_confirm is True
        d_ch = check_tool("taskbar_control", {"target": "chat", "action": "off"}, {})
        assert d_ch.allowed is True and d_ch.needs_confirm is True
        d_bp = check_tool("appearance_control", {"target": "beep", "action": "on"}, {})
        assert d_bp.allowed is True and d_bp.needs_confirm is True
        d_ct = check_tool("appearance_control", {"target": "cleartype", "action": "off"}, {})
        assert d_ct.allowed is True and d_ct.needs_confirm is True
        d_hv = check_tool("pointerfx_control", {"target": "hover", "action": "on"}, {})
        assert d_hv.allowed is True and d_hv.needs_confirm is True
        d_sd = check_tool("appearance_control", {"target": "shadow", "action": "off"}, {})
        assert d_sd.allowed is True and d_sd.needs_confirm is True
        d_rw = check_tool("explorer_control", {"target": "row", "action": "on"}, {})
        assert d_rw.allowed is True and d_rw.needs_confirm is True
        d_cf = check_tool("explorer_control", {"target": "confirm", "action": "on"}, {})
        assert d_cf.allowed is True and d_cf.needs_confirm is True
        d_nl = check_tool("accessibility_control", {"target": "numlock", "action": "on"}, {})
        assert d_nl.allowed is True and d_nl.needs_confirm is True
        d_tp = check_tool("explorer_control", {"target": "tips", "action": "off"}, {})
        assert d_tp.allowed is True and d_tp.needs_confirm is True
        d_sp = check_tool("explorer_control", {"target": "separate", "action": "on"}, {})
        assert d_sp.allowed is True and d_sp.needs_confirm is True
        d_cc = check_tool("explorer_control", {"target": "compcolor", "action": "off"}, {})
        assert d_cc.allowed is True and d_cc.needs_confirm is True
        d_ht = check_tool("appearance_control", {"target": "hottrack", "action": "on"}, {})
        assert d_ht.allowed is True and d_ht.needs_confirm is True
        d_cs = check_tool("pointerfx_control", {"target": "cursorshadow", "action": "off"}, {})
        assert d_cs.allowed is True and d_cs.needs_confirm is True
        d_rc = check_tool("explorer_control", {"target": "recent", "action": "on"}, {})
        assert d_rc.allowed is True and d_rc.needs_confirm is True
        d_fq = check_tool("explorer_control", {"target": "frequent", "action": "on"}, {})
        assert d_fq.allowed is True and d_fq.needs_confirm is True
        d_nx = check_tool("explorer_control", {"target": "navexpand", "action": "on"}, {})
        assert d_nx.allowed is True and d_nx.needs_confirm is True
        d_af = check_tool("explorer_control", {"target": "allfolders", "action": "off"}, {})
        assert d_af.allowed is True and d_af.needs_confirm is True
        d_ed = check_tool("explorer_control", {"target": "emptydrives", "action": "off"}, {})
        assert d_ed.allowed is True and d_ed.needs_confirm is True
        d_ma = check_tool("appearance_control", {"target": "menuanim", "action": "off"}, {})
        assert d_ma.allowed is True and d_ma.needs_confirm is True
        d_is = check_tool("explorer_control", {"target": "iconshadow", "action": "on"}, {})
        assert d_is.allowed is True and d_is.needs_confirm is True
        d_ca = check_tool("appearance_control", {"target": "comboanim", "action": "off"}, {})
        assert d_ca.allowed is True and d_ca.needs_confirm is True
        d_tt = check_tool("appearance_control", {"target": "tooltipanim", "action": "off"}, {})
        assert d_tt.allowed is True and d_tt.needs_confirm is True
        d_sf = check_tool("appearance_control", {"target": "selfade", "action": "off"}, {})
        assert d_sf.allowed is True and d_sf.needs_confirm is True
        d_ss = check_tool("appearance_control", {"target": "smoothscroll", "action": "off"}, {})
        assert d_ss.allowed is True and d_ss.needs_confirm is True
        d_sw = check_tool("explorer_control", {"target": "sharewizard", "action": "on"}, {})
        assert d_sw.allowed is True and d_sw.needs_confirm is True
        d_tb = check_tool("taskbar_control", {"target": "tbanim", "action": "off"}, {})
        assert d_tb.allowed is True and d_tb.needs_confirm is True
        d_as = check_tool("explorer_control", {"target": "alphasel", "action": "off"}, {})
        assert d_as.allowed is True and d_as.needs_confirm is True
        d_th = check_tool("explorer_control", {"target": "thumbs", "action": "on"}, {})
        assert d_th.allowed is True and d_th.needs_confirm is True
        d_ov = check_tool("explorer_control", {"target": "overlay", "action": "off"}, {})
        assert d_ov.allowed is True and d_ov.needs_confirm is True
        d_tf = check_tool("appearance_control", {"target": "tooltipfade", "action": "off"}, {})
        assert d_tf.allowed is True and d_tf.needs_confirm is True
        d_mf = check_tool("appearance_control", {"target": "menufade", "action": "off"}, {})
        assert d_mf.allowed is True and d_mf.needs_confirm is True
        d_fm = check_tool("appearance_control", {"target": "flatmenu", "action": "on"}, {})
        assert d_fm.allowed is True and d_fm.needs_confirm is True
        d_sc = check_tool("appearance_control", {"target": "sssecure", "action": "on"}, {})
        assert d_sc.allowed is True and d_sc.needs_confirm is True
        d_pe = check_tool("explorer_control", {"target": "persist", "action": "on"}, {})
        assert d_pe.allowed is True and d_pe.needs_confirm is True
        d_ss = check_tool("accessibility_control", {"target": "showsounds", "action": "on"}, {})
        assert d_ss.allowed is True and d_ss.needs_confirm is True
        d_ac = check_tool("accessibility_control", {"target": "autocorrect", "action": "on"}, {})
        assert d_ac.allowed is True and d_ac.needs_confirm is True
        d_pr = check_tool("accessibility_control", {"target": "predict", "action": "off"}, {})
        assert d_pr.allowed is True and d_pr.needs_confirm is True
        d_db = check_tool("accessibility_control", {"target": "dblspace", "action": "on"}, {})
        assert d_db.allowed is True and d_db.needs_confirm is True
        d_ci = check_tool("appearance_control", {"target": "clientanim", "action": "off"}, {})
        assert d_ci.allowed is True and d_ci.needs_confirm is True
        d_ren = check_tool("rename_path", {"path": r"C:\t\a.txt", "new_name": "b.txt"}, {})
        assert d_ren.allowed is True and d_ren.needs_confirm is True
        d_dup = check_tool("duplicate_path", {"path": r"C:\t\a.txt"}, {})
        assert d_dup.needs_confirm is True
        d_sleep = check_tool("sleep_workstation", {}, {})
        assert d_sleep.needs_confirm is True
        d_hib = check_tool("hibernate_workstation", {}, {})
        assert d_hib.needs_confirm is True
        d_off = check_tool("shutdown_workstation", {}, {})
        assert d_off.needs_confirm is True
        d_rst = check_tool("restart_workstation", {}, {})
        assert d_rst.needs_confirm is True
        d_ab = check_tool("abort_shutdown", {}, {})
        assert d_ab.needs_confirm is False
        d_mon = check_tool("monitor_off", {}, {})
        assert d_mon.allowed is True and d_mon.needs_confirm is False
        d_clip = check_tool("copy_path_clipboard", {"path": r"C:\t\a.txt"}, {})
        assert d_clip.needs_confirm is False
        d_info = check_tool("file_info", {"path": r"C:\t\a.txt"}, {})
        assert d_info.needs_confirm is False
        d_ow = check_tool("open_with", {"path": r"C:\t\a.txt", "app": "notepad"}, {})
        assert d_ow.needs_confirm is True
        d_pr = check_tool("print_path", {"path": r"C:\t\a.txt"}, {})
        assert d_pr.needs_confirm is True
        d_img = check_tool("save_clipboard_image", {}, {})
        assert d_img.needs_confirm is True
        d_sc = check_tool("create_shortcut", {"path": r"C:\t\a.txt"}, {})
        assert d_sc.needs_confirm is True
        d_tmp = check_tool("empty_temp", {}, {})
        assert d_tmp.needs_confirm is True
        d_disk = check_tool("disk_usage", {}, {})
        assert d_disk.allowed is True and d_disk.needs_confirm is False
        d_txt = check_tool("copy_text_clipboard", {"path": r"C:\t\a.txt"}, {})
        assert d_txt.needs_confirm is True
        d3 = check_tool("remind", {"message": "kahve", "minutes": 5}, {})
        assert d3.allowed is True and d3.needs_confirm is False
        d4 = check_tool("clipboard_history", {}, {})
        assert d4.allowed is True and d4.needs_confirm is False
        d_sel = check_tool("read_selection", {}, {})
        assert d_sel.allowed is True and d_sel.needs_confirm is False
        d5 = check_tool("clipboard_restore", {"index": 1}, {})
        assert d5.needs_confirm is False

    def test_setting_read_and_auto_exec_skip_confirm(self):
        read = check_tool("privacy_control", {"target": "camera", "action": "get"}, {})
        assert read.allowed is True and read.needs_confirm is False
        flagged = check_tool(
            "privacy_control",
            {"target": "camera", "action": "off"},
            {"auto_confirm_exec": True},
        )
        assert flagged.needs_confirm is False
        scheduled = check_tool(
            "airplane_control",
            {"action": "on"},
            {"_scheduled_auto_confirm": True},
        )
        assert scheduled.needs_confirm is False
        spoken = check_tool(
            "wifi_control",
            {"action": "off"},
            {"hands_free": True},
        )
        assert spoken.needs_confirm is True
        assert "eller serbest" in spoken.reason
        plain = check_tool("hotspot_control", {"action": "on"}, {})
        assert plain.needs_confirm is True
        assert plain.reason == "Sistem ayari"

    def test_startup_needs_confirm(self):
        d = check_tool("enable_startup", {"mode": "ui"}, {})
        assert d.allowed is True and d.needs_confirm is True
        d2 = check_tool("disable_startup", {}, {"auto_confirm_exec": True})
        assert d2.needs_confirm is False


class TestShellAllowlist:
    def test_get_date_readonly(self):
        assert is_readonly_shell("Get-Date", powershell=True) is True
        d = check_tool("run_powershell", {"command": "Get-Date"}, {})
        assert d.needs_confirm is False

    def test_get_processes_readonly(self):
        cmd = "Get-Process | Select-Object Name"
        assert is_readonly_shell(cmd, powershell=True) is True

    def test_piped_stop_process_not_readonly(self):
        cmd = "Get-Process | Stop-Process -Force"
        assert is_readonly_shell(cmd, powershell=True) is False
        d = check_tool("run_powershell", {"command": cmd}, {})
        assert d.needs_confirm is True

    def test_powershell_chain_rejected(self):
        d = check_tool("run_powershell", {"command": "Get-Date; notepad"}, {})
        assert d.allowed is False

    def test_iex_rejected(self):
        d = check_tool("run_powershell", {"command": "iex (Get-Content x.ps1)"}, {})
        assert d.allowed is False

    def test_encoded_command_rejected(self):
        d = check_tool("run_powershell", {"command": "powershell -encodedcommand QQ=="}, {})
        assert d.allowed is False

    def test_icm_rejected(self):
        d = check_tool("run_powershell", {"command": "icm { Get-Date }"}, {})
        assert d.allowed is False

    def test_write_command_needs_confirm(self):
        d = check_tool("run_powershell", {"command": "Set-Content x.txt hi"}, {})
        assert d.needs_confirm is True

    def test_cmd_dir_readonly(self):
        assert is_readonly_shell("dir C:\\", powershell=False) is True
        d = check_tool("run_cmd", {"command": "dir C:\\Users"}, {})
        assert d.needs_confirm is False

    def test_dangerous_still_blocked(self):
        assert classify_shell("format C:") == RiskLevel.DELETE


class TestShellTargetValidation:
    def test_open_app_rejects_injection(self):
        err = validate_shell_target('notepad" & calc.exe & "')
        assert err is not None
        d = check_tool("open_app", {"target": "x & y"}, {})
        assert d.allowed is False

    def test_open_app_clean_target(self):
        d = check_tool("open_app", {"target": "notepad.exe"}, {})
        assert d.allowed is True
        assert d.needs_confirm is True

    def test_kill_protected_pid_blocked(self):
        d = check_tool("kill_process", {"pid": 4}, {})
        assert d.allowed is False

    def test_run_cmd_rejects_pipe(self):
        from agent.tools.actions import run_cmd

        result = run_cmd("echo hi | calc")
        assert result["ok"] is False

    @patch("agent.tools.actions.run_hidden")
    def test_run_cmd_uses_shell_false(self, mock_run):
        from agent.tools.actions import run_cmd

        mock_run.return_value = type(
            "P",
            (),
            {"returncode": 0, "stdout": b"ok", "stderr": b""},
        )()
        result = run_cmd("echo hi")
        assert result["ok"] is True
        args, kwargs = mock_run.call_args
        assert args[0][:3] == ["cmd", "/d", "/s"]
        assert kwargs.get("shell") is False


class TestPythonScan:
    def test_subprocess_detected(self):
        assert "subprocess" in scan_python_code("import subprocess")

    def test_clean_code(self):
        assert scan_python_code("print('hello')") == []


class TestCheckPythonRun:
    def test_needs_confirm_default(self):
        d = check_python_run("print(1)", {})
        assert d.needs_confirm is True

    def test_auto_confirm(self):
        d = check_python_run("print(1)", {"auto_confirm_exec": True})
        assert d.needs_confirm is False


class TestClassifyShell:
    def test_delete_level(self):
        assert classify_shell("Remove-Item x -Recurse -Force") == RiskLevel.DELETE

    def test_write_level(self):
        assert classify_shell("Set-Content f.txt x") == RiskLevel.WRITE

    def test_read_exec_level(self):
        assert classify_shell("hostname") == RiskLevel.EXEC
