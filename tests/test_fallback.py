from pathlib import Path

from agent.fallback import instant_reply, parse_direct, parse_followup
from agent.paths import project_root


class TestParseDirect:
    def test_powershell_prefix(self):
        r = parse_direct("ps: Get-Date")
        assert r == [("run_powershell", {"command": "Get-Date"})]

    def test_cmd_prefix(self):
        r = parse_direct("cmd: echo hi")
        assert r == [("run_cmd", {"command": "echo hi"})]

    def test_open_app(self):
        r = parse_direct("ac notepad")
        assert r == [("open_app", {"target": "notepad"})]

    def test_listele_with_alias(self):
        r = parse_direct("listele pas")
        assert r is not None
        assert r[0][0] == "list_dir"
        assert "PAS" in r[0][1]["path"]

    def test_klasorundeki_dosyalari_sirala(self):
        r = parse_direct("pas klasorundeki dosyalari sirala")
        assert r is not None
        assert r[0][0] == "list_dir"

    def test_read_file(self):
        r = parse_direct("oku test.txt")
        assert r == [("read_file", {"path": "test.txt"})]

    def test_delete(self):
        r = parse_direct("sil C:\\temp\\x.txt")
        assert r == [("delete_path", {"path": "C:\\temp\\x.txt"})]

    def test_system_info(self):
        r = parse_direct("sistem bilgisi")
        assert r == [("system_info", {})]

    def test_web_research(self):
        r = parse_direct("internette ara yapay zeka")
        assert r == [("web_research", {"query": "yapay zeka"})]

    def test_web_research_typos(self):
        assert parse_direct("interneete ara caravella") == [
            ("web_research", {"query": "caravella"})
        ]
        assert parse_direct("internete ara caravella") == [("web_research", {"query": "caravella"})]
        assert parse_direct("lutfen interneete ara caravella") == [
            ("web_research", {"query": "caravella"})
        ]
        assert parse_direct("ara caravella internette") == [
            ("web_research", {"query": "caravella"})
        ]
        assert parse_direct("internette dolma kalem ara") == [
            ("web_research", {"query": "dolma kalem"})
        ]
        assert parse_direct("-internette dolma kalem ara") == [
            ("web_research", {"query": "dolma kalem"})
        ]
        assert parse_direct("lutfen internette dolma kalem ara") == [
            ("web_research", {"query": "dolma kalem"})
        ]
        assert parse_direct("dolma kalem internette ara") == [
            ("web_research", {"query": "dolma kalem"})
        ]

    def test_natural_intent_search_and_open(self):
        assert parse_direct("caravella nedir") == [("web_research", {"query": "caravella"})]
        assert parse_direct("caravella hakkinda") == [("web_research", {"query": "caravella"})]
        assert parse_direct("chrome ac") == [("open_app", {"target": "chrome"})]
        assert parse_direct("notepad'i ac") == [("open_app", {"target": "notepad"})]
        cmd_open = parse_direct("cdm komutu calistir pas klasorunu ac")
        assert cmd_open is not None
        assert cmd_open[0][0] == "open_app"
        assert "PAS" in cmd_open[0][1]["target"].upper()
        py_run = parse_direct(r"D:\PARS TABELA\PAS python main.py komutunu calistir")
        assert py_run is not None
        assert py_run[0][0] == "run_cmd"
        assert py_run[0][1]["command"] == "python main.py"
        assert "PAS" in py_run[0][1]["cwd"].upper()
        assert parse_direct("bilgisayari kapat evet") == [("shutdown_workstation", {})]
        assert parse_direct("bu nedir") is None

    def test_show_folder_contents_keeps_full_path(self):
        r = parse_direct(r"d:\ pas klasörü içeriğini göster")
        assert r is not None
        assert r[0][0] == "list_dir"
        path = r[0][1]["path"]
        assert path.rstrip("\\").upper().endswith("PAS")
        assert path.rstrip("\\").upper() != "D:"

        r2 = parse_direct(f"{project_root().parent} içeriğini göster")
        assert r2 is not None
        assert r2[0][0] == "list_dir"
        assert Path(r2[0][1]["path"]).resolve() == project_root().parent.resolve()

    def test_inside_what_and_open_folder(self):
        r = parse_direct("pas icinde ne var")
        assert r is not None
        assert r[0][0] == "list_dir"
        assert "PAS" in r[0][1]["path"].upper()
        r2 = parse_direct("pas klasorunde neler var")
        assert r2 is not None
        assert r2[0][0] == "list_dir"
        r3 = parse_direct(f"{project_root().parent} klasorunu ac")
        assert r3 is not None
        assert r3[0][0] == "open_app"
        assert Path(r3[0][1]["target"]).resolve() == project_root().parent.resolve()

    def test_folder_shortcuts_and_ekrana_bak(self):
        r = parse_direct("indirilenleri listele")
        assert r is not None
        assert r[0][0] == "list_dir"
        assert "Downloads" in r[0][1]["path"]
        r2 = parse_direct("masaustunu ac")
        assert r2 is not None
        assert r2[0][0] == "open_app"
        assert "Desktop" in r2[0][1]["target"]
        r3 = parse_direct("belgeleri goster")
        assert r3 is not None
        assert r3[0][0] == "list_dir"
        assert "Documents" in r3[0][1]["path"]
        r4 = parse_direct("resimleri listele")
        assert r4 is not None
        assert r4[0][0] == "list_dir"
        r5 = parse_direct("temp ac")
        assert r5 is not None
        assert r5[0][0] == "open_app"
        assert parse_direct("ekrana bak") == [("screen_describe", {})]

    def test_latest_open_close_weather_translate(self, monkeypatch, tmp_path):
        target = tmp_path / "a.pdf"
        target.write_text("x", encoding="utf-8")
        monkeypatch.setattr(
            "agent.fallback.latest_file",
            lambda folder, suffixes=None: str(target),
        )
        assert parse_direct("son indirdigimi ac") == [("open_app", {"target": str(target)})]
        assert parse_direct("son pdf'i ac") == [("open_app", {"target": str(target)})]
        assert parse_direct("son masaustu dosyasini ac") == [("open_app", {"target": str(target)})]
        assert parse_direct("son ekran goruntusunu ac") == [("open_app", {"target": str(target)})]
        assert parse_direct("son belgeyi ac") == [("open_app", {"target": str(target)})]
        assert parse_direct("son videoyu ac") == [("open_app", {"target": str(target)})]
        assert parse_direct("son resmi ac") == [("open_app", {"target": str(target)})]
        assert parse_direct("son muzigi ac") == [("open_app", {"target": str(target)})]
        assert parse_direct("chrome kapat") == [
            ("window_action", {"title": "chrome", "action": "close"})
        ]
        assert parse_direct("kapat notepad") == [
            ("window_action", {"title": "notepad", "action": "close"})
        ]
        assert parse_direct("hava durumu istanbul") == [
            ("web_research", {"query": "hava durumu istanbul"})
        ]
        cevir = parse_direct("cevir hello")
        assert cevir is not None
        assert cevir[0][0] == "web_research"
        assert "hello" in cevir[0][1]["query"]

    def test_instant_clock(self):
        text = instant_reply("saat kac")
        assert text is not None
        assert ":" in text
        assert instant_reply("chrome ac") is None

    def test_lock_workstation_cmd(self):
        assert parse_direct("bilgisayari kilitle") == [("lock_workstation", {})]
        assert parse_direct("oturumu kilitle") == [("lock_workstation", {})]
        assert parse_direct("geri donusum kutusunu ac") == [
            ("open_app", {"target": "shell:RecycleBinFolder"})
        ]
        assert parse_direct("geri donusumu bosalt") == [("empty_recycle_bin", {})]
        assert parse_direct("pencereleri kucult") == [("minimize_all_windows", {})]
        assert parse_direct("chrome kucult") == [
            ("window_action", {"title": "chrome", "action": "minimize"})
        ]
        assert parse_direct("chrome buyut") == [
            ("window_action", {"title": "chrome", "action": "maximize"})
        ]
        assert parse_direct("pil durumu") == [("battery_status", {})]
        zip_cmd = parse_direct("pas zipla")
        assert zip_cmd is not None
        assert zip_cmd[0][0] == "zip_path"
        unzip_cmd = parse_direct("cikar rapor.zip")
        assert unzip_cmd is not None
        assert unzip_cmd[0][0] == "unzip_path"
        assert parse_direct("sesi kapat") == [("volume_control", {"action": "mute"})]
        assert parse_direct("sesi ac") == [("volume_control", {"action": "unmute"})]
        assert parse_direct("sesi yukselt") == [("volume_control", {"action": "up"})]
        assert parse_direct("sesi kis") == [("volume_control", {"action": "down"})]
        assert parse_direct("wifi durumu") == [("wifi_status", {})]
        assert parse_direct("yeniden adlandir a.txt olarak b.txt") == [
            ("rename_path", {"path": "a.txt", "new_name": "b.txt"}),
        ]
        assert parse_direct("uyku") == [("sleep_workstation", {})]
        assert parse_direct("hazirda bekle") == [("hibernate_workstation", {})]
        assert parse_direct("ekrani kapat") == [("monitor_off", {})]
        assert parse_direct("kopyala rapor.txt") == [
            ("duplicate_path", {"path": "rapor.txt"}),
        ]
        rev = parse_direct("klasorde goster rapor.txt")
        assert rev is not None
        assert rev[0][0] == "reveal_in_explorer"
        assert parse_direct("panodaki resmi kaydet") == [
            ("save_clipboard_image", {"destination": ""}),
        ]
        assert parse_direct("notepad ile ac rapor.txt") == [
            ("open_with", {"app": "notepad", "path": "rapor.txt"}),
        ]
        assert parse_direct("yazdir rapor.txt") == [("print_path", {"path": "rapor.txt"})]
        assert parse_direct("rapor.txt ozellikleri") == [("file_info", {"path": "rapor.txt"})]
        assert parse_direct("sistem bilgisi") == [("system_info", {})]
        assert parse_direct("kisayol rapor.txt") == [
            ("create_shortcut", {"path": "rapor.txt", "destination": ""}),
        ]
        assert parse_direct("gecici dosyalari sil") == [("empty_temp", {})]
        assert parse_direct("gorev yoneticisi") == [("open_app", {"target": "taskmgr"})]
        assert parse_direct("hesap makinesi") == [("open_app", {"target": "calc"})]
        assert parse_direct("kamera") == [
            ("open_app", {"target": "microsoft.windows.camera:"}),
        ]
        assert parse_direct("kamerayi ac") == [
            ("open_app", {"target": "microsoft.windows.camera:"}),
        ]
        assert parse_direct("takvim ac") == [("open_app", {"target": "outlookcal:"})]
        assert parse_direct("not defteri") == [("open_app", {"target": "notepad"})]
        assert parse_direct("paint") == [("open_app", {"target": "mspaint"})]
        assert parse_direct("yapiskan notlar") == [("open_app", {"target": "stikynot:"})]
        assert parse_direct("saat uygulamasi") == [("open_app", {"target": "ms-clock:"})]
        assert parse_direct("posta") == [("open_app", {"target": "outlookmail:"})]
        assert parse_direct("terminal") == [("open_app", {"target": "wt"})]
        assert parse_direct("windows terminal") == [("open_app", {"target": "wt"})]
        assert parse_direct("komut satiri") == [("open_app", {"target": "cmd"})]
        assert parse_direct("powershell") == [("open_app", {"target": "powershell"})]
        assert parse_direct("powershell ac") == [("open_app", {"target": "powershell"})]
        assert parse_direct("denetim masasi") == [("open_app", {"target": "control"})]
        assert parse_direct("cihaz yoneticisi") == [("open_app", {"target": "devmgmt.msc"})]
        assert parse_direct("word") == [("open_app", {"target": "winword"})]
        assert parse_direct("excel ac") == [("open_app", {"target": "excel"})]
        assert parse_direct("edge") == [("open_app", {"target": "msedge"})]
        assert parse_direct("spotify") == [("open_app", {"target": "spotify"})]
        assert parse_direct("vscode") == [("open_app", {"target": "code"})]
        assert parse_direct("ses karisimi") == [("open_app", {"target": "sndvol"})]
        assert parse_direct("buyutec") == [("open_app", {"target": "magnify"})]
        assert parse_direct("whatsapp") == [("open_app", {"target": "whatsapp:"})]
        assert parse_direct("telegram") == [("open_app", {"target": "Telegram"})]
        assert parse_direct("discord") == [("open_app", {"target": "Discord"})]
        assert parse_direct("teams") == [("open_app", {"target": "msteams:"})]
        assert parse_direct("onenote") == [("open_app", {"target": "onenote:"})]
        assert parse_direct("youtube") == [
            ("open_app", {"target": "https://www.youtube.com"}),
        ]
        assert parse_direct("gmail") == [
            ("open_app", {"target": "https://mail.google.com"}),
        ]
        assert parse_direct("harita") == [
            ("open_app", {"target": "https://maps.google.com"}),
        ]
        assert parse_direct("instagram") == [
            ("open_app", {"target": "https://www.instagram.com"}),
        ]
        assert parse_direct("netflix") == [
            ("open_app", {"target": "https://www.netflix.com"}),
        ]
        assert parse_direct("chatgpt") == [
            ("open_app", {"target": "https://chatgpt.com"}),
        ]
        assert parse_direct("windows magaza") == [
            ("open_app", {"target": "ms-windows-store:"}),
        ]
        assert parse_direct("windows guncelleme") == [
            ("open_app", {"target": "ms-settings:windowsupdate"}),
        ]
        assert parse_direct("ses ayarlari") == [
            ("open_app", {"target": "ms-settings:sound"}),
        ]
        assert parse_direct("ekran ayarlari") == [
            ("open_app", {"target": "ms-settings:display"}),
        ]
        assert parse_direct("bluetooth") == [
            ("bluetooth_control", {"action": "get"}),
        ]
        assert parse_direct("bluetooth ayarlari") == [
            ("open_app", {"target": "ms-settings:bluetooth"}),
        ]
        assert parse_direct("bluetooth ac") == [
            ("bluetooth_control", {"action": "on"}),
        ]
        assert parse_direct("bluetooth kapat") == [
            ("bluetooth_control", {"action": "off"}),
        ]
        assert parse_direct("ag ayarlari") == [
            ("open_app", {"target": "ms-settings:network"}),
        ]
        assert parse_direct("ekran klavyesi") == [("open_app", {"target": "osk"})]
        assert parse_direct("disk temizligi") == [("open_app", {"target": "cleanmgr"})]
        assert parse_direct("kaynak izleyici") == [("open_app", {"target": "resmon"})]
        assert parse_direct("gece isigi") == [
            ("nightlight_control", {"action": "on"}),
        ]
        assert parse_direct("gece isigi kapat") == [
            ("nightlight_control", {"action": "off"}),
        ]
        assert parse_direct("gece isigi durumu") == [
            ("nightlight_control", {"action": "get"}),
        ]
        assert parse_direct("gece isigi ayarlari") == [
            ("open_app", {"target": "ms-settings:nightlight"}),
        ]
        assert parse_direct("odak ayarlari") == [
            ("open_app", {"target": "ms-settings:quiethours"}),
        ]
        assert parse_direct("rahatsiz etme") == [
            ("focus_control", {"action": "on"}),
        ]
        assert parse_direct("rahatsiz etme kapat") == [
            ("focus_control", {"action": "off"}),
        ]
        assert parse_direct("kamerayi kapat") == [
            ("privacy_control", {"target": "camera", "action": "off"}),
        ]
        assert parse_direct("kameraya izin ver") == [
            ("privacy_control", {"target": "camera", "action": "on"}),
        ]
        assert parse_direct("kamera izni") == [
            ("privacy_control", {"target": "camera", "action": "get"}),
        ]
        assert parse_direct("kamera ayarlari") == [
            ("open_app", {"target": "ms-settings:privacy-webcam"}),
        ]
        assert parse_direct("mikrofonu kapat") == [
            ("privacy_control", {"target": "microphone", "action": "off"}),
        ]
        assert parse_direct("mikrofon ac") == [
            ("privacy_control", {"target": "microphone", "action": "on"}),
        ]
        assert parse_direct("mikrofon") == [
            ("privacy_control", {"target": "microphone", "action": "get"}),
        ]
        assert parse_direct("mikrofon ayarlari") == [
            ("open_app", {"target": "ms-settings:privacy-microphone"}),
        ]
        assert parse_direct("konumu kapat") == [
            ("privacy_control", {"target": "location", "action": "off"}),
        ]
        assert parse_direct("konumu ac") == [
            ("privacy_control", {"target": "location", "action": "on"}),
        ]
        assert parse_direct("konum ayarlari") == [
            ("open_app", {"target": "ms-settings:privacy-location"}),
        ]
        assert parse_direct("pil tasarrufu") == [
            ("battery_saver_control", {"action": "on"}),
        ]
        assert parse_direct("pil tasarrufu kapat") == [
            ("battery_saver_control", {"action": "off"}),
        ]
        assert parse_direct("pil tasarrufu durumu") == [
            ("battery_saver_control", {"action": "get"}),
        ]
        assert parse_direct("pil tasarrufu ayarlari") == [
            ("open_app", {"target": "ms-settings:batterysaver"}),
        ]
        assert parse_direct("pil durumu") == [("battery_status", {})]
        assert parse_direct("yakindan paylas") == [
            ("nearby_share_control", {"action": "on"}),
        ]
        assert parse_direct("yakindan paylas kapat") == [
            ("nearby_share_control", {"action": "off"}),
        ]
        assert parse_direct("yakindan paylas ayarlari") == [
            ("open_app", {"target": "ms-settings:crossdevice"}),
        ]
        assert parse_direct("ucak modu") == [
            ("airplane_control", {"action": "on"}),
        ]
        assert parse_direct("ucak modu kapat") == [
            ("airplane_control", {"action": "off"}),
        ]
        assert parse_direct("ucak modu ayarlari") == [
            ("open_app", {"target": "ms-settings:network-airplanemode"}),
        ]
        assert parse_direct("gizli dosyalari goster") == [
            ("explorer_control", {"target": "hidden", "action": "on"}),
        ]
        assert parse_direct("gizli dosyalari gizle") == [
            ("explorer_control", {"target": "hidden", "action": "off"}),
        ]
        assert parse_direct("gizli pencere") == [
            ("press_keys", {"keys": "ctrl+shift+n"}),
        ]
        assert parse_direct("dosya uzantilarini goster") == [
            ("explorer_control", {"target": "extensions", "action": "on"}),
        ]
        assert parse_direct("masaustu simgelerini gizle") == [
            ("explorer_control", {"target": "desktop", "action": "off"}),
        ]
        assert parse_direct("masaustunu goster") == [("press_keys", {"keys": "win+d"})]
        assert parse_direct("windows pano gecmisi ac") == [
            ("explorer_control", {"target": "clipboard", "action": "on"}),
        ]
        assert parse_direct("pano gecmisi") == [("clipboard_history", {})]
        assert parse_direct("pano ayarlari") == [
            ("open_app", {"target": "ms-settings:clipboard"}),
        ]
        assert parse_direct("klasor ayarlari") == [
            ("open_app", {"target": "control folders"}),
        ]
        assert parse_direct("anlatici") == [
            ("accessibility_control", {"target": "narrator", "action": "on"}),
        ]
        assert parse_direct("anlatici kapat") == [
            ("accessibility_control", {"target": "narrator", "action": "off"}),
        ]
        assert parse_direct("anlatici ayarlari") == [
            ("open_app", {"target": "ms-settings:easeofaccess-narrator"}),
        ]
        assert parse_direct("yuksek kontrast") == [
            ("accessibility_control", {"target": "contrast", "action": "on"}),
        ]
        assert parse_direct("yuksek kontrast kapat") == [
            ("accessibility_control", {"target": "contrast", "action": "off"}),
        ]
        assert parse_direct("yapiskan tuslar") == [
            ("accessibility_control", {"target": "sticky", "action": "on"}),
        ]
        assert parse_direct("yapiskan notlar") == [
            ("open_app", {"target": "stikynot:"}),
        ]
        assert parse_direct("buyuteci kapat") == [
            ("accessibility_control", {"target": "magnifier", "action": "off"}),
        ]
        assert parse_direct("buyutec") == [("open_app", {"target": "magnify"})]
        assert parse_direct("kolay erisim") == [
            ("open_app", {"target": "ms-settings:easeofaccess"}),
        ]
        assert parse_direct("renk filtresi") == [
            ("accessibility_control", {"target": "colorfilter", "action": "on"}),
        ]
        assert parse_direct("renk filtresi kapat") == [
            ("accessibility_control", {"target": "colorfilter", "action": "off"}),
        ]
        assert parse_direct("renkleri ters cevir") == [
            ("accessibility_control", {"target": "colorfilter", "action": "on"}),
        ]
        assert parse_direct("renk filtresi ayarlari") == [
            ("open_app", {"target": "ms-settings:easeofaccess-colorfilter"}),
        ]
        assert parse_direct("gorev cubugunu gizle") == [
            ("taskbar_control", {"target": "autohide", "action": "on"}),
        ]
        assert parse_direct("gorev cubugunu goster") == [
            ("taskbar_control", {"target": "autohide", "action": "off"}),
        ]
        assert parse_direct("widget dugmesini gizle") == [
            ("taskbar_control", {"target": "widgets", "action": "off"}),
        ]
        assert parse_direct("arama kutusunu gizle") == [
            ("taskbar_control", {"target": "search", "action": "off"}),
        ]
        assert parse_direct("arama kutusunu goster") == [
            ("taskbar_control", {"target": "search", "action": "on"}),
        ]
        assert parse_direct("gorev cubugu ayarlari") == [
            ("open_app", {"target": "ms-settings:taskbar"}),
        ]
        assert parse_direct("olay goruntuleyici") == [
            ("open_app", {"target": "eventvwr"}),
        ]
        assert parse_direct("windows hizmetleri") == [
            ("open_app", {"target": "services.msc"}),
        ]
        assert parse_direct("gorev zamanlayicisi") == [
            ("open_app", {"target": "taskschd.msc"}),
        ]
        assert parse_direct("gorevler") is None
        assert parse_direct("google") == [
            ("open_app", {"target": "https://www.google.com"}),
        ]
        assert parse_direct("google ara caravella") == [
            ("web_research", {"query": "caravella"}),
        ]
        assert parse_direct("trendyol") == [
            ("open_app", {"target": "https://www.trendyol.com"}),
        ]
        assert parse_direct("hepsiburada") == [
            ("open_app", {"target": "https://www.hepsiburada.com"}),
        ]
        assert parse_direct("sahibinden") == [
            ("open_app", {"target": "https://www.sahibinden.com"}),
        ]
        assert parse_direct("klavye ayarlari") == [
            ("open_app", {"target": "ms-settings:keyboard"}),
        ]
        assert parse_direct("fare ayarlari") == [
            ("open_app", {"target": "ms-settings:mousetouchpad"}),
        ]
        assert parse_direct("guc ayarlari") == [
            ("open_app", {"target": "ms-settings:powersleep"}),
        ]
        assert parse_direct("pil ayarlari") == [
            ("open_app", {"target": "ms-settings:powersleep"}),
        ]
        assert parse_direct("pil durumu") == [("battery_status", {})]
        assert parse_direct("saat ayarlari") == [
            ("open_app", {"target": "ms-settings:dateandtime"}),
        ]
        assert parse_direct("saat uygulamasi") == [
            ("open_app", {"target": "ms-clock:"}),
        ]
        assert parse_direct("depolama") == [
            ("open_app", {"target": "ms-settings:storagesense"}),
        ]
        assert parse_direct("varsayilan uygulamalar") == [
            ("open_app", {"target": "ms-settings:defaultapps"}),
        ]
        assert parse_direct("hakkinda") == [
            ("open_app", {"target": "ms-settings:about"}),
        ]
        assert parse_direct("sistem hakkinda") == [
            ("open_app", {"target": "ms-settings:about"}),
        ]
        assert parse_direct("caravella hakkinda") == [
            ("web_research", {"query": "caravella"}),
        ]
        assert parse_direct("disk yonetimi") == [
            ("open_app", {"target": "diskmgmt.msc"}),
        ]
        assert parse_direct("disk durumu") == [("disk_usage", {})]
        assert parse_direct("disk temizligi") == [("open_app", {"target": "cleanmgr"})]
        assert parse_direct("powerpoint") == [("open_app", {"target": "powerpnt"})]
        assert parse_direct("zoom") == [("open_app", {"target": "zoom"})]
        assert parse_direct("zoom sifirla") == [("press_keys", {"keys": "ctrl+0"})]
        assert parse_direct("outlook") == [("open_app", {"target": "outlookmail:"})]
        assert parse_direct("posta") == [("open_app", {"target": "outlookmail:"})]
        assert parse_direct("facebook") == [
            ("open_app", {"target": "https://www.facebook.com"}),
        ]
        assert parse_direct("facebook nedir") == [
            ("web_research", {"query": "facebook"}),
        ]
        assert parse_direct("tiktok") == [
            ("open_app", {"target": "https://www.tiktok.com"}),
        ]
        assert parse_direct("wikipedia") == [
            ("open_app", {"target": "https://tr.wikipedia.org"}),
        ]
        assert parse_direct("n11") == [
            ("open_app", {"target": "https://www.n11.com"}),
        ]
        assert parse_direct("dil ayarlari") == [
            ("open_app", {"target": "ms-settings:regionlanguage"}),
        ]
        assert parse_direct("gizlilik") == [
            ("open_app", {"target": "ms-settings:privacy"}),
        ]
        assert parse_direct("hesap ayarlari") == [
            ("open_app", {"target": "ms-settings:accounts"}),
        ]
        assert parse_direct("hesaplar") == [
            ("open_app", {"target": "ms-settings:accounts"}),
        ]
        assert parse_direct("hesap makinesi") == [("open_app", {"target": "calc"})]
        assert parse_direct("yazicilar") == [
            ("open_app", {"target": "ms-settings:printers"}),
        ]
        assert parse_direct("yazdir") == [("press_keys", {"keys": "ctrl+p"})]
        assert parse_direct("baslangic uygulamalari") == [
            ("open_app", {"target": "ms-settings:startupapps"}),
        ]
        assert parse_direct("baslangica ekle") == [
            ("enable_startup", {"mode": "ui"}),
        ]
        assert parse_direct("baslangic durumu") == [("startup_status", {})]
        assert parse_direct("performans izleyici") == [("open_app", {"target": "perfmon"})]
        assert parse_direct("kaynak izleyici") == [("open_app", {"target": "resmon"})]
        assert parse_direct("msconfig") == [("open_app", {"target": "msconfig"})]
        assert parse_direct("sistem yapilandirmasi") == [
            ("open_app", {"target": "msconfig"}),
        ]
        assert parse_direct("sistem bilgisi") == [("system_info", {})]
        assert parse_direct("firefox") == [("open_app", {"target": "firefox"})]
        assert parse_direct("skype") == [("open_app", {"target": "skype:"})]
        assert parse_direct("steam") == [("open_app", {"target": "steam"})]
        assert parse_direct("vlc") == [("open_app", {"target": "vlc"})]
        assert parse_direct("linkedin") == [
            ("open_app", {"target": "https://www.linkedin.com"}),
        ]
        assert parse_direct("amazon") == [
            ("open_app", {"target": "https://www.amazon.com.tr"}),
        ]
        assert parse_direct("amazon nedir") == [
            ("web_research", {"query": "amazon"}),
        ]
        assert parse_direct("yemeksepeti") == [
            ("open_app", {"target": "https://www.yemeksepeti.com"}),
        ]
        assert parse_direct("reddit") == [
            ("open_app", {"target": "https://www.reddit.com"}),
        ]
        assert parse_direct("windows guvenligi") == [
            ("open_app", {"target": "ms-settings:windowsdefender"}),
        ]
        assert parse_direct("bildirim ayarlari") == [
            ("open_app", {"target": "ms-settings:notifications"}),
        ]
        assert parse_direct("bildirimler") == [("press_keys", {"keys": "win+n"})]
        assert parse_direct("kolay erisim") == [
            ("open_app", {"target": "ms-settings:easeofaccess"}),
        ]
        assert parse_direct("wifi ayarlari") == [
            ("open_app", {"target": "ms-settings:network-wifi"}),
        ]
        assert parse_direct("wifi kes") == [
            ("wifi_control", {"action": "disconnect"}),
        ]
        assert parse_direct("wifi kapat") == [
            ("wifi_control", {"action": "off"}),
        ]
        assert parse_direct("wifi ac") == [
            ("wifi_control", {"action": "on"}),
        ]
        assert parse_direct("ag ayarlari") == [
            ("open_app", {"target": "ms-settings:network"}),
        ]
        assert parse_direct("chrome") == [("open_app", {"target": "chrome"})]
        assert parse_direct("chrome ac") == [("open_app", {"target": "chrome"})]
        assert parse_direct("chrome kapat") == [
            ("window_action", {"title": "chrome", "action": "close"}),
        ]
        assert parse_direct("uzak masaustu") == [("open_app", {"target": "mstsc"})]
        assert parse_direct("obs") == [("open_app", {"target": "obs"})]
        assert parse_direct("karakter haritasi") == [("open_app", {"target": "charmap"})]
        assert parse_direct("twitch") == [
            ("open_app", {"target": "https://www.twitch.tv"}),
        ]
        assert parse_direct("pinterest") == [
            ("open_app", {"target": "https://www.pinterest.com"}),
        ]
        assert parse_direct("github") == [
            ("open_app", {"target": "https://github.com"}),
        ]
        assert parse_direct("google drive") == [
            ("open_app", {"target": "https://drive.google.com"}),
        ]
        assert parse_direct("drive") == [
            ("open_app", {"target": "https://drive.google.com"}),
        ]
        assert parse_direct("google") == [
            ("open_app", {"target": "https://www.google.com"}),
        ]
        assert parse_direct("copilot") == [
            ("open_app", {"target": "https://copilot.microsoft.com"}),
        ]
        assert parse_direct("gemini") == [
            ("open_app", {"target": "https://gemini.google.com"}),
        ]
        assert parse_direct("canva") == [
            ("open_app", {"target": "https://www.canva.com"}),
        ]
        assert parse_direct("opera") == [("open_app", {"target": "opera"})]
        assert parse_direct("ntv") == [
            ("open_app", {"target": "https://www.ntv.com.tr"}),
        ]
        assert parse_direct("google photos") == [
            ("open_app", {"target": "https://photos.google.com"}),
        ]
        assert parse_direct("calistir") == [("press_keys", {"keys": "win+r"})]
        assert parse_direct("pencere duzeni") == [("press_keys", {"keys": "win+z"})]
        assert parse_direct("guc kullanici menusu") == [
            ("press_keys", {"keys": "win+x"}),
        ]
        assert parse_direct("ses karisimi") == [("open_app", {"target": "sndvol"})]
        assert parse_direct("ayarlar") == [("open_app", {"target": "ms-settings:"})]
        assert parse_direct("harita nedir") == [
            ("web_research", {"query": "harita"}),
        ]
        assert parse_direct("youtube nedir") == [
            ("web_research", {"query": "youtube"}),
        ]
        assert parse_direct("posta") == [("open_app", {"target": "outlookmail:"})]
        assert parse_direct("word ile ac rapor.docx") == [
            ("open_with", {"app": "word", "path": "rapor.docx"}),
        ]
        assert parse_direct("ust klasor") == [("press_keys", {"keys": "alt+up"})]
        assert parse_direct("ozellikler") == [("press_keys", {"keys": "alt+enter"})]
        assert parse_direct("seciliyi adlandir") == [("press_keys", {"keys": "f2"})]
        assert parse_direct("seciliyi sil") == [("press_keys", {"keys": "delete"})]
        assert parse_direct("sil C:\\temp\\x.txt") == [
            ("delete_path", {"path": r"C:\temp\x.txt"}),
        ]
        assert parse_direct("rapor.txt ozellikleri") == [("file_info", {"path": "rapor.txt"})]
        assert parse_direct("ps: Get-Date") == [
            ("run_powershell", {"command": "Get-Date"}),
        ]
        assert parse_direct("cmd: echo hi") == [("run_cmd", {"command": "echo hi"})]
        assert parse_direct("windows ara spotify") == [
            ("start_menu_search", {"query": "spotify"}),
        ]
        assert parse_direct("program ara calc") == [
            ("start_menu_search", {"query": "calc"}),
        ]
        assert parse_direct("dosya ara rapor")[0][0] == "search_files"
        assert parse_direct("gizli pencere") == [("press_keys", {"keys": "ctrl+shift+n"})]
        assert parse_direct("favoriler") == [("press_keys", {"keys": "ctrl+shift+o"})]
        assert parse_direct("yer imi cubugu") == [("press_keys", {"keys": "ctrl+shift+b"})]
        assert parse_direct("widgetler") == [("press_keys", {"keys": "win+w"})]
        assert parse_direct("kablosuz ekran") == [("press_keys", {"keys": "win+k"})]
        assert parse_direct("ana sayfa") == [("press_keys", {"keys": "alt+home"})]
        assert parse_direct("gelistirici araclari") == [("press_keys", {"keys": "f12"})]
        assert parse_direct("sayfa gecmisi") == [("press_keys", {"keys": "ctrl+h"})]
        assert parse_direct("pano gecmisi") == [("clipboard_history", {})]
        assert parse_direct("baslat menusu") == [("press_keys", {"keys": "win"})]
        assert parse_direct("notepad ile ac rapor.txt") == [
            ("open_with", {"app": "notepad", "path": "rapor.txt"}),
        ]
        assert parse_direct("disk durumu") == [("disk_usage", {})]
        assert parse_direct("bos alan") == [("disk_usage", {})]
        assert parse_direct("icerigi kopyala rapor.txt") == [
            ("copy_text_clipboard", {"path": "rapor.txt"}),
        ]
        assert parse_direct("yeni klasor notlar")[0][0] == "create_dir"
        src = parse_direct("indirilenlerde ara fatura")
        assert src is not None
        assert src[0][0] == "search_files"
        assert src[0][1]["query"] == "fatura"
        assert parse_direct("dosya ara rapor")[0][0] == "search_files"
        assert parse_direct("asagi kaydir") == [("mouse_scroll", {"amount": -5})]
        assert parse_direct("yukari kaydir") == [("mouse_scroll", {"amount": 5})]
        assert parse_direct("cift tikla Kaydet") == [
            ("click_text", {"text": "Kaydet", "button": "left", "clicks": 2}),
        ]
        assert parse_direct("sag tikla Kaydet") == [
            ("click_text", {"text": "Kaydet", "button": "right"}),
        ]
        assert parse_direct("klavyeden yaz merhaba") == [
            ("type_text", {"text": "merhaba"}),
        ]
        assert parse_direct("enter'a bas") == [("press_keys", {"keys": "enter"})]
        assert parse_direct("yapistir") == [("press_keys", {"keys": "ctrl+v"})]
        assert parse_direct("secimi kopyala") == [("press_keys", {"keys": "ctrl+c"})]
        assert parse_direct("asagi") == [("mouse_scroll", {"amount": -5})]
        assert parse_direct("sayfa asagi") == [("press_keys", {"keys": "pagedown"})]
        assert parse_direct("oynat") == [("press_keys", {"keys": "space"})]
        assert parse_direct("yeni sekme") == [("press_keys", {"keys": "ctrl+t"})]
        assert parse_direct("sekmeyi kapat") == [("press_keys", {"keys": "ctrl+w"})]
        assert parse_direct("tum sekmeleri kapat") == [
            ("press_keys", {"keys": "ctrl+shift+w"}),
        ]
        assert parse_direct("sonraki sekme") == [("press_keys", {"keys": "ctrl+tab"})]
        assert parse_direct("onceki sekme") == [("press_keys", {"keys": "ctrl+shift+tab"})]
        assert parse_direct("kesit al") == [("press_keys", {"keys": "win+shift+s"})]
        assert parse_direct("hizli ayarlar") == [("press_keys", {"keys": "win+a"})]
        assert parse_direct("emoji") == [("press_keys", {"keys": "win+."})]
        assert parse_direct("ekran kaydi") == [("press_keys", {"keys": "win+alt+r"})]
        assert parse_direct("kayit baslat") == [("press_keys", {"keys": "win+alt+r"})]
        assert parse_direct("kes") == [("press_keys", {"keys": "ctrl+x"})]
        assert parse_direct("kaydet") == [("press_keys", {"keys": "ctrl+s"})]
        assert parse_direct("farkli kaydet") == [("press_keys", {"keys": "ctrl+shift+s"})]
        assert parse_direct("kalin yap") == [("press_keys", {"keys": "ctrl+b"})]
        assert parse_direct("italik") == [("press_keys", {"keys": "ctrl+i"})]
        assert parse_direct("alti ciz") == [("press_keys", {"keys": "ctrl+u"})]
        assert parse_direct("yaziyi ortala") == [("press_keys", {"keys": "ctrl+e"})]
        assert parse_direct("ortala") == [("press_keys", {"keys": "ctrl+e"})]
        assert parse_direct("geri sil") == [("press_keys", {"keys": "backspace"})]
        assert parse_direct("oyun cubugu") == [("press_keys", {"keys": "win+g"})]
        assert parse_direct("geri git") == [("press_keys", {"keys": "alt+left"})]
        assert parse_direct("yenile") == [("press_keys", {"keys": "f5"})]
        assert parse_direct("zorla yenile") == [("press_keys", {"keys": "ctrl+f5"})]
        assert parse_direct("yakinlastirmayi sifirla") == [("press_keys", {"keys": "ctrl+0"})]
        assert parse_direct("yakinlastir") == [("press_keys", {"keys": "ctrl+="})]
        assert parse_direct("sesi kapat") == [("volume_control", {"action": "mute"})]
        assert parse_direct("tam ekran") == [("press_keys", {"keys": "f11"})]
        assert parse_direct("baslat menusu") == [("press_keys", {"keys": "win"})]
        assert parse_direct("sonraki") == [("press_keys", {"keys": "tab"})]
        assert parse_direct("tumunu sec") == [("press_keys", {"keys": "ctrl+a"})]
        assert parse_direct("bilgisayari kapat") == [("shutdown_workstation", {})]
        assert parse_direct("yeniden baslat") == [("restart_workstation", {})]
        assert parse_direct("kapatmayi iptal") == [("abort_shutdown", {})]
        assert parse_direct("masaustunu goster") == [("press_keys", {"keys": "win+d"})]
        assert parse_direct("masaustune gec") == [("press_keys", {"keys": "win+d"})]
        assert parse_direct("gorev gorunumu") == [("press_keys", {"keys": "win+tab"})]
        assert parse_direct("sonraki masaustu") == [("press_keys", {"keys": "win+ctrl+right"})]
        assert parse_direct("onceki masaustu") == [("press_keys", {"keys": "win+ctrl+left"})]
        assert parse_direct("yeni masaustu") == [("press_keys", {"keys": "win+ctrl+d"})]
        assert parse_direct("yinele") == [("press_keys", {"keys": "ctrl+y"})]
        assert parse_direct("ileri al") == [("press_keys", {"keys": "ctrl+y"})]
        assert parse_direct("ileri") == [("press_keys", {"keys": "alt+right"})]
        assert parse_direct("sekmeyi geri ac") == [("press_keys", {"keys": "ctrl+shift+t"})]
        assert parse_direct("yeni pencere") == [("press_keys", {"keys": "ctrl+n"})]
        assert parse_direct("bildirimler") == [("press_keys", {"keys": "win+n"})]
        assert parse_direct("dosya gezgini") == [("press_keys", {"keys": "win+e"})]
        assert parse_direct("kopyala") == [("press_keys", {"keys": "ctrl+c"})]
        assert parse_direct("kopyala rapor.txt") == [
            ("duplicate_path", {"path": "rapor.txt"}),
        ]
        assert parse_direct("chrome'a gec") == [
            ("activate_window", {"title": "chrome"}),
        ]
        assert parse_direct("gec notepad") == [
            ("activate_window", {"title": "notepad"}),
        ]
        assert parse_direct("sonraki") == [("press_keys", {"keys": "tab"})]
        assert parse_direct("sonraki sarki") == [("media_control", {"action": "next"})]
        assert parse_direct("onceki sarki") == [("media_control", {"action": "prev"})]
        assert parse_direct("sarkiyi oynat") == [("media_control", {"action": "play"})]
        assert parse_direct("sarkiyi durdur") == [("media_control", {"action": "stop"})]
        assert parse_direct("parlakligi arttir") == [("brightness_control", {"action": "up"})]
        assert parse_direct("parlakligi azalt") == [("brightness_control", {"action": "down"})]
        assert parse_direct("parlaklik 50") == [
            ("brightness_control", {"action": "set", "percent": 50}),
        ]
        assert parse_direct("parlaklik") == [("brightness_control", {"action": "get"})]
        assert parse_direct("yazdir") == [("press_keys", {"keys": "ctrl+p"})]
        assert parse_direct("secimi oku") == [("read_selection", {})]
        assert parse_direct("panoyu oku") == [("clipboard_read", {})]
        assert parse_direct("oku pano") == [("clipboard_read", {})]
        assert parse_direct("oku rapor.txt") == [("read_file", {"path": "rapor.txt"})]
        assert parse_direct("karanlik mod") == [("theme_control", {"action": "dark"})]
        assert parse_direct("aydinlik mod") == [("theme_control", {"action": "light"})]
        assert parse_direct("tema degistir") == [("theme_control", {"action": "toggle"})]
        assert parse_direct("tema") == [("theme_control", {"action": "get"})]
        assert parse_direct("wifi kes") == [("wifi_control", {"action": "disconnect"})]
        assert parse_direct("wifi baglan") == [("wifi_control", {"action": "connect"})]
        assert parse_direct("wifi durumu") == [("wifi_status", {})]
        assert parse_direct("sesi kapat") == [("volume_control", {"action": "mute"})]
        assert parse_direct("sola yasla") == [("press_keys", {"keys": "win+left"})]
        assert parse_direct("saga yasla") == [("press_keys", {"keys": "win+right"})]
        assert parse_direct("pencereyi kapla") == [("press_keys", {"keys": "win+up"})]
        assert parse_direct("pencereyi kucult") == [("press_keys", {"keys": "win+down"})]
        assert parse_direct("eski haline") == [("press_keys", {"keys": "win+down"})]
        assert parse_direct("diger ekrana") == [("press_keys", {"keys": "win+shift+right"})]
        assert parse_direct("projeksiyon") == [("press_keys", {"keys": "win+p"})]
        assert parse_direct("yalniz bu ekran") == [
            ("display_control", {"mode": "internal"}),
        ]
        assert parse_direct("ekrani kopyala") == [
            ("display_control", {"mode": "clone"}),
        ]
        assert parse_direct("ekrani genislet") == [
            ("display_control", {"mode": "extend"}),
        ]
        assert parse_direct("ikinci ekran") == [
            ("display_control", {"mode": "external"}),
        ]
        assert parse_direct("ekran durumu") == [
            ("display_control", {"mode": "get"}),
        ]
        assert parse_direct("hoparlor") == [
            ("playback_control", {"target": "speaker"}),
        ]
        assert parse_direct("kulaklik") == [
            ("playback_control", {"target": "headphone"}),
        ]
        assert parse_direct("dokunmatik pad kapat") == [
            ("touchpad_control", {"action": "off"}),
        ]
        assert parse_direct("mobil hotspot") == [
            ("hotspot_control", {"action": "on"}),
        ]
        assert parse_direct("yuksek performans") == [
            ("powerplan_control", {"plan": "high"}),
        ]
        assert parse_direct("guc tasarrufu plani") == [
            ("powerplan_control", {"plan": "saver"}),
        ]
        assert parse_direct("seffaflik kapat") == [
            ("appearance_control", {"target": "transparency", "action": "off"}),
        ]
        assert parse_direct("animasyonlari kapat") == [
            ("appearance_control", {"target": "animation", "action": "off"}),
        ]
        assert parse_direct("bildirimleri kapat") == [
            ("notification_control", {"action": "off"}),
        ]
        assert parse_direct("ekran kapanmasin") == [
            ("idle_control", {"target": "display", "action": "never"}),
        ]
        assert parse_direct("asla uyuma") == [
            ("idle_control", {"target": "sleep", "action": "never"}),
        ]
        assert parse_direct("oyun modu") == [
            ("gamemode_control", {"action": "on"}),
        ]
        assert parse_direct("print screen kesme araci") == [
            ("snippingkey_control", {"action": "on"}),
        ]
        assert parse_direct("bildirimler") == [("press_keys", {"keys": "win+n"})]
        assert parse_direct("ekrani kapat") == [("monitor_off", {})]
        assert parse_direct("uyku") == [("sleep_workstation", {})]
        assert parse_direct("oyun cubugu") == [("press_keys", {"keys": "win+g"})]
        assert parse_direct("kesit al") == [("press_keys", {"keys": "win+shift+s"})]
        assert parse_direct("depolama algisi") == [
            ("storage_sense_control", {"action": "on"}),
        ]
        assert parse_direct("depolama algisi kapat") == [
            ("storage_sense_control", {"action": "off"}),
        ]
        assert parse_direct("dondurme kilidi") == [
            ("rotation_control", {"action": "on"}),
        ]
        assert parse_direct("gorev gorunumu dugmesini gizle") == [
            ("taskbar_control", {"target": "taskview", "action": "off"}),
        ]
        assert parse_direct("kompakt gorunum") == [
            ("explorer_control", {"target": "compact", "action": "on"}),
        ]
        assert parse_direct("onizleme paneli kapat") == [
            ("explorer_control", {"target": "preview", "action": "off"}),
        ]
        assert parse_direct("depolama") == [
            ("open_app", {"target": "ms-settings:storagesense"}),
        ]
        assert parse_direct("gorev gorunumu") == [("press_keys", {"keys": "win+tab"})]
        assert parse_direct("ekrani kopyala") == [
            ("display_control", {"mode": "clone"}),
        ]
        assert parse_direct("wifi kota") == [
            ("metered_control", {"action": "on"}),
        ]
        assert parse_direct("olculu baglanti kapat") == [
            ("metered_control", {"action": "off"}),
        ]
        assert parse_direct("pencere yapistirma") == [
            ("snap_control", {"action": "on"}),
        ]
        assert parse_direct("snap kapat") == [
            ("snap_control", {"action": "off"}),
        ]
        assert parse_direct("saat saniyesi") == [
            ("clockseconds_control", {"action": "on"}),
        ]
        assert parse_direct("dokunmatik ekran kapat") == [
            ("touchscreen_control", {"action": "off"}),
        ]
        assert parse_direct("oyun kaydi kapat") == [
            ("capture_control", {"action": "off"}),
        ]
        assert parse_direct("wifi kapat") == [
            ("wifi_control", {"action": "off"}),
        ]
        assert parse_direct("yapistir") == [("press_keys", {"keys": "ctrl+v"})]
        assert parse_direct("pencere duzeni") == [("press_keys", {"keys": "win+z"})]
        assert parse_direct("snap") == [("press_keys", {"keys": "win+z"})]
        assert parse_direct("ekran kaydi") == [("press_keys", {"keys": "win+alt+r"})]
        assert parse_direct("dokunmatik pad kapat") == [
            ("touchpad_control", {"action": "off"}),
        ]
        assert parse_direct("oyun modu") == [
            ("gamemode_control", {"action": "on"}),
        ]
        assert parse_direct("fare ivmesi") == [
            ("mouseacc_control", {"action": "on"}),
        ]
        assert parse_direct("fare ivmesi kapat") == [
            ("mouseacc_control", {"action": "off"}),
        ]
        assert parse_direct("suzme tuslari") == [
            ("accessibility_control", {"target": "filter", "action": "on"}),
        ]
        assert parse_direct("filtre tuslari kapat") == [
            ("accessibility_control", {"target": "filter", "action": "off"}),
        ]
        assert parse_direct("gorev cubugu birlestir") == [
            ("taskbar_control", {"target": "combine", "action": "on"}),
        ]
        assert parse_direct("gorev cubugu birlestirmeyi kapat") == [
            ("taskbar_control", {"target": "combine", "action": "off"}),
        ]
        assert parse_direct("onay kutulari") == [
            ("explorer_control", {"target": "checkbox", "action": "on"}),
        ]
        assert parse_direct("oge isaret kutulari kapat") == [
            ("explorer_control", {"target": "checkbox", "action": "off"}),
        ]
        assert parse_direct("simgeleri birlestir") == [
            ("taskbar_control", {"target": "combine", "action": "on"}),
        ]
        assert parse_direct("degistirme tuslari") == [
            ("accessibility_control", {"target": "togglekeys", "action": "on"}),
        ]
        assert parse_direct("fare tuslari kapat") == [
            ("accessibility_control", {"target": "mousekeys", "action": "off"}),
        ]
        assert parse_direct("gorev cubugunu ortala") == [
            ("taskbar_control", {"target": "align", "action": "center"}),
        ]
        assert parse_direct("gorev cubugunu sola al") == [
            ("taskbar_control", {"target": "align", "action": "left"}),
        ]
        assert parse_direct("kaydirma cubuklari") == [
            ("appearance_control", {"target": "scrollbar", "action": "on"}),
        ]
        assert parse_direct("pencere sallama kapat") == [
            ("appearance_control", {"target": "shake", "action": "off"}),
        ]
        assert parse_direct("yazarken imleci gizle") == [
            ("pointerfx_control", {"target": "vanish", "action": "on"}),
        ]
        assert parse_direct("fare izi kapat") == [
            ("pointerfx_control", {"target": "trails", "action": "off"}),
        ]
        assert parse_direct("baslik rengi") == [
            ("appearance_control", {"target": "accent", "action": "on"}),
        ]
        assert parse_direct("aero peek kapat") == [
            ("appearance_control", {"target": "peek", "action": "off"}),
        ]
        assert parse_direct("otomatik oynatma kapat") == [
            ("autoplay_control", {"action": "off"}),
        ]
        assert parse_direct("mono ses") == [
            ("mono_control", {"action": "on"}),
        ]
        assert parse_direct("arka pencerede kaydir kapat") == [
            ("pointerfx_control", {"target": "inactive", "action": "off"}),
        ]
        assert parse_direct("suruklerken icerik") == [
            ("appearance_control", {"target": "drag", "action": "on"}),
        ]
        assert parse_direct("gezgini bu pc") == [
            ("explorer_control", {"target": "launch", "action": "on"}),
        ]
        assert parse_direct("gezgini hizli erisim") == [
            ("explorer_control", {"target": "launch", "action": "off"}),
        ]
        assert parse_direct("gorev cubugunda bitir") == [
            ("taskbar_control", {"target": "endtask", "action": "on"}),
        ]
        assert parse_direct("tiklama kilidi") == [
            ("pointerfx_control", {"target": "clicklock", "action": "on"}),
        ]
        assert parse_direct("solak fare kapat") == [
            ("pointerfx_control", {"target": "swap", "action": "off"}),
        ]
        assert parse_direct("dogal kaydirma") == [
            ("pointerfx_control", {"target": "reverse", "action": "on"}),
        ]
        assert parse_direct("sistem dosyalari") == [
            ("explorer_control", {"target": "superhidden", "action": "on"}),
        ]
        assert parse_direct("copilot dugmesi kapat") == [
            ("taskbar_control", {"target": "copilot", "action": "off"}),
        ]
        assert parse_direct("copilot") == [
            ("open_app", {"target": "https://copilot.microsoft.com"}),
        ]
        assert parse_direct("gizli dosyalari goster") == [
            ("explorer_control", {"target": "hidden", "action": "on"}),
        ]
        assert parse_direct("sistem bilgisi") == [("system_info", {})]
        assert parse_direct("fare tuslari kapat") == [
            ("accessibility_control", {"target": "mousekeys", "action": "off"}),
        ]
        assert parse_direct("dokunmatik klavye dugmesi") == [
            ("taskbar_control", {"target": "touchkb", "action": "on"}),
        ]
        assert parse_direct("ekran koruyucu kapat") == [
            ("appearance_control", {"target": "screensaver", "action": "off"}),
        ]
        assert parse_direct("imleci bul") == [
            ("pointerfx_control", {"target": "sonar", "action": "on"}),
        ]
        assert parse_direct("erisim alt cizgileri") == [
            ("appearance_control", {"target": "cues", "action": "on"}),
        ]
        assert parse_direct("gezgin menuleri") == [
            ("explorer_control", {"target": "menus", "action": "on"}),
        ]
        assert parse_direct("ekran klavyesi") == [("open_app", {"target": "osk"})]
        assert parse_direct("dokunmatik pad kapat") == [
            ("touchpad_control", {"action": "off"}),
        ]
        assert parse_direct("ekrani kapat") == [("monitor_off", {})]
        assert parse_direct("baslat menusu") == [("press_keys", {"keys": "win"})]
        assert parse_direct("yazarken imleci gizle") == [
            ("pointerfx_control", {"target": "vanish", "action": "on"}),
        ]
        assert parse_direct("klavye ayarlari") == [
            ("open_app", {"target": "ms-settings:keyboard"}),
        ]
        assert parse_direct("kalem dugmesi") == [
            ("taskbar_control", {"target": "pen", "action": "on"}),
        ]
        assert parse_direct("sohbet dugmesi kapat") == [
            ("taskbar_control", {"target": "chat", "action": "off"}),
        ]
        assert parse_direct("sistem bip") == [
            ("appearance_control", {"target": "beep", "action": "on"}),
        ]
        assert parse_direct("cleartype") == [
            ("appearance_control", {"target": "cleartype", "action": "on"}),
        ]
        assert parse_direct("uzerine gelince odakla") == [
            ("pointerfx_control", {"target": "hover", "action": "on"}),
        ]
        assert parse_direct("teams") == [("open_app", {"target": "msteams:"})]
        assert parse_direct("one getir Chrome") == [
            ("activate_window", {"title": "Chrome"}),
        ]
        assert parse_direct("pencere golgesi kapat") == [
            ("appearance_control", {"target": "shadow", "action": "off"}),
        ]
        assert parse_direct("tam satir sec") == [
            ("explorer_control", {"target": "row", "action": "on"}),
        ]
        assert parse_direct("silme onayi") == [
            ("explorer_control", {"target": "confirm", "action": "on"}),
        ]
        assert parse_direct("numlock acilista") == [
            ("accessibility_control", {"target": "numlock", "action": "on"}),
        ]
        assert parse_direct("klasor ipuclari kapat") == [
            ("explorer_control", {"target": "tips", "action": "off"}),
        ]
        assert parse_direct("seciliyi sil") == [("press_keys", {"keys": "delete"})]
        assert parse_direct("onay kutulari") == [
            ("explorer_control", {"target": "checkbox", "action": "on"}),
        ]
        assert parse_direct("fare tuslari kapat") == [
            ("accessibility_control", {"target": "mousekeys", "action": "off"}),
        ]
        assert parse_direct("pencere sallama kapat") == [
            ("appearance_control", {"target": "shake", "action": "off"}),
        ]
        assert parse_direct("gezgin ayri surec") == [
            ("explorer_control", {"target": "separate", "action": "on"}),
        ]
        assert parse_direct("sikistirilmis renk") == [
            ("explorer_control", {"target": "compcolor", "action": "on"}),
        ]
        assert parse_direct("uzerine gelince altini ciz") == [
            ("appearance_control", {"target": "hottrack", "action": "on"}),
        ]
        assert parse_direct("imlec golgesi kapat") == [
            ("pointerfx_control", {"target": "cursorshadow", "action": "off"}),
        ]
        assert parse_direct("son dosyalari goster") == [
            ("explorer_control", {"target": "recent", "action": "on"}),
        ]
        assert parse_direct("renk filtresi") == [
            ("accessibility_control", {"target": "colorfilter", "action": "on"}),
        ]
        assert parse_direct("uzerine gelince odakla") == [
            ("pointerfx_control", {"target": "hover", "action": "on"}),
        ]
        assert parse_direct("pencere golgesi kapat") == [
            ("appearance_control", {"target": "shadow", "action": "off"}),
        ]
        assert parse_direct("gezgini hizli erisim") == [
            ("explorer_control", {"target": "launch", "action": "off"}),
        ]
        assert parse_direct("yazarken imleci gizle") == [
            ("pointerfx_control", {"target": "vanish", "action": "on"}),
        ]
        assert parse_direct("sik kullanilan klasorler") == [
            ("explorer_control", {"target": "frequent", "action": "on"}),
        ]
        assert parse_direct("gezginde acik klasoru genislet") == [
            ("explorer_control", {"target": "navexpand", "action": "on"}),
        ]
        assert parse_direct("gezginde tum klasorler") == [
            ("explorer_control", {"target": "allfolders", "action": "on"}),
        ]
        assert parse_direct("bos suruculeri gizle") == [
            ("explorer_control", {"target": "emptydrives", "action": "off"}),
        ]
        assert parse_direct("menu animasyonu kapat") == [
            ("appearance_control", {"target": "menuanim", "action": "off"}),
        ]
        assert parse_direct("son dosyalari goster") == [
            ("explorer_control", {"target": "recent", "action": "on"}),
        ]
        assert parse_direct("sikistirilmis renk") == [
            ("explorer_control", {"target": "compcolor", "action": "on"}),
        ]
        assert parse_direct("ekrani genislet") == [
            ("display_control", {"mode": "extend"}),
        ]
        assert parse_direct("gizli dosyalar") == [
            ("explorer_control", {"target": "hidden", "action": "on"}),
        ]
        assert parse_direct("animasyonlari kapat") == [
            ("appearance_control", {"target": "animation", "action": "off"}),
        ]
        assert parse_direct("gezgin menuleri") == [
            ("explorer_control", {"target": "menus", "action": "on"}),
        ]
        assert parse_direct("simge golgesi") == [
            ("explorer_control", {"target": "iconshadow", "action": "on"}),
        ]
        assert parse_direct("acilir kutu animasyonu kapat") == [
            ("appearance_control", {"target": "comboanim", "action": "off"}),
        ]
        assert parse_direct("ipucu animasyonu kapat") == [
            ("appearance_control", {"target": "tooltipanim", "action": "off"}),
        ]
        assert parse_direct("secim solmasi kapat") == [
            ("appearance_control", {"target": "selfade", "action": "off"}),
        ]
        assert parse_direct("yumusak kaydirma kapat") == [
            ("appearance_control", {"target": "smoothscroll", "action": "off"}),
        ]
        assert parse_direct("pencere golgesi kapat") == [
            ("appearance_control", {"target": "shadow", "action": "off"}),
        ]
        assert parse_direct("imlec golgesi kapat") == [
            ("pointerfx_control", {"target": "cursorshadow", "action": "off"}),
        ]
        assert parse_direct("masaustu simgeleri") == [
            ("explorer_control", {"target": "desktop", "action": "get"}),
        ]
        assert parse_direct("menu animasyonu kapat") == [
            ("appearance_control", {"target": "menuanim", "action": "off"}),
        ]
        assert parse_direct("klasor ipuclari kapat") == [
            ("explorer_control", {"target": "tips", "action": "off"}),
        ]
        assert parse_direct("seciliyi sil") == [("press_keys", {"keys": "delete"})]
        assert parse_direct("dogal kaydirma") == [
            ("pointerfx_control", {"target": "reverse", "action": "on"}),
        ]
        assert parse_direct("paylasim sihirbazi") == [
            ("explorer_control", {"target": "sharewizard", "action": "on"}),
        ]
        assert parse_direct("gorev cubugu animasyonu kapat") == [
            ("taskbar_control", {"target": "tbanim", "action": "off"}),
        ]
        assert parse_direct("yari saydam secim kapat") == [
            ("explorer_control", {"target": "alphasel", "action": "off"}),
        ]
        assert parse_direct("gezgin kucuk resimler") == [
            ("explorer_control", {"target": "thumbs", "action": "on"}),
        ]
        assert parse_direct("kisayol oku kapat") == [
            ("explorer_control", {"target": "overlay", "action": "off"}),
        ]
        assert parse_direct("yakindan paylas") == [
            ("nearby_share_control", {"action": "on"}),
        ]
        assert parse_direct("gorev cubugunu gizle") == [
            ("taskbar_control", {"target": "autohide", "action": "on"}),
        ]
        assert parse_direct("animasyonlari kapat") == [
            ("appearance_control", {"target": "animation", "action": "off"}),
        ]
        assert parse_direct("seffaflik") == [
            ("appearance_control", {"target": "transparency", "action": "on"}),
        ]
        assert parse_direct("secim solmasi kapat") == [
            ("appearance_control", {"target": "selfade", "action": "off"}),
        ]
        assert parse_direct("onizleme paneli") == [
            ("explorer_control", {"target": "preview", "action": "on"}),
        ]
        assert parse_direct("ipucu soldurma kapat") == [
            ("appearance_control", {"target": "tooltipfade", "action": "off"}),
        ]
        assert parse_direct("menu soldurma kapat") == [
            ("appearance_control", {"target": "menufade", "action": "off"}),
        ]
        assert parse_direct("duz menuler") == [
            ("appearance_control", {"target": "flatmenu", "action": "on"}),
        ]
        assert parse_direct("ekran koruyucu kilidi") == [
            ("appearance_control", {"target": "sssecure", "action": "on"}),
        ]
        assert parse_direct("gezgini acilista geri yukle") == [
            ("explorer_control", {"target": "persist", "action": "on"}),
        ]
        assert parse_direct("ipucu animasyonu kapat") == [
            ("appearance_control", {"target": "tooltipanim", "action": "off"}),
        ]
        assert parse_direct("secim solmasi kapat") == [
            ("appearance_control", {"target": "selfade", "action": "off"}),
        ]
        assert parse_direct("menu animasyonu kapat") == [
            ("appearance_control", {"target": "menuanim", "action": "off"}),
        ]
        assert parse_direct("gezgin menuleri") == [
            ("explorer_control", {"target": "menus", "action": "on"}),
        ]
        assert parse_direct("ekran koruyucu kapat") == [
            ("appearance_control", {"target": "screensaver", "action": "off"}),
        ]
        assert parse_direct("bilgisayari kilitle") == [("lock_workstation", {})]
        assert parse_direct("numlock acilista") == [
            ("accessibility_control", {"target": "numlock", "action": "on"}),
        ]
        assert parse_direct("gezgin ayri surec") == [
            ("explorer_control", {"target": "separate", "action": "on"}),
        ]
        assert parse_direct("gorsel ses") == [
            ("accessibility_control", {"target": "showsounds", "action": "on"}),
        ]
        assert parse_direct("otomatik duzeltme") == [
            ("accessibility_control", {"target": "autocorrect", "action": "on"}),
        ]
        assert parse_direct("yazi onerileri kapat") == [
            ("accessibility_control", {"target": "predict", "action": "off"}),
        ]
        assert parse_direct("cift bosluk nokta") == [
            ("accessibility_control", {"target": "dblspace", "action": "on"}),
        ]
        assert parse_direct("pencere ici animasyon kapat") == [
            ("appearance_control", {"target": "clientanim", "action": "off"}),
        ]
        assert parse_direct("sesi kapat") == [
            ("volume_control", {"action": "mute"}),
        ]
        assert parse_direct("sistem bip") == [
            ("appearance_control", {"target": "beep", "action": "on"}),
        ]
        assert parse_direct("mono ses") == [
            ("mono_control", {"action": "on"}),
        ]
        assert parse_direct("otomatik oynatma kapat") == [
            ("autoplay_control", {"action": "off"}),
        ]
        assert parse_direct("yazarken imleci gizle") == [
            ("pointerfx_control", {"target": "vanish", "action": "on"}),
        ]
        assert parse_direct("bosluk") == [("press_keys", {"keys": "space"})]
        assert parse_direct("animasyonlari kapat") == [
            ("appearance_control", {"target": "animation", "action": "off"}),
        ]
        assert parse_direct("dosya gezgini") == [("press_keys", {"keys": "win+e"})]
        assert parse_direct("oynat") == [("press_keys", {"keys": "space"})]
        assert parse_direct("onizleme paneli") == [
            ("explorer_control", {"target": "preview", "action": "on"}),
        ]
        assert parse_direct("ortala") == [("press_keys", {"keys": "ctrl+e"})]
        assert parse_direct("sola hizala") == [("press_keys", {"keys": "win+left"})]
        assert parse_direct("asagi kaydir") == [("mouse_scroll", {"amount": -5})]
        assert parse_direct("fare ayarlari") == [
            ("open_app", {"target": "ms-settings:mousetouchpad"}),
        ]
        assert parse_direct("yapiskan tuslar") == [
            ("accessibility_control", {"target": "sticky", "action": "on"}),
        ]
        assert parse_direct("renk filtresi") == [
            ("accessibility_control", {"target": "colorfilter", "action": "on"}),
        ]
        assert parse_direct("gorev cubugunu gizle") == [
            ("taskbar_control", {"target": "autohide", "action": "on"}),
        ]
        assert parse_direct("pencereyi kapat") == [("press_keys", {"keys": "alt+f4"})]
        assert parse_direct("chrome kapat") == [
            ("window_action", {"title": "chrome", "action": "close"}),
        ]
        assert parse_direct("chrome buyut") == [
            ("window_action", {"title": "chrome", "action": "maximize"}),
        ]
        assert parse_direct("pencereleri kucult") == [("minimize_all_windows", {})]
        assert parse_direct("sola") == [("press_keys", {"keys": "left"})]

    def test_remember(self):
        r = parse_direct("hatirla proje = E:\\code")
        assert r == [("remember", {"key": "proje", "value": "E:\\code"})]

    def test_unknown_returns_none(self):
        assert parse_direct("rastgele anlamsiz cumle xyz") is None

    def test_help_returns_none(self):
        assert parse_direct("help") is None

    def test_get_processes(self):
        r = parse_direct("surec listesi")
        assert r == [("get_processes", {"top": 15})]

    def test_search_in_folder(self):
        r = parse_direct("ara rapor in E:\\PAS")
        assert r == [("search_files", {"query": "rapor", "root": "E:\\PAS"})]

    def test_create_dir(self):
        r = parse_direct("mkdir C:\\temp\\new")
        assert r == [("create_dir", {"path": "C:\\temp\\new"})]

    def test_mkdir_on_desktop(self):
        r = parse_direct("masaustunde klasor olustur raporlar")
        assert r is not None
        assert r[0][0] == "create_dir"
        assert "raporlar" in r[0][1]["path"]
        assert "Desktop" in r[0][1]["path"]

    def test_latest_media_folder(self, monkeypatch, tmp_path):
        seen: list[str] = []

        def fake(folder, suffixes=None):
            seen.append(folder)
            return str(tmp_path / "x.bin")

        monkeypatch.setattr("agent.fallback.latest_file", fake)
        parse_direct("son videoyu ac")
        assert seen and ("Video" in seen[0] or "video" in seen[0].lower())
        seen.clear()
        parse_direct("son pdf'i ac")
        assert seen and "Download" in seen[0]

    def test_ekranda_ara_not_search_files(self):
        r = parse_direct("ekranda ara kaydet")
        assert r is not None
        assert r[0][0] == "find_on_screen"

    def test_move_and_copy(self):
        r = parse_direct("kopyala a.txt -> b.txt")
        assert r == [("copy_path", {"source": "a.txt", "destination": "b.txt"})]
        r2 = parse_direct("tasi x -> y")
        assert r2 == [("move_path", {"source": "x", "destination": "y"})]

    def test_move_quoted_paths_with_spaces(self):
        src = r"C:\Program Files\a.txt"
        dst = r"D:\yedek\b.txt"
        r = parse_direct(f'tasi "{src}" "{dst}"')
        assert r == [("move_path", {"source": src, "destination": dst})]

    def test_write_file(self):
        r = parse_direct("yaz merhaba into test.txt")
        assert r == [("write_file", {"path": "test.txt", "content": "merhaba"})]

    def test_web_fetch_url(self):
        r = parse_direct("fetch https://example.com")
        assert r == [("web_fetch", {"url": "https://example.com"})]

    def test_recursive_hint_in_listele(self):
        r = parse_direct("listele pas recursive")
        assert r is not None
        assert r[0][0] == "list_dir"
        assert r[0][1].get("recursive") is True
        assert "PAS" in r[0][1]["path"]
        assert "recursive" not in r[0][1]["path"].lower()

    def test_screen_and_windows(self):
        assert parse_direct("ekrani anlat") == [("screen_describe", {})]
        assert parse_direct("ekrani oku") == [("screen_read_text", {})]
        assert parse_direct("ekran goruntusu al") == [("screen_capture", {})]
        assert parse_direct("pencereleri listele") == [("list_windows", {})]
        assert parse_direct("listele pencereler") == [("list_windows", {})]
        assert parse_direct("one getir Chrome") == [("activate_window", {"title": "Chrome"})]
        assert parse_direct("tikla Kaydet") == [("click_text", {"text": "Kaydet"})]
        assert parse_direct("ekranda bul Tamam") == [("find_on_screen", {"text": "Tamam"})]

    def test_index_and_watch(self):
        r = parse_direct("belgelerde ara fatura")
        assert r == [("search_documents", {"query": "fatura"})]
        r = parse_direct("indeks durumu")
        assert r == [("index_status", {})]
        r = parse_direct("izleyiciler")
        assert r == [("list_watches", {})]
        r = parse_direct("izle pano icin belgelerde ara {text}")
        assert r == [("watch_clipboard", {"instruction": "belgelerde ara {text}"})]
        r = parse_direct("panoyu izle icin ozetle {text}")
        assert r == [("watch_clipboard", {"instruction": "ozetle {text}"})]
        r = parse_direct("izle pas icin isle {path}")
        assert r is not None
        assert r[0][0] == "watch_folder"
        assert "PAS" in r[0][1]["path"]
        assert r[0][1]["instruction"] == "isle {path}"
        r = parse_direct("indeksle pas")
        assert r is not None
        assert r[0][0] == "index_documents"
        assert "PAS" in r[0][1]["path"]

    def test_notify_and_startup(self):
        assert parse_direct("bildirim goster Gorev bitti") == [
            ("notify", {"message": "Gorev bitti"})
        ]
        assert parse_direct("baslangica ekle") == [("enable_startup", {"mode": "ui"})]
        assert parse_direct("baslangica ekle daemon") == [("enable_startup", {"mode": "daemon"})]
        assert parse_direct("baslangictan kaldir") == [("disable_startup", {})]
        assert parse_direct("baslangic durumu") == [("startup_status", {})]

    def test_clipboard_history_cmds(self):
        assert parse_direct("pano gecmisi") == [("clipboard_history", {})]
        assert parse_direct("pano 2") == [("clipboard_restore", {"index": 2})]
        assert parse_direct("pano gecmisini sil") == [("clipboard_clear_history", {})]
        assert parse_direct("pano") == [("clipboard_read", {})]

    def test_recursive_hint_in_klasorundeki(self):
        r = parse_direct("pas klasorundeki dosyalari alt klasorler dahil listele")
        assert r is not None
        assert r[0][0] == "list_dir"
        assert r[0][1].get("recursive") is True
        assert "PAS" in r[0][1]["path"]


