"""Arayüz ve durum için Tk bağımsız yardımcılar (test edilebilir)."""

from __future__ import annotations


def truncate_text(text: str, max_len: int = 55) -> str:
    text = text or ""
    if len(text) <= max_len:
        return text
    return text[:max_len] + "..."


def task_status_label(enabled: bool) -> str:
    return "Aktif" if enabled else "Pasif"


def task_toggle_label(enabled: bool) -> str:
    return "Pasif yap" if enabled else "Aktif yap"


def format_task_schedule_line(task: dict) -> str:
    next_run = task.get("next_run_at") or "—"
    return f"{task.get('schedule_type', '')} {task.get('schedule_value', '')}\nSonraki: {next_run}"


def format_task_card(task: dict, instruction_max: int = 55) -> dict[str, str | int | bool]:
    """Görev kartı için düz metin alanları."""
    enabled = bool(task.get("enabled"))
    return {
        "id": int(task["id"]),
        "enabled": enabled,
        "status": task_status_label(enabled),
        "toggle": task_toggle_label(enabled),
        "instruction": truncate_text(str(task.get("instruction") or ""), instruction_max),
        "schedule_line": format_task_schedule_line(task),
        "delete_confirm": f"Görev #{int(task['id'])} silinsin mi?",
    }


def schedule_created_hint(cfg: dict) -> str:
    if cfg.get("scheduler_in_ui"):
        base = "  (Arayüz açıkken zamanlayıcı otomatik çalışır; ayrı servis: pc-agent --daemon)"
    else:
        base = "  (Zamanlayıcı için: pc-agent --daemon)"
    if cfg.get("wake_pc_for_tasks", True):
        base += (
            "\n  (Uyku/hazirda: Windows PC'yi uyandirir. "
            "Tam kapaliyken yazilim acamaz; acilinca kacirilan gorev calisir.)"
        )
    return base


def format_watch_card(watch: dict, instruction_max: int = 45) -> dict[str, str | int | bool]:
    """Klasor izleyici karti icin duz metin alanlari."""
    enabled = bool(watch.get("enabled"))
    return {
        "id": int(watch["id"]),
        "enabled": enabled,
        "status": task_status_label(enabled),
        "toggle": task_toggle_label(enabled),
        "path": truncate_text(str(watch.get("path") or ""), 40),
        "instruction": truncate_text(str(watch.get("instruction") or ""), instruction_max),
        "detail": f"{watch.get('events', '')} | {watch.get('patterns', '')}",
        "delete_confirm": f"İzleyici #{int(watch['id'])} silinsin mi?",
    }


def format_audit_line(entry: dict) -> str:
    """Denetim kaydini tek satirlik ozet metne cevirir."""
    ts = str(entry.get("ts", ""))[-8:]
    tool = entry.get("tool", "?")
    ok = entry.get("ok")
    mark = "OK" if ok is True else ("HATA" if ok is False else "—")
    dur = entry.get("duration_ms")
    dur_s = f" {dur}ms" if isinstance(dur, int) else ""
    src = entry.get("source", "")
    src_s = f" [{src}]" if src and src != "manual" else ""
    err = entry.get("error_code")
    err_s = f" ({err})" if err else ""
    return f"{ts} {tool} {mark}{dur_s}{src_s}{err_s}"


def index_status_line(status: dict) -> str:
    if not status or not status.get("ok"):
        return "İndeks: —"
    return f"İndeks: {status.get('files', 0)} dosya / {status.get('chunks', 0)} parça"


def system_panel_snapshot(
    watches: list[dict],
    audit_entries: list[dict],
    index_status: dict,
) -> dict[str, object]:
    """Sistem paneli icin duz metin ozeti (Tk bagimsiz)."""
    newest_first = list(reversed(audit_entries or []))
    return {
        "index_line": index_status_line(index_status),
        "watch_count": len(watches or []),
        "watch_cards": [format_watch_card(w) for w in (watches or [])],
        "audit_count": len(audit_entries or []),
        "audit_lines": [format_audit_line(e) for e in newest_first],
        "empty_watches": "Henüz klasör izleyici yok.\nÖrnek: watch_folder ile bir klasör izle.",
        "empty_audit": "Henüz denetim kaydı yok.",
    }


