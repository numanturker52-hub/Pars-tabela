import json

from agent.summarize import clean_llm_answer, summarize_tool_outputs


def test_summarize_error_line():
    text = summarize_tool_outputs("x", [{"ok": False, "error": "boom"}])
    assert "Hata" in text
    assert "boom" in text


def test_summarize_list_dir():
    text = summarize_tool_outputs(
        "listele",
        [
            {
                "ok": True,
                "path": r"E:\PAS",
                "items": [
                    {"name": "a", "is_dir": True},
                    {"name": "b.txt", "is_dir": False, "size": 12},
                ],
            }
        ],
    )
    assert "1 klasor" in text
    assert "1 dosya" in text


def test_clean_unknown_tool_json():
    raw = json.dumps({"name": "not_a_real_tool", "parameters": {}})
    out = clean_llm_answer(raw)
    assert "arac bulunamadi" in out


def test_clean_invalid_json_passthrough():
    raw = '{"name": "x", "parameters":'
    assert clean_llm_answer(raw) == raw


def test_clean_strips_cjk_noise():
    raw = 'Dil modeli "tr" olarak 選擇 olmuş gibi görünüyorsun.'
    out = clean_llm_answer(raw)
    assert "選擇" not in out
    assert "görünüyorsun" in out


def test_summarize_stdout_system_info():
    payload = json.dumps(
        {
            "Caption": "Windows 10",
            "Version": "10.0",
            "FreePhysicalMemory": 2048,
            "TotalVisibleMemorySize": 4096,
        }
    )
    text = summarize_tool_outputs("bilgi", [{"ok": True, "stdout": payload}])
    assert "Sistem bilgisi" in text
    assert "Windows 10" in text


def test_summarize_plain_stdout():
    text = summarize_tool_outputs("cmd", [{"ok": True, "stdout": "hello-out"}])
    assert "hello-out" in text


def test_summarize_task_matches_web_and_path():
    text = summarize_tool_outputs(
        "mix",
        [
            {"ok": True, "task_id": 7, "next_run_at": "2026-01-01 10:00:00"},
            {"ok": True, "matches": ["a.py", "b.py"]},
            {
                "ok": True,
                "query": "python",
                "results": [{"title": "Py", "url": "https://example.com", "snippet": "lang"}],
                "details": [{"title": "Docs", "page_excerpt": "excerpt-here"}],
            },
            {"ok": True, "url": "https://example.com/x", "content": "page-body"},
            {"ok": True, "tasks": [], "count": 2},
            {"ok": True, "path": r"D:\out.txt"},
            {"ok": True, "note": "diger"},
        ],
    )
    assert "Gorev #7" in text
    assert "2 eslesme" in text
    assert "Internet aramasi" in text
    assert "excerpt-here" in text
    assert "Sayfa:" in text
    assert "2 zamanlanmis gorev" in text
    assert "Tamam: D:\\out.txt" in text


def test_summarize_empty_success():
    text = summarize_tool_outputs("x", [{"ok": True}])
    assert "diger" in text or "ok" in text or "Islem tamam" in text or "{" in text


def test_summarize_truncates_long_listing():
    items = [{"name": f"f{i}.txt", "is_dir": False, "size": 2_000_000} for i in range(45)]
    text = summarize_tool_outputs("liste", [{"ok": True, "path": r"D:\x", "items": items}])
    assert "oge daha" in text
    assert "MB" in text


def test_summarize_screen_windows_index_watch():
    text = summarize_tool_outputs(
        "mix",
        [
            {"ok": True, "description": "Tarayici acik", "path": r"C:\tmp\a.png"},
            {"ok": True, "text": "Merhaba"},
            {
                "ok": True,
                "count": 1,
                "windows": [{"title": "Notepad"}],
            },
            {
                "ok": True,
                "count": 1,
                "watches": [{"id": 2, "enabled": 1, "path": r"C:\izle"}],
            },
            {"ok": True, "watch_id": 9, "path": r"C:\izle", "events": "created"},
            {"ok": True, "indexed_files": 3, "chunks": 12, "skipped": 1},
            {"ok": True, "files": 3, "chunks": 12},
            {
                "ok": True,
                "query": "fatura",
                "count": 1,
                "results": [{"path": r"C:\a.txt", "score": 0.9, "snippet": "odeme"}],
            },
        ],
    )
    assert "Tarayici acik" in text
    assert "Merhaba" in text
    assert "Notepad" in text
    assert "Izleyici #9" in text
    assert "Indekslendi" in text
    assert "Belge aramasi" in text
    assert "odeme" in text