def test_parse_followup_ordinal_and_copy():
    items = [
        {"name": "a.txt", "path": r"C:\t\a.txt", "is_dir": False},
        {"name": "b.txt", "path": r"C:\t\b.txt", "is_dir": False},
    ]
    last = r"C:\t"
    assert parse_followup("ikinciyi ac", items, last) == [
        ("open_app", {"target": r"C:\t\b.txt"}),
    ]
    assert parse_followup("1. ac", items, last) == [("open_app", {"target": r"C:\t\a.txt"})]
    assert parse_followup("bunu ac", items, last) == [("open_app", {"target": last})]
    assert parse_followup("rapor ac", items, last) is None
    assert parse_followup("b ac", items, last) == [("open_app", {"target": r"C:\t\b.txt"})]
    copy = parse_followup("bunu masaustune kopyala", items, r"C:\t\a.txt")
    assert copy is not None
    assert copy[0][0] == "copy_path"
    assert copy[0][1]["source"] == r"C:\t\a.txt"
    dest = copy[0][1]["destination"]
    assert "Desktop" in dest or "masaustu" in dest.lower()
    assert parse_followup("ikinciyi oku", items, last) == [
        ("read_file", {"path": r"C:\t\b.txt"}),
    ]
    assert parse_followup("ikinciyi sil", items, last) == [
        ("delete_path", {"path": r"C:\t\b.txt"}),
    ]
    moved = parse_followup("masaustune tasi", items, r"C:\t\a.txt")
    assert moved is not None
    assert moved[0][0] == "move_path"
    assert parse_followup("bunu sil", items, last) is None
    assert parse_followup("bunu zipla", items, r"C:\t\a.txt") == [
        ("zip_path", {"path": r"C:\t\a.txt"}),
    ]
    assert parse_followup("ikinciyi cikar", items, last) == [
        ("unzip_path", {"path": r"C:\t\b.txt"}),
    ]
    assert parse_followup("bunu rapor yap", items, r"C:\t\a.txt") == [
        ("rename_path", {"path": r"C:\t\a.txt", "new_name": "rapor"}),
    ]
    assert parse_followup("ikinciyi yeni.txt yap", items, last) == [
        ("rename_path", {"path": r"C:\t\b.txt", "new_name": "yeni.txt"}),
    ]
    assert parse_followup("bunu rapor yap", items, last) is None
    assert parse_followup("bunu kopyala", items, r"C:\t\a.txt") == [
        ("duplicate_path", {"path": r"C:\t\a.txt"}),
    ]
    assert parse_followup("ikinciyi kopyala", items, last) == [
        ("duplicate_path", {"path": r"C:\t\b.txt"}),
    ]
    assert parse_followup("bunu kopyala", items, last) is None
    assert parse_followup("ikinciyi yerini ac", items, last) == [
        ("reveal_in_explorer", {"path": r"C:\t\b.txt"}),
    ]
    assert parse_followup("yolunu kopyala", items, r"C:\t\a.txt") == [
        ("copy_path_clipboard", {"path": r"C:\t\a.txt"}),
    ]
    assert parse_followup("bunu notepad ile ac", items, r"C:\t\a.txt") == [
        ("open_with", {"path": r"C:\t\a.txt", "app": "notepad"}),
    ]
    assert parse_followup("ikinciyi yazdir", items, last) == [
        ("print_path", {"path": r"C:\t\b.txt"}),
    ]
    assert parse_followup("ikinciyi ozellikleri", items, last) == [
        ("file_info", {"path": r"C:\t\b.txt"}),
    ]
    assert parse_followup("bunu kisayol", items, r"C:\t\a.txt") == [
        ("create_shortcut", {"path": r"C:\t\a.txt", "destination": ""}),
    ]
    sc = parse_followup("bunu masaustune kisayol", items, r"C:\t\a.txt")
    assert sc is not None
    assert sc[0][0] == "create_shortcut"
    assert sc[0][1]["path"] == r"C:\t\a.txt"
    assert parse_followup("bunu panoya kopyala", items, r"C:\t\a.txt") == [
        ("copy_text_clipboard", {"path": r"C:\t\a.txt"}),
    ]
    assert parse_followup("ikinciyi icerigini kopyala", items, last) == [
        ("copy_text_clipboard", {"path": r"C:\t\b.txt"}),
    ]
    assert parse_followup("bunu panoya kopyala", items, last) is None


def test_clock_prefix_stripped():
    from agent.fallback import is_why_last_failed, strip_clock_prefix
    from agent.schedule_parser import parse_schedule_instruction
    from datetime import datetime

    assert strip_clock_prefix("13:15 te  Google Chrome aç") == "Google Chrome aç"
    now = datetime(2026, 9, 15, 13, 10, 0)
    r = parse_schedule_instruction("13:35 de google chrome aç", now=now)
    assert r is not None
    assert r["schedule_type"] == "once"
    assert "chrome" in r["instruction"].lower()
    assert is_why_last_failed("neden açılmadı")
    assert is_why_last_failed("neden acilmadi")
    assert not is_why_last_failed("neden zimmetli degil")