TOOL_PROGRESS: dict[str, str] = {
    "web_research": "Arama yapılıyor",
    "web_search": "Arama yapılıyor",
    "web_fetch": "Sayfa okunuyor",
    "open_app": "Açılıyor",
    "start_menu_search": "Başlat aranıyor",
    "list_dir": "Klasör listeleniyor",
    "read_file": "Dosya okunuyor",
    "search_files": "Dosya aranıyor",
    "screen_describe": "Ekran inceleniyor",
    "screen_read_text": "Ekran okunuyor",
    "screen_capture": "Ekran görüntüsü alınıyor",
    "list_windows": "Pencereler listeleniyor",
    "clipboard_read": "Pano okunuyor",
    "read_selection": "Seçim okunuyor",
    "clipboard_history": "Pano geçmişi",
    "clipboard_restore": "Pano geri yükleniyor",
    "notify": "Bildirim",
    "remind": "Hatırlatma kuruluyor",
    "click_text": "Tıklanıyor",
    "find_on_screen": "Ekranda aranıyor",
    "activate_window": "Pencere öne getiriliyor",
    "window_action": "Pencere",
    "lock_workstation": "Oturum kilitleniyor",
    "empty_recycle_bin": "Geri dönüşüm boşaltılıyor",
    "zip_path": "Zipleniyor",
    "unzip_path": "Zip açılıyor",
    "minimize_all_windows": "Pencereler küçültülüyor",
    "battery_status": "Pil durumu",
    "volume_control": "Ses",
    "media_control": "Medya",
    "brightness_control": "Parlaklık",
    "theme_control": "Tema",
    "wifi_status": "Wi-Fi",
    "wifi_control": "Wi-Fi",
    "bluetooth_control": "Bluetooth",
    "nightlight_control": "Gece ışığı",
    "focus_control": "Rahatsız etme",
    "privacy_control": "Gizlilik izni",
    "battery_saver_control": "Pil tasarrufu",
    "nearby_share_control": "Yakından paylaş",
    "airplane_control": "Uçak modu",
    "explorer_control": "Gezgin görünürlük",
    "accessibility_control": "Erişilebilirlik",
    "taskbar_control": "Görev çubuğu",
    "display_control": "Ekran düzeni",
    "playback_control": "Ses çıkışı",
    "touchpad_control": "Dokunmatik pad",
    "hotspot_control": "Mobil hotspot",
    "powerplan_control": "Güç planı",
    "appearance_control": "Görünüm",
    "notification_control": "Bildirimler",
    "idle_control": "Zaman aşımı",
    "gamemode_control": "Oyun modu",
    "snippingkey_control": "Print Screen",
    "storage_sense_control": "Depolama algısı",
    "rotation_control": "Döndürme kilidi",
    "metered_control": "Kota Wi-Fi",
    "snap_control": "Pencere yapıştırma",
    "clockseconds_control": "Saat saniyesi",
    "touchscreen_control": "Dokunmatik ekran",
    "capture_control": "Oyun kaydı",
    "mouseacc_control": "Fare ivmesi",
    "pointerfx_control": "İmleç",
    "autoplay_control": "Otomatik oynatma",
    "mono_control": "Mono ses",
    "rename_path": "Yeniden adlandırılıyor",
    "duplicate_path": "Kopya oluşturuluyor",
    "reveal_in_explorer": "Klasörde gösteriliyor",
    "copy_path_clipboard": "Yol kopyalanıyor",
    "sleep_workstation": "Uykuya alınıyor",
    "hibernate_workstation": "Hazırda bekletiliyor",
    "monitor_off": "Ekran kapatılıyor",
    "shutdown_workstation": "Bilgisayar kapatılıyor",
    "restart_workstation": "Yeniden başlatılıyor",
    "abort_shutdown": "Kapatma iptal",
    "open_with": "Programla açılıyor",
    "print_path": "Yazdırılıyor",
    "file_info": "Dosya bilgisi",
    "save_clipboard_image": "Pano resmi kaydediliyor",
    "create_shortcut": "Kısayol oluşturuluyor",
    "empty_temp": "Geçici klasör temizleniyor",
    "disk_usage": "Disk alanı",
    "copy_text_clipboard": "İçerik panoya kopyalanıyor",
    "index_documents": "İndeksleniyor",
    "search_documents": "Belgelerde aranıyor",
}