def test_summarize_click_and_find():
    text = summarize_tool_outputs(
        "tikla",
        [
            {"ok": True, "clicked": "Kaydet", "x": 10, "y": 20},
            {
                "ok": True,
                "query": "Tamam",
                "matches": [{"text": "Tamam", "x": 1, "y": 2}],
            },
        ],
    )
    assert "Tiklandi" in text
    assert "Ekranda" in text


def test_summarize_notify_and_startup():
    text = summarize_tool_outputs(
        "bildirim",
        [
            {"ok": True, "title": "PC Agent", "message": "bitti"},
            {"ok": True, "enabled": True, "mode": "ui", "path": r"C:\Startup\PC-Agent.cmd"},
            {"ok": True, "removed": True, "path": r"C:\Startup\PC-Agent.cmd"},
        ],
    )
    assert "Bildirim:" in text
    assert "Windows acilisinda acik" in text
    assert "Baslangictan kaldirildi" in text


def test_summarize_clipboard_history():
    text = summarize_tool_outputs(
        "pano",
        [
            {
                "ok": True,
                "count": 1,
                "clips": [{"index": 1, "text": "kopya metin"}],
            },
            {"ok": True, "restored": True, "index": 1, "text": "kopya metin"},
            {"ok": True, "cleared_clips": 3},
        ],
    )
    assert "pano kaydi" in text.lower() or "1 pano" in text
    assert "Panoya alindi" in text
    assert "temizlendi" in text


def test_summarize_window_and_opened():
    text = summarize_tool_outputs(
        "kapat",
        [
            {"ok": True, "action": "close", "title": "chrome"},
            {"ok": True, "opened": r"C:\Users\x\Downloads\a.pdf"},
        ],
    )
    assert "Pencere close" in text
    assert "Acildi" in text


def test_summarize_locked():
    text = summarize_tool_outputs("kilitle", [{"ok": True, "locked": True}])
    assert "kilit" in text.lower()


def test_summarize_deleted_and_recycle():
    text = summarize_tool_outputs(
        "sil",
        [
            {"ok": True, "deleted": r"C:\t\a.txt", "trashed": True},
            {"ok": True, "emptied": True},
        ],
    )
    assert "Silindi" in text
    assert "geri donusum" in text.lower() or "donusum" in text.lower()
    assert "bosaltildi" in text.lower()


def test_summarize_zip_battery_minimize():
    text = summarize_tool_outputs(
        "zipla",
        [
            {"ok": True, "zipped": True, "archive": r"C:\t\a.zip", "path": r"C:\t\a"},
            {"ok": True, "unzipped": True, "destination": r"C:\t\out"},
            {"ok": True, "minimized": 4},
            {"ok": True, "present": False, "percent": None},
            {"ok": True, "present": True, "percent": 81},
        ],
    )
    assert "Zip" in text
    assert "Acildi" in text
    assert "4 pencere" in text
    assert "Pil yok" in text
    assert "Pil %81" in text


def test_summarize_volume_wifi_rename():
    text = summarize_tool_outputs(
        "ses",
        [
            {"ok": True, "volume": "mute"},
            {"ok": True, "volume": "up", "steps": 5},
            {
                "ok": True,
                "connected": True,
                "adapters": [{"name": "Wi-Fi", "status": "Up", "speed": "866 Mbps"}],
            },
            {"ok": True, "renamed": True, "destination": r"C:\t\yeni.txt"},
        ],
    )
    assert "sessiz" in text
    assert "yükseltildi" in text
    heard = summarize_tool_outputs("ses", [{"ok": True, "volume": "mute", "read": True}])
    assert heard == "Ses durumu: sessiz"
    assert "Wi-Fi" in text
    assert "yeni.txt" in text


def test_summarize_media_brightness():
    text = summarize_tool_outputs(
        "sarki",
        [
            {"ok": True, "media": "next"},
            {"ok": True, "brightness": 40},
            {"ok": True, "keys": "ctrl+p"},
        ],
    )
    assert "sonraki" in text.lower() or "parça" in text.lower()
    assert "40" in text
    assert "Parlaklık:" not in text
    assert "Yazdır" in text
    shown = summarize_tool_outputs("parlak", [{"ok": True, "brightness": 70, "read": True}])
    assert shown == "Parlaklık: %70"


def test_summarize_theme_wifi():
    text = summarize_tool_outputs(
        "tema",
        [
            {"ok": True, "theme": "dark"},
            {"ok": True, "wifi": "disconnect"},
            {"ok": True, "wifi": "connect", "profile": "EvWifi"},
            {"ok": True, "wifi": "off"},
        ],
    )
    assert "koyu" in text.lower()
    assert "durumu" not in text
    assert "kesildi" in text.lower()
    shown = summarize_tool_outputs("tema", [{"ok": True, "theme": "dark", "read": True}])
    assert shown == "Tema durumu: koyu"
    assert "EvWifi" in text
    assert "radyo" in text.lower()


def test_summarize_toggles():
    from agent.summarize import summarize_tool_outputs

    text = summarize_tool_outputs(
        "toggles",
        [
            {"ok": True, "bluetooth": "off"},
            {"ok": True, "nightlight": "on"},
            {"ok": True, "focus": "on"},
            {"ok": True, "privacy": "off", "target": "camera"},
            {"ok": True, "battery_saver": "on"},
            {"ok": True, "nearby_share": "off"},
            {"ok": True, "airplane": "on"},
            {"ok": True, "explorer": "on", "target": "hidden"},
            {"ok": True, "accessibility": "on", "target": "narrator"},
            {"ok": True, "taskbar": "on", "target": "autohide"},
            {"ok": True, "display": "extend"},
            {"ok": True, "playback": "speaker", "device": "Speakers"},
            {"ok": True, "touchpad": "off"},
            {"ok": True, "hotspot": "on"},
            {"ok": True, "powerplan": "high"},
            {"ok": True, "appearance": "off", "target": "transparency"},
            {"ok": True, "notifications": "off"},
            {"ok": True, "idle": "never", "target": "display", "seconds": 0},
            {"ok": True, "gamemode": "on"},
            {"ok": True, "snippingkey": "on"},
            {"ok": True, "storage_sense": "on"},
            {"ok": True, "rotation": "on"},
            {"ok": True, "explorer": "on", "target": "compact"},
            {"ok": True, "taskbar": "off", "target": "taskview"},
            {"ok": True, "metered": "on"},
            {"ok": True, "snap": "off"},
            {"ok": True, "clockseconds": "on"},
            {"ok": True, "touchscreen": "off"},
            {"ok": True, "capture": "off"},
            {"ok": True, "mouseacc": "off"},
            {"ok": True, "accessibility": "on", "target": "filter"},
            {"ok": True, "taskbar": "off", "target": "combine"},
            {"ok": True, "explorer": "on", "target": "checkbox"},
            {"ok": True, "accessibility": "on", "target": "togglekeys"},
            {"ok": True, "accessibility": "off", "target": "mousekeys"},
            {"ok": True, "taskbar": "left", "target": "align"},
            {"ok": True, "appearance": "on", "target": "scrollbar"},
            {"ok": True, "appearance": "off", "target": "shake"},
            {"ok": True, "pointerfx": "on", "target": "vanish"},
            {"ok": True, "pointerfx": "off", "target": "trails"},
            {"ok": True, "appearance": "on", "target": "accent"},
            {"ok": True, "appearance": "off", "target": "peek"},
            {"ok": True, "autoplay": "off"},
            {"ok": True, "mono": "on"},
            {"ok": True, "pointerfx": "off", "target": "inactive"},
            {"ok": True, "appearance": "on", "target": "drag"},
            {"ok": True, "explorer": "on", "target": "launch"},
            {"ok": True, "taskbar": "on", "target": "endtask"},
            {"ok": True, "pointerfx": "on", "target": "clicklock"},
            {"ok": True, "pointerfx": "off", "target": "swap"},
            {"ok": True, "pointerfx": "on", "target": "reverse"},
            {"ok": True, "explorer": "on", "target": "superhidden"},
            {"ok": True, "taskbar": "off", "target": "copilot"},
            {"ok": True, "taskbar": "on", "target": "touchkb"},
            {"ok": True, "appearance": "off", "target": "screensaver"},
            {"ok": True, "pointerfx": "on", "target": "sonar"},
            {"ok": True, "appearance": "on", "target": "cues"},
            {"ok": True, "explorer": "on", "target": "menus"},
            {"ok": True, "taskbar": "on", "target": "pen"},
            {"ok": True, "taskbar": "off", "target": "chat"},
            {"ok": True, "appearance": "on", "target": "beep"},
            {"ok": True, "appearance": "off", "target": "cleartype"},
            {"ok": True, "pointerfx": "on", "target": "hover"},
            {"ok": True, "appearance": "off", "target": "shadow"},
            {"ok": True, "explorer": "on", "target": "row"},
            {"ok": True, "explorer": "on", "target": "confirm"},
            {"ok": True, "accessibility": "on", "target": "numlock"},
            {"ok": True, "explorer": "off", "target": "tips"},
            {"ok": True, "explorer": "on", "target": "separate"},
            {"ok": True, "explorer": "off", "target": "compcolor"},
            {"ok": True, "appearance": "on", "target": "hottrack"},
            {"ok": True, "pointerfx": "off", "target": "cursorshadow"},
            {"ok": True, "explorer": "on", "target": "recent"},
            {"ok": True, "explorer": "on", "target": "frequent"},
            {"ok": True, "explorer": "on", "target": "navexpand"},
            {"ok": True, "explorer": "off", "target": "allfolders"},
            {"ok": True, "explorer": "off", "target": "emptydrives"},
            {"ok": True, "appearance": "off", "target": "menuanim"},
            {"ok": True, "explorer": "on", "target": "iconshadow"},
            {"ok": True, "appearance": "off", "target": "comboanim"},
            {"ok": True, "appearance": "off", "target": "tooltipanim"},
            {"ok": True, "appearance": "off", "target": "selfade"},
            {"ok": True, "appearance": "off", "target": "smoothscroll"},
            {"ok": True, "explorer": "on", "target": "sharewizard"},
            {"ok": True, "taskbar": "off", "target": "tbanim"},
            {"ok": True, "explorer": "off", "target": "alphasel"},
            {"ok": True, "explorer": "on", "target": "thumbs"},
            {"ok": True, "explorer": "off", "target": "overlay"},
            {"ok": True, "appearance": "off", "target": "tooltipfade"},
            {"ok": True, "appearance": "off", "target": "menufade"},
            {"ok": True, "appearance": "on", "target": "flatmenu"},
            {"ok": True, "appearance": "on", "target": "sssecure"},
            {"ok": True, "explorer": "on", "target": "persist"},
            {"ok": True, "accessibility": "on", "target": "showsounds"},
            {"ok": True, "accessibility": "on", "target": "autocorrect"},
            {"ok": True, "accessibility": "off", "target": "predict"},
            {"ok": True, "accessibility": "on", "target": "dblspace"},
            {"ok": True, "appearance": "off", "target": "clientanim"},
            {"ok": True, "enabled": False, "adapters": []},
            {"ok": True, "keys": "win+r"},
        ],
    )
    assert "Bluetooth" in text
    assert "Gece" in text
    record = summarize_tool_outputs("gece", [{"ok": True, "nightlight": "on", "record": True}])
    assert "gamma" not in record.lower()
    assert "açık" in record
    written = summarize_tool_outputs("gece", [{"ok": True, "nightlight": "on"}])
    assert written == "Gece ışığı açıldı"
    warmed = summarize_tool_outputs("gece", [{"ok": True, "nightlight": "on", "gamma": True}])
    assert "gamma" in warmed.lower()
    shown = summarize_tool_outputs("ekran", [{"ok": True, "display": "extend", "read": True}])
    assert "düzeni" in shown
    assert "genişletildi" not in shown
    aligned = summarize_tool_outputs(
        "hizala",
        [{"ok": True, "taskbar": "left", "target": "align", "read": True}],
    )
    assert "hizası" in aligned
    assert "hizalandı" not in aligned
    plan = summarize_tool_outputs("plan", [{"ok": True, "powerplan": "high", "read": True}])
    assert plan == "Güç planı: yüksek"
    idle = summarize_tool_outputs(
        "ekran",
        [{"ok": True, "idle": "never", "target": "display", "seconds": 0, "read": True}],
    )
    assert idle == "Ekran zaman aşımı: kapanmaz"
    assert "Rahatsız" in text or "Rahatsiz" in text
    focus = summarize_tool_outputs("odak", [{"ok": True, "focus": "on", "read": True}])
    assert focus == "Rahatsız etme durumu: açık"
    assert "Kamera" in text
    privacy = summarize_tool_outputs(
        "izin",
        [{"ok": True, "privacy": "off", "target": "camera", "read": True}],
    )
    assert privacy == "Kamera izni durumu: kapalı"
    assert "Pil" in text
    saver = summarize_tool_outputs(
        "tasarruf",
        [{"ok": True, "battery_saver": "on", "read": True}],
    )
    assert saver == "Pil tasarrufu durumu: açık"
    assert "paylaş" in text.lower() or "paylas" in text.lower()
    nearby = summarize_tool_outputs(
        "paylas",
        [{"ok": True, "nearby_share": "on", "read": True}],
    )
    assert nearby == "Yakından paylaş durumu: açık"
    assert "Uçak" in text or "Ucak" in text
    air = summarize_tool_outputs("ucak", [{"ok": True, "airplane": "on", "read": True}])
    assert air == "Uçak modu durumu: açık"
    assert "Gizli" in text
    assert "Anlatıcı" in text or "Anlatici" in text
    assert "Görev" in text or "Gorev" in text
    assert "genişlet" in text.lower() or "genislet" in text.lower()
    assert "Hoparlör" in text or "Hoparlor" in text
    assert "Dokunmatik" in text
    assert "Hotspot" in text
    assert "performans" in text.lower()
    assert "Şeffaflık" in text or "Seffaflik" in text or "şeffaf" in text.lower()
    assert "Bildirim" in text
    assert "kapanmaz" in text
    assert "Oyun" in text
    assert "Print Screen" in text or "Kesme" in text
    assert "Depolama" in text
    assert "Döndürme" in text or "Dondurme" in text
    assert "Kompakt" in text
    assert "düğmesi" in text or "dugmesi" in text
    assert "Kota" in text
    assert "yapıştır" in text.lower() or "yapistir" in text.lower()
    assert "saniye" in text.lower()
    assert "ivme" in text.lower()
    assert "Süzme" in text or "Suzme" in text or "süzme" in text.lower()
    assert "Onay" in text
    assert "Değiştir" in text or "Degistir" in text
    assert "Fare tuş" in text or "Fare tus" in text
    assert "hizalandı" in text or "hizalandi" in text
    assert "Kaydırma" in text or "Kaydirma" in text
    assert "sallama" in text.lower()
    assert "imleç" in text or "imlec" in text.lower()
    assert "izi" in text.lower()
    assert "Başlık" in text or "Baslik" in text
    assert "Peek" in text
    assert "Otomatik" in text
    assert "Mono" in text
    assert "Arka" in text
    assert "Sürükle" in text or "Surukle" in text
    assert "Bu PC" in text
    assert "sonlandır" in text or "sonlandir" in text
    assert "Tıklama" in text or "Tiklama" in text
    assert "Solak" in text
    assert "Doğal" in text or "Dogal" in text
    assert "Sistem dosya" in text
    assert "Copilot" in text
    assert "koruyucu" in text.lower()
    assert "sonar" in text.lower()
    assert "çizgi" in text.lower() or "cizgi" in text.lower()
    assert "menü" in text.lower() or "menu" in text.lower()
    assert "Kalem" in text
    assert "Sohbet" in text
    assert "bip" in text.lower()
    assert "ClearType" in text
    assert "odak" in text.lower()
    assert "gölge" in text.lower() or "golge" in text.lower()
    assert "satır" in text.lower() or "satir" in text.lower()
    assert "Silme" in text
    assert "NumLock" in text
    assert "ipuç" in text.lower() or "ipuc" in text.lower()
    assert "süreç" in text.lower() or "surec" in text.lower()
    assert "Sıkıştır" in text or "Sikistir" in text or "sıkıştır" in text.lower()
    assert "vurgu" in text.lower()
    assert "İmleç gölge" in text or "Imlec golge" in text or "imleç gölge" in text.lower()
    assert "Son dosya" in text
    assert "Sık kullan" in text or "Sik kullan" in text or "sık kullan" in text.lower()
    assert "Açık klasör" in text or "Acik klasor" in text or "açık klasör" in text.lower()
    assert "tüm klasör" in text.lower() or "tum klasor" in text.lower()
    assert "Boş sürü" in text or "Bos suru" in text or "boş sürü" in text.lower()
    assert "Menü anim" in text or "Menu anim" in text or "menü anim" in text.lower()
    assert "Simge gölge" in text or "Simge golge" in text or "simge gölge" in text.lower()
    assert "Açılır kutu" in text or "Acilir kutu" in text or "açılır kutu" in text.lower()
    assert "İpucu anim" in text or "Ipucu anim" in text or "ipucu anim" in text.lower()
    assert "solma" in text.lower()
    assert "Yumuşak kaydır" in text or "Yumusak kaydir" in text or "yumuşak kaydır" in text.lower()
    assert "sihirbaz" in text.lower()
    assert "çubuğu anim" in text.lower() or "cubugu anim" in text.lower()
    assert "saydam seç" in text.lower() or "saydam sec" in text.lower()
    assert "küçük resim" in text.lower() or "kucuk resim" in text.lower()
    assert "Kısayol oku" in text or "Kisayol oku" in text or "kısayol oku" in text.lower()
    assert "İpucu soldur" in text or "Ipucu soldur" in text or "ipucu soldur" in text.lower()
    assert "Menü soldur" in text or "Menu soldur" in text or "menü soldur" in text.lower()
    assert "Düz menü" in text or "Duz menu" in text or "düz menü" in text.lower()
    assert "kilidi" in text.lower()
    assert "geri yükle" in text.lower() or "geri yukle" in text.lower()
    assert "Görsel ses" in text or "Gorsel ses" in text or "görsel ses" in text.lower()
    assert "düzeltme" in text.lower() or "duzeltme" in text.lower()
    assert "öneri" in text.lower() or "oneri" in text.lower()
    assert "boşluk nokta" in text.lower() or "bosluk nokta" in text.lower()
    assert "içi anim" in text.lower() or "ici anim" in text.lower()
    assert "Çalıştır" in text or "Calistir" in text