TOOL_DID: dict[str, str] = {
    "web_research": "internet araması",
    "web_search": "internet araması",
    "web_fetch": "sayfa okuma",
    "open_app": "açma",
    "start_menu_search": "Başlat arama",
    "list_dir": "klasör listeleme",
    "read_file": "dosya okuma",
    "search_files": "dosya arama",
    "screen_describe": "ekran inceleme",
    "screen_read_text": "ekran okuma",
    "screen_capture": "ekran görüntüsü",
    "list_windows": "pencere listesi",
    "clipboard_read": "pano okuma",
    "read_selection": "seçim okuma",
    "clipboard_history": "pano geçmişi",
    "clipboard_restore": "pano geri yükleme",
    "notify": "bildirim",
    "remind": "hatırlatma",
    "click_text": "tıklama",
    "find_on_screen": "ekranda arama",
    "activate_window": "pencere odaklama",
    "window_action": "pencere",
    "lock_workstation": "oturum kilitleme",
    "empty_recycle_bin": "geri dönüşüm boşaltma",
    "zip_path": "zip",
    "unzip_path": "zip açma",
    "minimize_all_windows": "pencereleri küçültme",
    "battery_status": "pil durumu",
    "volume_control": "ses",
    "media_control": "medya",
    "brightness_control": "parlaklık",
    "theme_control": "tema",
    "wifi_status": "Wi-Fi",
    "wifi_control": "Wi-Fi",
    "bluetooth_control": "Bluetooth",
    "nightlight_control": "gece ışığı",
    "focus_control": "rahatsız etme",
    "privacy_control": "gizlilik izni",
    "battery_saver_control": "pil tasarrufu",
    "nearby_share_control": "yakından paylaş",
    "airplane_control": "uçak modu",
    "explorer_control": "gezgin görünürlük",
    "accessibility_control": "erişilebilirlik",
    "taskbar_control": "görev çubuğu",
    "display_control": "ekran düzeni",
    "playback_control": "ses çıkışı",
    "touchpad_control": "dokunmatik pad",
    "hotspot_control": "mobil hotspot",
    "powerplan_control": "güç planı",
    "appearance_control": "görünüm",
    "notification_control": "bildirimler",
    "idle_control": "zaman aşımı",
    "gamemode_control": "oyun modu",
    "snippingkey_control": "print screen",
    "storage_sense_control": "depolama algısı",
    "rotation_control": "döndürme kilidi",
    "metered_control": "kota Wi-Fi",
    "snap_control": "pencere yapıştırma",
    "clockseconds_control": "saat saniyesi",
    "touchscreen_control": "dokunmatik ekran",
    "capture_control": "oyun kaydı",
    "mouseacc_control": "fare ivmesi",
    "pointerfx_control": "imleç",
    "autoplay_control": "otomatik oynatma",
    "mono_control": "mono ses",
    "rename_path": "yeniden adlandırma",
    "duplicate_path": "kopya",
    "reveal_in_explorer": "klasörde gösterme",
    "copy_path_clipboard": "yol kopyalama",
    "sleep_workstation": "uyku",
    "hibernate_workstation": "hazırda bekle",
    "monitor_off": "ekran kapatma",
    "shutdown_workstation": "kapatma",
    "restart_workstation": "yeniden başlatma",
    "abort_shutdown": "kapatma iptal",
    "open_with": "programla açma",
    "print_path": "yazdırma",
    "file_info": "dosya bilgisi",
    "save_clipboard_image": "pano resmi",
    "create_shortcut": "kısayol",
    "empty_temp": "temp temizleme",
    "disk_usage": "disk alanı",
    "copy_text_clipboard": "içerik kopyalama",
    "index_documents": "indeksleme",
    "search_documents": "belge arama",
}


def _tool_extra(args: dict | None) -> str:
    args = args or {}
    extra = str(
        args.get("query")
        or args.get("target")
        or args.get("path")
        or args.get("message")
        or args.get("text")
        or args.get("title")
        or ""
    ).strip()
    return truncate_text(extra, 40) if extra else ""


def format_tool_progress(name: str, args: dict | None = None) -> str:
    """GUI durum satiri: su anda hangi arac calisiyor."""
    label = TOOL_PROGRESS.get(name, name.replace("_", " "))
    extra = _tool_extra(args)
    if extra:
        return f"{label}: {extra}"
    return f"{label}..."


def action_preamble(
    tools: list[tuple[str, dict]] | None,
    outputs: list[dict] | None = None,
) -> str:
    """Ozet basina 'Yaptim' satiri — basarisizsa yalan soyleme."""
    if not tools:
        return ""
    parts: list[str] = []
    for name, args in tools[:4]:
        label = TOOL_DID.get(name, name.replace("_", " "))
        extra = _tool_extra(args)
        parts.append(f"{label}: {extra}" if extra else label)
    prefix = "Yaptım — "
    if outputs:
        oks = [bool(o.get("ok")) for o in outputs]
        if oks and not any(oks):
            prefix = "Yapılamadı — "
        elif oks and not all(oks):
            prefix = "Kısmen yaptım — "
    return prefix + "; ".join(parts)


def allowed_roots_status_line(cfg: dict) -> str:
    roots = cfg.get("allowed_roots") or []
    if any(str(r).strip() == "*" for r in roots):
        return "allowed_roots: * (tüm yollar serbest)"
    if not roots:
        return 'allowed_roots: boş (güvenli varsayılan kökler) — tüm yollar için ["*"]'
    return f"allowed_roots: {len(roots)} kök tanımlı"