def test_summarize_duplicate_sleep_reveal():
    text = summarize_tool_outputs(
        "kopyala",
        [
            {"ok": True, "duplicated": True, "destination": r"C:\t\a - kopya.txt"},
            {"ok": True, "revealed": r"C:\t\a.txt"},
            {"ok": True, "copied_path": r"C:\t\a.txt"},
            {"ok": True, "sleeping": True},
            {"ok": True, "hibernating": True},
            {"ok": True, "monitor_off": True},
        ],
    )
    assert "Kopya" in text
    assert "Explorer" in text
    assert "Yol kopyalandi" in text
    assert "Uyku" in text
    assert "Hazırda" in text or "Hazirda" in text
    assert "Ekran" in text


def test_summarize_print_info_image():
    text = summarize_tool_outputs(
        "yazdir",
        [
            {"ok": True, "printed": r"C:\t\a.txt"},
            {
                "ok": True,
                "info": True,
                "size": 2048,
                "modified": "15.09.2026 12:00",
                "is_dir": False,
                "path": r"C:\t\a.txt",
            },
            {"ok": True, "saved_image": True, "path": r"C:\t\pano.png"},
            {"ok": True, "opened": r"C:\t\a.txt", "app": "notepad.exe"},
        ],
    )
    assert "Yazdirildi" in text
    assert "KB" in text
    assert "pano.png" in text
    assert "notepad" in text


def test_summarize_shortcut_temp():
    text = summarize_tool_outputs(
        "kisayol",
        [
            {"ok": True, "created_shortcut": True, "shortcut": r"C:\t\a.url"},
            {"ok": True, "emptied_temp": True, "count": 3, "skipped": 1},
        ],
    )
    assert "Kisayol" in text
    assert "Temp" in text
    assert "3" in text


def test_summarize_disk_copy_text():
    text = summarize_tool_outputs(
        "disk",
        [
            {"ok": True, "disk": True, "free": 10 * 1024**3, "total": 100 * 1024**3},
            {
                "ok": True,
                "copied_text": True,
                "path": r"C:\t\a.txt",
                "chars": 12,
            },
        ],
    )
    assert "GB bos" in text
    assert "Panoya alindi" in text
    assert "12" in text


def test_summarize_shutdown():
    text = summarize_tool_outputs(
        "kapat",
        [
            {"ok": True, "shutting_down": True, "delay": 60},
            {"ok": True, "restarting": True, "delay": 60},
            {"ok": True, "shutdown_aborted": True},
        ],
    )
    assert "Kapatma" in text
    assert "Yeniden" in text
    assert "iptal" in text.lower()


def test_summarize_press_keys():
    text = summarize_tool_outputs(
        "masaustunu goster",
        [
            {"ok": True, "keys": "win+d"},
            {"ok": True, "keys": "ctrl+y"},
            {"ok": True, "keys": "win+left"},
            {"ok": True, "keys": "alt+f4"},
            {"ok": True, "keys": "win+shift+s"},
            {"ok": True, "keys": "ctrl+tab"},
            {"ok": True, "keys": "alt+up"},
            {"ok": True, "keys": "f2"},
            {"ok": True, "keys": "ctrl+shift+w"},
            {"ok": True, "keys": "ctrl+f5"},
            {"ok": True, "keys": "win+w"},
            {"ok": True, "keys": "alt+home"},
            {"ok": True, "keys": "ctrl+shift+s"},
            {"ok": True, "keys": "win+g"},
            {"ok": True, "keys": "delete"},
            {"ok": True, "keys": "ctrl+e"},
        ],
    )
    assert "Masaüstü" in text
    assert "Yinelendi" in text
    assert "Sola" in text
    assert "kapatıldı" in text.lower() or "Kapat" in text
    assert "Kesit" in text
    assert "sekme" in text.lower()
    assert "Üst" in text or "ust" in text.lower()
    assert "Adlandır" in text or "adland" in text.lower()
    assert "Zorla" in text
    assert "Widget" in text
    assert "Ana sayfa" in text
    assert "Farklı" in text or "farkli" in text.lower()
    assert "Oyun" in text
    assert "Silindi" in text
    assert "Ortalandı" in text or "ortal" in text.lower()


def test_summarize_start_search():
    text = summarize_tool_outputs(
        "windows ara",
        [{"ok": True, "searched": "spotify"}],
    )
    assert "spotify" in text
    assert "Başlat" in text


def test_summarize_remaining_reads():
    samples = [
        ({"explorer": "on", "target": "hidden"}, "Gizli dosyalar durumu: açık"),
        ({"accessibility": "off", "target": "narrator"}, "Anlatıcı durumu: kapalı"),
        ({"taskbar": "on", "target": "widgets"}, "Widget düğmesi durumu: açık"),
        ({"touchpad": "off"}, "Dokunmatik pad durumu: kapalı"),
        ({"hotspot": "on"}, "Hotspot durumu: açık"),
        ({"appearance": "on", "target": "transparency"}, "Şeffaflık durumu: açık"),
        ({"notifications": "off"}, "Bildirimler durumu: kapalı"),
        ({"gamemode": "on"}, "Oyun modu durumu: açık"),
        ({"snippingkey": "on"}, "Print Screen kesme durumu: açık"),
        ({"storage_sense": "off"}, "Depolama algısı durumu: kapalı"),
        ({"rotation": "on"}, "Döndürme kilidi durumu: açık"),
        ({"metered": "off"}, "Kota Wi-Fi durumu: kapalı"),
        ({"snap": "on"}, "Pencere yapıştırma durumu: açık"),
        ({"clockseconds": "on"}, "Saat saniyesi durumu: açık"),
        ({"touchscreen": "off"}, "Dokunmatik ekran durumu: kapalı"),
        ({"capture": "on"}, "Oyun kaydı durumu: açık"),
        ({"mouseacc": "off"}, "Fare ivmesi durumu: kapalı"),
        ({"pointerfx": "on", "target": "vanish"}, "Yazarken imleç durumu: açık"),
        ({"autoplay": "off"}, "Otomatik oynatma durumu: kapalı"),
        ({"mono": "on"}, "Mono ses durumu: açık"),
    ]
    for row, expected in samples:
        text = summarize_tool_outputs("oku", [{"ok": True, "read": True, **row}])
        assert text == expected
    written = summarize_tool_outputs(
        "yaz",
        [{"ok": True, "explorer": "on", "target": "hidden"}],
    )
    assert written == "Gizli dosyalar açık"
