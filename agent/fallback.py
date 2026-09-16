from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from agent.paths import find_existing_path, latest_file, project_root, resolve_path

_RECURSIVE_HINT_RE = re.compile(
    r"(?i)\b(recursive|rekursif|alt\s+klas(?:o|ö)r(?:ler)?\s+dahil)\b",
)


def _norm(s: str) -> str:
    return s.strip().strip("\"'`")


def _strip_recursive_hint(path: str) -> str:
    """Path argumanina karisan recursive ipuclarini temizler."""
    cleaned = _RECURSIVE_HINT_RE.sub(" ", path)
    return _norm(re.sub(r"\s+", " ", cleaned))


def parse_web_query(instruction: str) -> str | None:
    """Internet arama niyetini yakalar (yazim hatalari dahil: interneete, internete)."""
    t = instruction.strip()
    if not t:
        return None
    m = re.search(
        r"(?i)(?:intern\w*|webde|webden|online)\s+(?:ara|arastir|araştır)\s+(.+)",
        t,
    )
    if m:
        return _norm(m.group(1))
    m = re.search(
        r"(?i)(?:ara|arastir|araştır)\s+(.+?)\s+"
        r"(?:internette|internetten|intern\w*|webde|webden)\b",
        t,
    )
    if m:
        return _norm(m.group(1))
    m = re.search(r"(?i)(?:web ara|google(?:['’]?da)? ara|ara web)\s+(.+)", t)
    if m:
        return _norm(m.group(1))
    return None


_INTENT_STOP = frozenset(
    {"bu", "o", "su", "şu", "ne", "sen", "ben", "bu ne", "o ne", "su ne", "şu ne"}
)


def _folder_alias(word: str) -> str:
    w = word.lower()
    if w.startswith("indirilen") or w.startswith("download"):
        return "indirilenler"
    if "masa" in w or w.startswith("desktop"):
        return "masaustu"
    if w.startswith("belge") or w.startswith("document"):
        return "belgeler"
    if "ekran" in w or w.startswith("screenshot"):
        return "ekran_goruntuleri"
    if w.startswith("resim") or w.startswith("picture") or w.startswith("foto"):
        return "resimler"
    if w.startswith("video"):
        return "videolar"
    if "muzik" in w or "müzik" in w or w.startswith("music"):
        return "muzik"
    if w.startswith("temp") or "gecici" in w or "geçici" in w:
        return "temp"
    if "appdata" in w:
        return "appdata"
    return w


_CONTENT_WORDS = r"(?:dosyalar[iı]?|dosya|icerigin[iı]|içeriğin[iı]|icerigi|içeriği|icerik|içerik)"
_KLASOR_WORD = r"(?:klas(?:o|ö)r\S*)"
_LIST_TAILS = (
    r"(?:listele|sirala|sırala|goster|göster|"
    r"(?:icinde|içinde)\s+ne(?:ler)?\s+var|ne(?:ler)?\s+var)"
)


def parse_show_folder(instruction: str) -> str | None:
    """'X klasoru icerigini goster' / 'X icinde ne var' yolunu ayiklar."""
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    m = re.match(
        rf"(?i)^(?P<path>.+?)\s+(?:{_KLASOR_WORD}\s+)?(?:{_CONTENT_WORDS}\s+)*"
        rf"(?:alt\s+klas(?:o|ö)r(?:ler)?\s+dahil\s+)?{_LIST_TAILS}$",
        t,
    )
    if not m:
        return None
    return _norm(m.group("path"))


def _resolve_show_folder(raw: str) -> str:
    alias = _folder_alias(raw)
    found = find_existing_path([raw, alias])
    if found:
        return found
    return resolve_path(alias)


_LATEST_KINDS: dict[str, set[str]] = {
    "pdf": {".pdf"},
    "resim": {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"},
    "foto": {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"},
    "video": {".mp4", ".mkv", ".avi", ".webm"},
    "excel": {".xlsx", ".xls", ".csv"},
    "word": {".docx", ".doc"},
    "muzik": {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac"},
}

_KIND_RE = r"(müziği|muzigi|pdf|resmi|resim|foto|video|excel|word|dosya|muzik|müzik|sarki|şarkı)"

_KIND_FOLDERS = {
    "resim": "resimler",
    "foto": "resimler",
    "video": "videolar",
    "muzik": "muzik",
}


def _latest_kind(word: str) -> str:
    w = word.lower()
    if w in {"müzik", "muzik", "sarki", "şarkı", "sarkı", "muzigi", "müziği"}:
        return "muzik"
    if w in {"resim", "resmi"}:
        return "resim"
    return w


_WEEKDAYS_TR = (
    "Pazartesi",
    "Salı",
    "Çarşamba",
    "Perşembe",
    "Cuma",
    "Cumartesi",
    "Pazar",
)

_CLOCK_RE = re.compile(
    r"(?i)^(saat\s*kac|saat\s*kaç|saat\s*nedir|saat\s*ne|"
    r"bugun\s+gunlerden?\s+ne|bugün\s+günlerden?\s+ne|"
    r"hangi\s+gundeyiz|hangi\s+gündeyiz|tarih\s+ne|bugunun\s+tarihi|bugünün\s+tarihi)"
    r"\s*$"
)

_CLOSE_STOP = frozenset(
    {
        "dosya",
        "klasor",
        "klasör",
        "pencere",
        "pencereyi",
        "pencerenin",
        "bunu",
        "onu",
        "program",
        "sesi",
        "ses",
        "wifi",
        "ekran",
        "ekrani",
        "ekranı",
        "monitor",
        "monitör",
        "sekme",
        "sekmeyi",
        "sekmenin",
        "bilgisayar",
        "bilgisayari",
        "bilgisayarı",
        "sistemi",
        "pc",
    }
)


def instant_reply(instruction: str) -> str | None:
    """Arac gerektirmeyen kisa cevap (saat/tarih)."""
    t = instruction.strip().rstrip("?.! ")
    if not t or not _CLOCK_RE.match(t):
        return None
    now = datetime.now()
    gun = _WEEKDAYS_TR[now.weekday()]
    return f"{now.strftime('%H:%M')} — {gun}, {now.strftime('%d.%m.%Y')}"


def parse_latest_open(instruction: str) -> list[tuple[str, dict]] | None:
    """son indirdigimi ac / son pdf'i ac — Indirilenler."""
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    kind = ""
    m = re.match(
        r"(?i)^(?:son\s+)?indirdi(?:g|ğ)im[iı]?(?:\s+dosya(?:y[iı])?)?\s*"
        r"(?:ac|aç|open|goster|göster)?$",
        t,
    )
    if not m:
        m = re.match(
            r"(?i)^son\s+indirilen(?:i|ı|ler[iı])?\s*(?:ac|aç|open|goster|göster)?$",
            t,
        )
    if not m:
        m = re.match(
            r"(?i)^(?:indirilenler(?:de|deki)?\s+)?son\s+"
            rf"{_KIND_RE}(?:['’]?(?:yu|yü|yı|yi|n[ıiuü]|[ıiuü]))?\s*"
            r"(?:ac|aç|open|goster|göster)?$",
            t,
        )
        if m:
            kind = m.group(1).lower()
    folder_alias = "indirilenler"
    if not m:
        m = re.match(
            r"(?i)^(?:son\s+)?masa[uü]st[uü](?:ndeki|nde)?(?:\s+dosya(?:s[iı]n[iı]|y[iı])?)?\s*"
            r"(?:ac|aç|open|goster|göster)?$",
            t,
        )
        if m:
            folder_alias = "masaustu"
    if not m:
        m = re.match(
            r"(?i)^masa[uü]st[uü]ndeki\s+son\s+"
            rf"{_KIND_RE}(?:['’]?(?:yu|yü|yı|yi|n[ıiuü]|[ıiuü]))?\s*"
            r"(?:ac|aç|open|goster|göster)?$",
            t,
        )
        if m:
            folder_alias = "masaustu"
            kind = m.group(1).lower()
    if not m:
        m = re.match(
            r"(?i)^son\s+(?:ekran\s*g[oö]r[uü]nt[uü]s[uü](?:n[uü])?|screenshot)\s*"
            r"(?:ac|aç|open|goster|göster)?$",
            t,
        )
        if m:
            folder_alias = "ekran_goruntuleri"
            kind = "resim"
    if not m:
        m = re.match(
            r"(?i)^son\s+belge(?:yi|ler[iı])?(?:\s+dosya(?:s[iı]n[iı]|y[iı])?)?\s*"
            r"(?:ac|aç|open|goster|göster)?$",
            t,
        )
        if m:
            folder_alias = "belgeler"
    if not m:
        m = re.match(
            r"(?i)^belgeler(?:de|deki)?\s+son\s+"
            rf"{_KIND_RE}(?:['’]?(?:yu|yü|yı|yi|n[ıiuü]|[ıiuü]))?\s*"
            r"(?:ac|aç|open|goster|göster)?$",
            t,
        )
        if m:
            folder_alias = "belgeler"
            kind = m.group(1).lower()
    if not m:
        return None
    kind = _latest_kind(kind) if kind else ""
    low_t = t.lower()
    if (
        folder_alias == "indirilenler"
        and kind in _KIND_FOLDERS
        and "indirilen" not in low_t
        and "download" not in low_t
    ):
        folder_alias = _KIND_FOLDERS[kind]
    suffixes = _LATEST_KINDS.get(kind)
    folder = resolve_path(folder_alias)
    path = latest_file(folder, suffixes)
    if path:
        return [("open_app", {"target": path})]
    return [("list_dir", {"path": folder})]


def parse_close_window(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    m = re.match(r"(?i)^kapat\s+(.+)$", t)
    title = _norm(m.group(1)) if m else ""
    if not title:
        m = re.match(r"(?i)^(.+?)\s+(?:penceresini\s+)?(?:kapat|kapa|close)$", t)
        if m:
            title = _norm(m.group(1))
    if not title or title.lower() in _CLOSE_STOP:
        return None
    return [("window_action", {"title": title, "action": "close"})]


def parse_window_cmd(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    if re.match(
        r"(?i)^(?:t[uü]m\s+|b[uü]t[uü]n\s+)?pencereleri\s+(?:kucult|küçült)$",
        t,
    ):
        return [("minimize_all_windows", {})]
    m = re.match(r"(?i)^(?:kucult|küçült)\s+(.+)$", t)
    title = _norm(m.group(1)) if m else ""
    if not title:
        m = re.match(r"(?i)^(.+?)\s+(?:penceresini\s+)?(?:kucult|küçült)$", t)
        if m:
            title = _norm(m.group(1))
    if title and title.lower() not in _CLOSE_STOP and "pencere" not in title.lower():
        return [("window_action", {"title": title, "action": "minimize"})]
    m = re.match(r"(?i)^(?:buyut|büyüt|maximize)\s+(.+)$", t)
    title = _norm(m.group(1)) if m else ""
    if not title:
        m = re.match(
            r"(?i)^(.+?)\s+(?:penceresini\s+)?(?:buyut|büyüt|maximize|ekran[iı]\s+kapla)$",
            t,
        )
        if m:
            title = _norm(m.group(1))
    if title and title.lower() not in _CLOSE_STOP and "pencere" not in title.lower():
        return [("window_action", {"title": title, "action": "maximize"})]
    m = re.match(
        r"(?i)^(?:pencereye\s+ge[cç]|one getir|öne getir|aktif et|odaklan)\s+(.+)$",
        t,
    )
    if m:
        title = _norm(m.group(1))
        if title and title.lower() not in _CLOSE_STOP:
            return [("activate_window", {"title": title})]
    m = re.match(r"(?i)^ge[cç]\s+(.+)$", t)
    if m:
        title = _norm(m.group(1))
        if title and title.lower() not in _CLOSE_STOP:
            return [("activate_window", {"title": title})]
    m = re.match(
        r"(?i)^(.+?)(?:['’][aeıiuü]|['’]?\s+[aeıiuü]|ya|ye)\s+ge[cç]$",
        t,
    )
    if m:
        title = _norm(m.group(1))
        if title and title.lower() not in _CLOSE_STOP and "masa" not in title.lower():
            return [("activate_window", {"title": title})]
    return None


def parse_archive(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    m = re.match(r"(?i)^(?:zip(?:['’]?le)?|zipla|arsivle)\s+(.+)$", t)
    if m:
        return [("zip_path", {"path": _resolve_show_folder(_norm(m.group(1)))})]
    m = re.match(r"(?i)^(.+?)\s+(?:zip(?:['’]?le)?|zipla)$", t)
    if m:
        raw = _norm(m.group(1))
        if raw.lower() in {"bunu", "onu", "sunu", "şunu"}:
            return None
        return [("zip_path", {"path": _resolve_show_folder(raw)})]
    m = re.match(r"(?i)^(?:cikar|çıkar|unzip)\s+(.+)$", t)
    if m:
        return [("unzip_path", {"path": _resolve_show_folder(_norm(m.group(1)))})]
    m = re.match(r"(?i)^(.+\.zip)\s+(?:cikar|çıkar|unzip)$", t)
    if m:
        return [("unzip_path", {"path": _resolve_show_folder(_norm(m.group(1)))})]
    return None


def parse_volume(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    if re.match(r"(?i)^(?:sesi?\s+(?:kapat|kes|sustur)|sessize?\s+al|mute)$", t):
        return [("volume_control", {"action": "mute"})]
    if re.match(r"(?i)^(?:sesi?\s+(?:ac|aç)|unmute)$", t):
        return [("volume_control", {"action": "unmute"})]
    if re.match(r"(?i)^(?:ses(?:\s+durumu)?)$", t):
        return [("volume_control", {"action": "get"})]
    if re.match(r"(?i)^(?:sesi?\s+(?:yukselt|yükselt|arttir|artır)|volume\s+up)$", t):
        return [("volume_control", {"action": "up"})]
    if re.match(r"(?i)^(?:sesi?\s+(?:kis|kıs|azalt)|volume\s+down)$", t):
        return [("volume_control", {"action": "down"})]
    return None


_MEDIA_KIND = r"(?:sarki|şarkı|parca|parça|muzik|müzik|track)"


def parse_media(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    if re.match(rf"(?i)^(?:sonraki\s+{_MEDIA_KIND}|media\s+next)$", t):
        return [("media_control", {"action": "next"})]
    if re.match(rf"(?i)^(?:(?:onceki|önceki)\s+{_MEDIA_KIND}|media\s+prev)$", t):
        return [("media_control", {"action": "prev"})]
    if re.match(
        r"(?i)^(?:(?:sarkiyi|şarkıyı|muzigi|müziği|medyayi|medyayı)\s+durdur|"
        r"media\s+stop)$",
        t,
    ):
        return [("media_control", {"action": "stop"})]
    if re.match(
        r"(?i)^(?:(?:sarkiyi|şarkıyı|muzigi|müziği|medyayi|medyayı)\s+oynat|"
        r"media\s+play)$",
        t,
    ):
        return [("media_control", {"action": "play"})]
    return None


def parse_brightness(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    if re.match(
        r"(?i)^(?:parlakl\w*\s+(?:yukselt|yükselt|arttir|artır|ac|aç)|"
        r"brightness\s+up)$",
        t,
    ):
        return [("brightness_control", {"action": "up"})]
    if re.match(
        r"(?i)^(?:parlakl\w*\s+(?:kis|kıs|azalt|dusur|düşür)|brightness\s+down)$",
        t,
    ):
        return [("brightness_control", {"action": "down"})]
    m = re.match(
        r"(?i)^(?:parlakl\w*|brightness)\s*(?:yuzde|yüzde|%)?\s*(\d{1,3})(?:\s*%)?$",
        t,
    )
    if m:
        n = min(100, max(0, int(m.group(1))))
        return [("brightness_control", {"action": "set", "percent": n})]
    if re.match(r"(?i)^(?:parlakl\w*(?:\s+durumu)?|brightness)$", t):
        return [("brightness_control", {"action": "get"})]
    return None


def parse_wifi(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if re.match(
        r"(?i)^(?:wifi|wi-fi|wlan)(?:['’]?y[iı])?\s+"
        r"(?:kes|baglantisini\s+kes|bağlantısını\s+kes|disconnect)$",
        t,
    ):
        return [("wifi_control", {"action": "disconnect"})]
    if re.match(
        r"(?i)^(?:wifi|wi-fi|wlan)(?:['’]?y[iı])?\s+"
        r"(?:kapat|radyosunu\s+kapat|disable)$",
        t,
    ):
        return [("wifi_control", {"action": "off"})]
    if re.match(
        r"(?i)^(?:wifi|wi-fi|wlan)(?:['’]?y[iı])?\s+"
        r"(?:baglan|bağlan|connect)$",
        t,
    ):
        return [("wifi_control", {"action": "connect"})]
    if re.match(
        r"(?i)^(?:wifi|wi-fi|wlan)(?:['’]?y[iı])?\s+"
        r"(?:ac|aç|radyosunu\s+ac|radyosunu\s+aç|enable)$",
        t,
    ):
        return [("wifi_control", {"action": "on"})]
    if re.match(r"(?i)^(?:wifi|wi-fi|wlan)(?:\s+durumu)?$", t):
        return [("wifi_status", {})]
    return None


def parse_theme(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    if re.match(
        r"(?i)^(?:karanl[iı]k\s+mod(?:u)?|koyu\s+tema|dark\s+mode)$",
        t,
    ):
        return [("theme_control", {"action": "dark"})]
    if re.match(
        r"(?i)^(?:ayd[iı]nl[iı]k\s+mod(?:u)?|ac[iı]k\s+tema|açık\s+tema|light\s+mode)$",
        t,
    ):
        return [("theme_control", {"action": "light"})]
    if re.match(r"(?i)^(?:temay[iı]\s+degistir|temayı\s+değiştir|tema\s+degistir)$", t):
        return [("theme_control", {"action": "toggle"})]
    if re.match(r"(?i)^(?:tema(?:\s+durumu)?|hangi\s+tema)$", t):
        return [("theme_control", {"action": "get"})]
    return None


def parse_bluetooth(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if re.match(
        r"(?i)^(?:bluetooth)(?:['’]?u)?\s+"
        r"(?:kapat|kes|baglantisini\s+kes|bağlantısını\s+kes|disconnect)$",
        t,
    ):
        return [("bluetooth_control", {"action": "off"})]
    if re.match(
        r"(?i)^(?:bluetooth)(?:['’]?u)?\s+"
        r"(?:ac|aç|baglan|bağlan|connect)$",
        t,
    ):
        return [("bluetooth_control", {"action": "on"})]
    if re.match(r"(?i)^(?:bluetooth)(?:\s+durumu)?$", t):
        return [("bluetooth_control", {"action": "get"})]
    return None


def parse_nightlight(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if re.match(
        r"(?i)^(?:gece\s+isigini|gece\s+ışığını|mavi\s+isigi|mavi\s+ışığı|"
        r"night\s+light)\s+(?:kapat|kes|kapa)$",
        t,
    ) or re.match(
        r"(?i)^(?:gece\s+isigi|gece\s+ışığı)\s+(?:kapat|kes)$",
        t,
    ):
        return [("nightlight_control", {"action": "off"})]
    if re.match(
        r"(?i)^(?:gece\s+isigini|gece\s+ışığını|mavi\s+isigi|mavi\s+ışığı|"
        r"night\s+light)\s+(?:ac|aç)$",
        t,
    ) or re.match(
        r"(?i)^(?:gece\s+isigi|gece\s+ışığı)\s+(?:ac|aç)$",
        t,
    ):
        return [("nightlight_control", {"action": "on"})]
    if re.match(
        r"(?i)^(?:gece\s+isigi|gece\s+ışığı|mavi\s+isik|mavi\s+ışık|"
        r"night\s+light)\s+durumu$",
        t,
    ):
        return [("nightlight_control", {"action": "get"})]
    if re.match(
        r"(?i)^(?:gece\s+isigi|gece\s+ışığı|mavi\s+isik|mavi\s+ışık|"
        r"night\s+light)$",
        t,
    ):
        return [("nightlight_control", {"action": "on"})]
    return None


def parse_focus(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if re.match(
        r"(?i)^(?:rahatsiz\s+etmeyi|rahatsız\s+etmeyi|rahatsiz\s+etme|"
        r"rahatsız\s+etme)\s+(?:kapat|kes|kapa)$",
        t,
    ):
        return [("focus_control", {"action": "off"})]
    if re.match(
        r"(?i)^(?:rahatsiz\s+etmeyi|rahatsız\s+etmeyi)\s+(?:ac|aç)$",
        t,
    ) or re.match(
        r"(?i)^(?:rahatsiz\s+etme|rahatsız\s+etme)\s+(?:ac|aç)$",
        t,
    ):
        return [("focus_control", {"action": "on"})]
    if re.match(
        r"(?i)^(?:rahatsiz\s+etme|rahatsız\s+etme)\s+durumu$",
        t,
    ):
        return [("focus_control", {"action": "get"})]
    if re.match(
        r"(?i)^(?:rahatsiz\s+etme|rahatsız\s+etme)$",
        t,
    ):
        return [("focus_control", {"action": "on"})]
    return None


def parse_privacy(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    specs = (
        ("camera", r"(?:kamera(?:y[iı]|ya|n[iı]n)?|camera)"),
        ("microphone", r"(?:mikrofon(?:u|un)?|microphone|mic)"),
        ("location", r"(?:konum(?:u|un)?|gps|location)"),
    )
    for target, noun in specs:
        if re.match(
            rf"(?i)^{noun}\s+(?:kapat|kes|kapa|deny|"
            rf"(?:erisim(?:ini|i)?|izn(?:i|ini))\s+(?:kapat|kes|kapa))$",
            t,
        ):
            return [("privacy_control", {"target": target, "action": "off"})]
        if re.match(
            rf"(?i)^{noun}\s+(?:izin\s+ver|izn(?:i|ini)\s+(?:ac|aç)|"
            rf"erisim(?:ini|i)?\s+(?:ac|aç))$",
            t,
        ):
            return [("privacy_control", {"target": target, "action": "on"})]
        if re.match(rf"(?i)^{noun}\s+(?:durumu|izni)$", t):
            return [("privacy_control", {"target": target, "action": "get"})]
    if re.match(
        r"(?i)^(?:mikrofon(?:u|un)?|microphone|mic)\s+(?:ac|aç|allow)$",
        t,
    ):
        return [("privacy_control", {"target": "microphone", "action": "on"})]
    if re.match(
        r"(?i)^(?:konum(?:u|un)?|gps|location)\s+(?:ac|aç|allow)$",
        t,
    ):
        return [("privacy_control", {"target": "location", "action": "on"})]
    if re.match(r"(?i)^(?:mikrofon(?:u)?|microphone|mic)$", t):
        return [("privacy_control", {"target": "microphone", "action": "get"})]
    if re.match(r"(?i)^(?:konum(?:u)?|gps)$", t):
        return [("privacy_control", {"target": "location", "action": "get"})]
    return None


def parse_energy(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    saver = (
        r"(?:pil\s+tasarrufu(?:nu)?|enerji\s+tasarrufu(?:nu)?|"
        r"battery\s+saver)"
    )
    if re.match(rf"(?i)^{saver}\s+(?:kapat|kes|kapa)$", t):
        return [("battery_saver_control", {"action": "off"})]
    if re.match(rf"(?i)^{saver}\s+(?:ac|aç)$", t):
        return [("battery_saver_control", {"action": "on"})]
    if re.match(rf"(?i)^{saver}\s+durumu$", t):
        return [("battery_saver_control", {"action": "get"})]
    if re.match(rf"(?i)^{saver}$", t):
        return [("battery_saver_control", {"action": "on"})]
    near = (
        r"(?:yak[iı]ndan\s+paylas(?:im)?|yakından\s+paylaş(?:ım)?|"
        r"yakin\s+paylasim|yakın\s+paylaşım|nearby\s+share)"
    )
    if re.match(rf"(?i)^{near}\s+(?:kapat|kes|kapa)$", t):
        return [("nearby_share_control", {"action": "off"})]
    if re.match(rf"(?i)^{near}\s+(?:ac|aç)$", t):
        return [("nearby_share_control", {"action": "on"})]
    if re.match(rf"(?i)^{near}\s+durumu$", t):
        return [("nearby_share_control", {"action": "get"})]
    if re.match(rf"(?i)^{near}$", t):
        return [("nearby_share_control", {"action": "on"})]
    air = r"(?:ucak\s+modu(?:nu)?|uçak\s+modu(?:nu)?|airplane\s+mode)"
    if re.match(rf"(?i)^{air}\s+(?:kapat|kes|kapa)$", t):
        return [("airplane_control", {"action": "off"})]
    if re.match(rf"(?i)^{air}\s+(?:ac|aç)$", t):
        return [("airplane_control", {"action": "on"})]
    if re.match(rf"(?i)^{air}\s+durumu$", t):
        return [("airplane_control", {"action": "get"})]
    if re.match(rf"(?i)^{air}$", t):
        return [("airplane_control", {"action": "on"})]
    return None


def parse_explorer(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    hidden = (
        r"(?:gizli\s+(?:dosyalar[iı]?|ogeler[iı]?|öğeler[iı]?)|"
        r"hidden\s+files?)"
    )
    if re.match(rf"(?i)^{hidden}\s+(?:gizle|kapat|kes|kapa|hide)$", t):
        return [("explorer_control", {"target": "hidden", "action": "off"})]
    if re.match(rf"(?i)^{hidden}\s+(?:goster|göster|ac|aç|show)$", t):
        return [("explorer_control", {"target": "hidden", "action": "on"})]
    if re.match(rf"(?i)^{hidden}\s+durumu$", t):
        return [("explorer_control", {"target": "hidden", "action": "get"})]
    if re.match(rf"(?i)^{hidden}$", t):
        return [("explorer_control", {"target": "hidden", "action": "on"})]
    ext = (
        r"(?:dosya\s+uzant[iı]lar[iı](?:n[iı])?|uzant[iı]lar[iı](?:n[iı])?|"
        r"file\s+extensions?)"
    )
    if re.match(rf"(?i)^{ext}\s+(?:gizle|kapat|kes|kapa|hide)$", t):
        return [("explorer_control", {"target": "extensions", "action": "off"})]
    if re.match(rf"(?i)^{ext}\s+(?:goster|göster|ac|aç|show)$", t):
        return [("explorer_control", {"target": "extensions", "action": "on"})]
    if re.match(rf"(?i)^{ext}\s+durumu$", t):
        return [("explorer_control", {"target": "extensions", "action": "get"})]
    if re.match(rf"(?i)^{ext}$", t):
        return [("explorer_control", {"target": "extensions", "action": "on"})]
    desk = (
        r"(?:masa[uü]st[uü]\s+simgeleri(?:ni)?|masaüstü\s+simgeleri(?:ni)?|"
        r"desktop\s+icons?)"
    )
    if re.match(rf"(?i)^{desk}\s+(?:gizle|kapat|kes|kapa|hide)$", t):
        return [("explorer_control", {"target": "desktop", "action": "off"})]
    if re.match(rf"(?i)^{desk}\s+(?:goster|göster|ac|aç|show)$", t):
        return [("explorer_control", {"target": "desktop", "action": "on"})]
    if re.match(rf"(?i)^{desk}\s+durumu$", t):
        return [("explorer_control", {"target": "desktop", "action": "get"})]
    if re.match(rf"(?i)^{desk}$", t):
        return [("explorer_control", {"target": "desktop", "action": "get"})]
    clip = (
        r"(?:windows\s+pano(?:su)?(?:\s+ge[cç]mi[sş]i)?|"
        r"pano\s+ozelligi|pano\s+özelliği|"
        r"win\s*\+?\s*v\s+ge[cç]mi[sş]i)"
    )
    if re.match(rf"(?i)^{clip}\s+(?:kapat|kes|kapa|gizle)$", t):
        return [("explorer_control", {"target": "clipboard", "action": "off"})]
    if re.match(rf"(?i)^{clip}\s+(?:ac|aç|goster|göster)$", t):
        return [("explorer_control", {"target": "clipboard", "action": "on"})]
    if re.match(rf"(?i)^{clip}\s+durumu$", t):
        return [("explorer_control", {"target": "clipboard", "action": "get"})]
    if re.match(rf"(?i)^{clip}$", t):
        return [("explorer_control", {"target": "clipboard", "action": "on"})]
    komp = (
        r"(?:kompakt\s+g[oö]r[uü]n[uü]m(?:[uü])?|gezgin\s+kompakt|"
        r"kompakt\s+mod)"
    )
    if re.match(rf"(?i)^{komp}\s+(?:kapat|kes|kapa|gizle|hide)$", t):
        return [("explorer_control", {"target": "compact", "action": "off"})]
    if re.match(rf"(?i)^{komp}\s+(?:ac|aç|goster|göster|show)$", t):
        return [("explorer_control", {"target": "compact", "action": "on"})]
    if re.match(rf"(?i)^{komp}(?:\s+durumu)?$", t):
        return [("explorer_control", {"target": "compact", "action": "on"})]
    prev = (
        r"(?:[oö]nizleme\s+paneli(?:ni)?|gezgin\s+[oö]nizleme|"
        r"preview\s+pane)"
    )
    if re.match(rf"(?i)^{prev}\s+(?:kapat|kes|kapa|gizle|hide)$", t):
        return [("explorer_control", {"target": "preview", "action": "off"})]
    if re.match(rf"(?i)^{prev}\s+(?:ac|aç|goster|göster|show)$", t):
        return [("explorer_control", {"target": "preview", "action": "on"})]
    if re.match(rf"(?i)^{prev}(?:\s+durumu)?$", t):
        return [("explorer_control", {"target": "preview", "action": "on"})]
    box = (
        r"(?:[oö]ge\s+i[sş]aret\s+kutular[iı]|onay\s+kutular[iı]|"
        r"gezgin\s+kutucuklar[iı]|item\s+checkboxes)"
    )
    if re.match(rf"(?i)^{box}\s+(?:kapat|kes|kapa|gizle|hide)$", t):
        return [("explorer_control", {"target": "checkbox", "action": "off"})]
    if re.match(rf"(?i)^{box}\s+(?:ac|aç|goster|göster|show)$", t):
        return [("explorer_control", {"target": "checkbox", "action": "on"})]
    if re.match(rf"(?i)^{box}(?:\s+durumu)?$", t):
        return [("explorer_control", {"target": "checkbox", "action": "on"})]
    launch = (
        r"(?:gezgini?\s+bu\s+pc(?:\s+ile)?|"
        r"gezgini?\s+bu\s+bilgisayar(?:la)?|"
        r"explorer\s+this\s+pc)"
    )
    if re.match(rf"(?i)^{launch}\s+(?:kapat|kes|kapa)$", t):
        return [("explorer_control", {"target": "launch", "action": "off"})]
    if re.match(rf"(?i)^{launch}(?:\s+(?:ac|aç|ile\s+ac|ile\s+aç))?$", t):
        return [("explorer_control", {"target": "launch", "action": "on"})]
    qa = (
        r"(?:gezgini?\s+hizli\s+erisim(?:le)?|"
        r"gezgini?\s+h[iı]zl[iı]\s+eri[sş]im(?:le)?|"
        r"explorer\s+quick\s+access)"
    )
    if re.match(rf"(?i)^{qa}$", t):
        return [("explorer_control", {"target": "launch", "action": "off"})]
    sysf = (
        r"(?:sistem\s+dosyalar[iı](?:n[iı])?|"
        r"korumal[iı]\s+(?:i[sş]letim\s+sistemi\s+)?dosyalar[iı](?:n[iı])?|"
        r"protected\s+(?:operating\s+system\s+)?files?|"
        r"super\s*hidden)"
    )
    if re.match(rf"(?i)^{sysf}\s+(?:gizle|kapat|kes|kapa|hide)$", t):
        return [("explorer_control", {"target": "superhidden", "action": "off"})]
    if re.match(rf"(?i)^{sysf}\s+(?:goster|göster|ac|aç|show)$", t):
        return [("explorer_control", {"target": "superhidden", "action": "on"})]
    if re.match(rf"(?i)^{sysf}(?:\s+durumu)?$", t):
        return [("explorer_control", {"target": "superhidden", "action": "on"})]
    menus = (
        r"(?:gezgin\s+men[uü](?:leri(?:ni)?|[sş][uü](?:n[uü])?)|"
        r"gezgin\s+men[uü]\s+[cç]ubu[gğ]u|"
        r"always\s+show\s+menus)"
    )
    if re.match(rf"(?i)^{menus}\s+(?:kapat|kes|kapa|gizle|hide)$", t):
        return [("explorer_control", {"target": "menus", "action": "off"})]
    if re.match(rf"(?i)^{menus}\s+(?:ac|aç|goster|göster|show)$", t):
        return [("explorer_control", {"target": "menus", "action": "on"})]
    if re.match(rf"(?i)^{menus}(?:\s+durumu)?$", t):
        return [("explorer_control", {"target": "menus", "action": "on"})]
    row = (
        r"(?:tam\s+sat[iı]r\s+se[cç](?:imi)?|"
        r"gezgin\s+tam\s+sat[iı]r|"
        r"full\s+row\s+select)"
    )
    if re.match(rf"(?i)^{row}\s+(?:kapat|kes|kapa)$", t):
        return [("explorer_control", {"target": "row", "action": "off"})]
    if re.match(rf"(?i)^{row}\s+(?:ac|aç)$", t):
        return [("explorer_control", {"target": "row", "action": "on"})]
    if re.match(rf"(?i)^{row}(?:\s+durumu)?$", t):
        return [("explorer_control", {"target": "row", "action": "on"})]
    tips = (
        r"(?:klas[oö]r\s+ipu[cç]lar[iı](?:n[iı])?|"
        r"gezgin\s+ipu[cç]lar[iı]|"
        r"info\s+tips?)"
    )
    if re.match(rf"(?i)^{tips}\s+(?:kapat|kes|kapa|gizle|hide)$", t):
        return [("explorer_control", {"target": "tips", "action": "off"})]
    if re.match(rf"(?i)^{tips}\s+(?:ac|aç|goster|göster|show)$", t):
        return [("explorer_control", {"target": "tips", "action": "on"})]
    if re.match(rf"(?i)^{tips}(?:\s+durumu)?$", t):
        return [("explorer_control", {"target": "tips", "action": "on"})]
    conf = (
        r"(?:silme\s+onay[iı](?:n[iı])?|"
        r"silmeden\s+[oö]nce\s+sor|"
        r"delete\s+confirmation)"
    )
    if re.match(rf"(?i)^{conf}\s+(?:kapat|kes|kapa)$", t):
        return [("explorer_control", {"target": "confirm", "action": "off"})]
    if re.match(rf"(?i)^{conf}\s+(?:ac|aç)$", t):
        return [("explorer_control", {"target": "confirm", "action": "on"})]
    if re.match(rf"(?i)^{conf}(?:\s+durumu)?$", t):
        return [("explorer_control", {"target": "confirm", "action": "on"})]
    sep = (
        r"(?:gezgin\s+ayr[iı]\s+s[uü]re[cç]|"
        r"klas[oö]rleri\s+ayr[iı]\s+s[uü]re[cç]te|"
        r"separate\s+process)"
    )
    if re.match(rf"(?i)^{sep}\s+(?:kapat|kes|kapa)$", t):
        return [("explorer_control", {"target": "separate", "action": "off"})]
    if re.match(rf"(?i)^{sep}\s+(?:ac|aç)$", t):
        return [("explorer_control", {"target": "separate", "action": "on"})]
    if re.match(rf"(?i)^{sep}(?:\s+durumu)?$", t):
        return [("explorer_control", {"target": "separate", "action": "on"})]
    cc = (
        r"(?:s[iı]k[iı][sş]t[iı]r[iı]lm[iı][sş]\s+renk|"
        r"s[iı]k[iı][sş]t[iı]r[iı]lm[iı][sş]\s+dosyalar[iı]\s+renklendir|"
        r"compressed\s+color)"
    )
    if re.match(rf"(?i)^{cc}\s+(?:kapat|kes|kapa)$", t):
        return [("explorer_control", {"target": "compcolor", "action": "off"})]
    if re.match(rf"(?i)^{cc}\s+(?:ac|aç)$", t):
        return [("explorer_control", {"target": "compcolor", "action": "on"})]
    if re.match(rf"(?i)^{cc}(?:\s+durumu)?$", t):
        return [("explorer_control", {"target": "compcolor", "action": "on"})]
    rec = (
        r"(?:son\s+dosyalar[iı](?:n[iı])?(?:\s+goster)?|"
        r"h[iı]zl[iı]\s+eri[sş]imde\s+son\s+dosyalar|"
        r"show\s+recent\s+files)"
    )
    if re.match(rf"(?i)^{rec}\s+(?:kapat|kes|kapa|gizle|hide)$", t):
        return [("explorer_control", {"target": "recent", "action": "off"})]
    if re.match(rf"(?i)^{rec}\s+(?:ac|aç|goster|göster|show)$", t):
        return [("explorer_control", {"target": "recent", "action": "on"})]
    if re.match(rf"(?i)^{rec}(?:\s+durumu)?$", t):
        return [("explorer_control", {"target": "recent", "action": "on"})]
    freq = (
        r"(?:s[iı]k\s+kullan[iı]lan\s+klas[oö]rler(?:[iı])?(?:\s+goster)?|"
        r"s[iı]k\s+kullan[iı]lanlar[iı]\s+goster|"
        r"frequently\s+used\s+folders?)"
    )
    if re.match(rf"(?i)^{freq}\s+(?:kapat|kes|kapa|gizle|hide)$", t):
        return [("explorer_control", {"target": "frequent", "action": "off"})]
    if re.match(rf"(?i)^{freq}\s+(?:ac|aç|goster|göster|show)$", t):
        return [("explorer_control", {"target": "frequent", "action": "on"})]
    if re.match(rf"(?i)^{freq}(?:\s+durumu)?$", t):
        return [("explorer_control", {"target": "frequent", "action": "on"})]
    navx = (
        r"(?:gezginde\s+a[cç][iı]k\s+klas[oö]r[uü]\s+geni[sş]let|"
        r"gezgin\s+a[gğ]ac[iı]\s+geni[sş]let|"
        r"expand\s+to\s+current\s+folder)"
    )
    if re.match(rf"(?i)^{navx}\s+(?:kapat|kes|kapa)$", t):
        return [("explorer_control", {"target": "navexpand", "action": "off"})]
    if re.match(rf"(?i)^{navx}\s+(?:ac|aç)$", t):
        return [("explorer_control", {"target": "navexpand", "action": "on"})]
    if re.match(rf"(?i)^{navx}(?:\s+durumu)?$", t):
        return [("explorer_control", {"target": "navexpand", "action": "on"})]
    allf = (
        r"(?:gezginde\s+t[uü]m\s+klas[oö]rler|"
        r"gezgin\s+a[gğ]ac[iı]nda\s+t[uü]m\s+klas[oö]rler|"
        r"show\s+all\s+folders)"
    )
    if re.match(rf"(?i)^{allf}\s+(?:kapat|kes|kapa|gizle|hide)$", t):
        return [("explorer_control", {"target": "allfolders", "action": "off"})]
    if re.match(rf"(?i)^{allf}\s+(?:ac|aç|goster|göster|show)$", t):
        return [("explorer_control", {"target": "allfolders", "action": "on"})]
    if re.match(rf"(?i)^{allf}(?:\s+durumu)?$", t):
        return [("explorer_control", {"target": "allfolders", "action": "on"})]
    empty = r"(?:bo[sş]\s+s[uü]r[uü]c[uü]ler(?:[iı])?|empty\s+drives?)"
    if re.match(r"(?i)^hide\s+empty\s+drives$", t):
        return [("explorer_control", {"target": "emptydrives", "action": "off"})]
    if re.match(rf"(?i)^{empty}\s+(?:kapat|kes|kapa|gizle|hide)$", t):
        return [("explorer_control", {"target": "emptydrives", "action": "off"})]
    if re.match(rf"(?i)^{empty}\s+(?:ac|aç|goster|göster|show)$", t):
        return [("explorer_control", {"target": "emptydrives", "action": "on"})]
    if re.match(rf"(?i)^{empty}(?:\s+durumu)?$", t):
        return [("explorer_control", {"target": "emptydrives", "action": "on"})]
    icsh = (
        r"(?:simge\s+g[oö]lgesi(?:ni)?|"
        r"masa[uü]st[uü]\s+simge\s+g[oö]lgesi|"
        r"icon\s+label\s+shadow)"
    )
    if re.match(rf"(?i)^{icsh}\s+(?:kapat|kes|kapa)$", t):
        return [("explorer_control", {"target": "iconshadow", "action": "off"})]
    if re.match(rf"(?i)^{icsh}\s+(?:ac|aç)$", t):
        return [("explorer_control", {"target": "iconshadow", "action": "on"})]
    if re.match(rf"(?i)^{icsh}(?:\s+durumu)?$", t):
        return [("explorer_control", {"target": "iconshadow", "action": "on"})]
    wiz = (
        r"(?:payla[sş][iı]m\s+sihirbaz[iı](?:n[iı])?|"
        r"sharing\s+wizard)"
    )
    if re.match(rf"(?i)^{wiz}\s+(?:kapat|kes|kapa)$", t):
        return [("explorer_control", {"target": "sharewizard", "action": "off"})]
    if re.match(rf"(?i)^{wiz}\s+(?:ac|aç)$", t):
        return [("explorer_control", {"target": "sharewizard", "action": "on"})]
    if re.match(rf"(?i)^{wiz}(?:\s+durumu)?$", t):
        return [("explorer_control", {"target": "sharewizard", "action": "on"})]
    alp = (
        r"(?:yar[iı]\s+saydam\s+se[cç]im|"
        r"saydam\s+se[cç]im|"
        r"translucent\s+selection)"
    )
    if re.match(rf"(?i)^{alp}\s+(?:kapat|kes|kapa)$", t):
        return [("explorer_control", {"target": "alphasel", "action": "off"})]
    if re.match(rf"(?i)^{alp}\s+(?:ac|aç)$", t):
        return [("explorer_control", {"target": "alphasel", "action": "on"})]
    if re.match(rf"(?i)^{alp}(?:\s+durumu)?$", t):
        return [("explorer_control", {"target": "alphasel", "action": "on"})]
    th = (
        r"(?:gezgin\s+k[uü][cç][uü]k\s+resimler(?:[iı])?|"
        r"klas[oö]r\s+k[uü][cç][uü]k\s+resimleri|"
        r"thumbnails?)"
    )
    if re.match(rf"(?i)^{th}\s+(?:kapat|kes|kapa|gizle|hide)$", t):
        return [("explorer_control", {"target": "thumbs", "action": "off"})]
    if re.match(rf"(?i)^{th}\s+(?:ac|aç|goster|göster|show)$", t):
        return [("explorer_control", {"target": "thumbs", "action": "on"})]
    if re.match(rf"(?i)^{th}(?:\s+durumu)?$", t):
        return [("explorer_control", {"target": "thumbs", "action": "on"})]
    ov = (
        r"(?:k[iı]sayol\s+oku(?:nu)?|"
        r"dosya\s+t[uü]r[uü]\s+katman[iı]|"
        r"overlay\s+icons?)"
    )
    if re.match(rf"(?i)^{ov}\s+(?:kapat|kes|kapa|gizle|hide)$", t):
        return [("explorer_control", {"target": "overlay", "action": "off"})]
    if re.match(rf"(?i)^{ov}\s+(?:ac|aç|goster|göster|show)$", t):
        return [("explorer_control", {"target": "overlay", "action": "on"})]
    if re.match(rf"(?i)^{ov}(?:\s+durumu)?$", t):
        return [("explorer_control", {"target": "overlay", "action": "on"})]
    pers = (
        r"(?:gezgini?\s+a[cç][iı]l[iı][sş]ta\s+geri\s+y[uü]kle|"
        r"[oö]nceki\s+klas[oö]r\s+pencereleri|"
        r"restore\s+previous\s+folder\s+windows)"
    )
    if re.match(rf"(?i)^{pers}\s+(?:kapat|kes|kapa)$", t):
        return [("explorer_control", {"target": "persist", "action": "off"})]
    if re.match(rf"(?i)^{pers}\s+(?:ac|aç)$", t):
        return [("explorer_control", {"target": "persist", "action": "on"})]
    if re.match(rf"(?i)^{pers}(?:\s+durumu)?$", t):
        return [("explorer_control", {"target": "persist", "action": "on"})]
    return None


def parse_a11y(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    nar = r"(?:anlatici(?:y[iı])?|anlatıcı(?:yı)?|narrator)"
    if re.match(rf"(?i)^{nar}\s+(?:kapat|kes|kapa|durdur)$", t):
        return [("accessibility_control", {"target": "narrator", "action": "off"})]
    if re.match(rf"(?i)^{nar}\s+(?:ac|aç)$", t):
        return [("accessibility_control", {"target": "narrator", "action": "on"})]
    if re.match(rf"(?i)^{nar}\s+durumu$", t):
        return [("accessibility_control", {"target": "narrator", "action": "get"})]
    if re.match(rf"(?i)^{nar}$", t):
        return [("accessibility_control", {"target": "narrator", "action": "on"})]
    con = r"(?:y[uü]ksek\s+kontrast(?:[iı])?|high\s+contrast)"
    if re.match(rf"(?i)^{con}\s+(?:kapat|kes|kapa)$", t):
        return [("accessibility_control", {"target": "contrast", "action": "off"})]
    if re.match(rf"(?i)^{con}\s+(?:ac|aç)$", t):
        return [("accessibility_control", {"target": "contrast", "action": "on"})]
    if re.match(rf"(?i)^{con}\s+durumu$", t):
        return [("accessibility_control", {"target": "contrast", "action": "get"})]
    if re.match(rf"(?i)^{con}$", t):
        return [("accessibility_control", {"target": "contrast", "action": "on"})]
    sticky = (
        r"(?:yapiskan\s+tu[sş]lar(?:[iı])?|yapışkan\s+tuşlar(?:ı)?|"
        r"sticky\s+keys?)"
    )
    if re.match(rf"(?i)^{sticky}\s+(?:kapat|kes|kapa)$", t):
        return [("accessibility_control", {"target": "sticky", "action": "off"})]
    if re.match(rf"(?i)^{sticky}\s+(?:ac|aç)$", t):
        return [("accessibility_control", {"target": "sticky", "action": "on"})]
    if re.match(rf"(?i)^{sticky}\s+durumu$", t):
        return [("accessibility_control", {"target": "sticky", "action": "get"})]
    if re.match(rf"(?i)^{sticky}$", t):
        return [("accessibility_control", {"target": "sticky", "action": "on"})]
    filt = (
        r"(?:s[uü]zme\s+tu[sş]lar(?:[iı])?|filtre\s+tu[sş]lar(?:[iı])?|"
        r"filter\s+keys?)"
    )
    if re.match(rf"(?i)^{filt}\s+(?:kapat|kes|kapa)$", t):
        return [("accessibility_control", {"target": "filter", "action": "off"})]
    if re.match(rf"(?i)^{filt}\s+(?:ac|aç)$", t):
        return [("accessibility_control", {"target": "filter", "action": "on"})]
    if re.match(rf"(?i)^{filt}\s+durumu$", t):
        return [("accessibility_control", {"target": "filter", "action": "get"})]
    if re.match(rf"(?i)^{filt}$", t):
        return [("accessibility_control", {"target": "filter", "action": "on"})]
    tog = (
        r"(?:degistirme\s+tu[sş]lar(?:[iı])?|de[gğ]i[sş]tirme\s+tu[sş]lar(?:[iı])?|"
        r"toggle\s+keys?)"
    )
    if re.match(rf"(?i)^{tog}\s+(?:kapat|kes|kapa)$", t):
        return [("accessibility_control", {"target": "togglekeys", "action": "off"})]
    if re.match(rf"(?i)^{tog}\s+(?:ac|aç)$", t):
        return [("accessibility_control", {"target": "togglekeys", "action": "on"})]
    if re.match(rf"(?i)^{tog}\s+durumu$", t):
        return [("accessibility_control", {"target": "togglekeys", "action": "get"})]
    if re.match(rf"(?i)^{tog}$", t):
        return [("accessibility_control", {"target": "togglekeys", "action": "on"})]
    mkey = (
        r"(?:fare\s+tu[sş]lar(?:[iı])?|mouse\s+keys?|"
        r"numara\s+tu[sş]lar[iı]yla\s+fare)"
    )
    if re.match(rf"(?i)^{mkey}\s+(?:kapat|kes|kapa)$", t):
        return [("accessibility_control", {"target": "mousekeys", "action": "off"})]
    if re.match(rf"(?i)^{mkey}\s+(?:ac|aç)$", t):
        return [("accessibility_control", {"target": "mousekeys", "action": "on"})]
    if re.match(rf"(?i)^{mkey}\s+durumu$", t):
        return [("accessibility_control", {"target": "mousekeys", "action": "get"})]
    if re.match(rf"(?i)^{mkey}$", t):
        return [("accessibility_control", {"target": "mousekeys", "action": "on"})]
    mag = r"(?:b[uü]y[uü]te[cç]i(?:ni)?|magnifier(?:['’]?i)?)"
    if re.match(rf"(?i)^{mag}\s+(?:kapat|kes|kapa|durdur)$", t):
        return [("accessibility_control", {"target": "magnifier", "action": "off"})]
    if re.match(rf"(?i)^{mag}\s+(?:ac|aç)$", t):
        return [("accessibility_control", {"target": "magnifier", "action": "on"})]
    if re.match(rf"(?i)^{mag}\s+durumu$", t):
        return [("accessibility_control", {"target": "magnifier", "action": "get"})]
    color = (
        r"(?:renk\s+filtresi(?:ni)?|renkleri\s+ters\s+[cç]evir|"
        r"color\s+filter)"
    )
    if re.match(rf"(?i)^{color}\s+(?:kapat|kes|kapa)$", t):
        return [("accessibility_control", {"target": "colorfilter", "action": "off"})]
    if re.match(rf"(?i)^{color}\s+(?:ac|aç)$", t):
        return [("accessibility_control", {"target": "colorfilter", "action": "on"})]
    if re.match(rf"(?i)^{color}\s+durumu$", t):
        return [("accessibility_control", {"target": "colorfilter", "action": "get"})]
    if re.match(rf"(?i)^{color}$", t):
        return [("accessibility_control", {"target": "colorfilter", "action": "on"})]
    nl = (
        r"(?:num\s*lock\s+a[cç][iı]l[iı][sş]ta|"
        r"numlock\s+a[cç][iı]l[iı][sş]ta|"
        r"num\s*lock\s+ba[sş]lang[iı][cç]ta|"
        r"numlock\s+on\s+startup)"
    )
    if re.match(rf"(?i)^{nl}\s+(?:kapat|kes|kapa)$", t):
        return [("accessibility_control", {"target": "numlock", "action": "off"})]
    if re.match(rf"(?i)^{nl}\s+(?:ac|aç)$", t):
        return [("accessibility_control", {"target": "numlock", "action": "on"})]
    if re.match(rf"(?i)^{nl}(?:\s+durumu)?$", t):
        return [("accessibility_control", {"target": "numlock", "action": "on"})]
    ssnd = (
        r"(?:g[oö]rsel\s+ses(?:ler(?:[iı])?)?|"
        r"sesleri\s+g[oö]ster|"
        r"show\s+sounds?)"
    )
    if re.match(rf"(?i)^{ssnd}\s+(?:kapat|kes|kapa)$", t):
        return [("accessibility_control", {"target": "showsounds", "action": "off"})]
    if re.match(rf"(?i)^{ssnd}\s+(?:ac|aç)$", t):
        return [("accessibility_control", {"target": "showsounds", "action": "on"})]
    if re.match(rf"(?i)^{ssnd}(?:\s+durumu)?$", t):
        return [("accessibility_control", {"target": "showsounds", "action": "on"})]
    acorr = (
        r"(?:otomatik\s+d[uü]zeltme(?:yi)?|"
        r"yaz[iı]m\s+d[uü]zeltme|"
        r"auto\s*correct)"
    )
    if re.match(rf"(?i)^{acorr}\s+(?:kapat|kes|kapa)$", t):
        return [("accessibility_control", {"target": "autocorrect", "action": "off"})]
    if re.match(rf"(?i)^{acorr}\s+(?:ac|aç)$", t):
        return [("accessibility_control", {"target": "autocorrect", "action": "on"})]
    if re.match(rf"(?i)^{acorr}(?:\s+durumu)?$", t):
        return [("accessibility_control", {"target": "autocorrect", "action": "on"})]
    pred = (
        r"(?:yaz[iı]\s+[oö]nerileri(?:ni)?|"
        r"metin\s+[oö]nerileri|"
        r"text\s+prediction)"
    )
    if re.match(rf"(?i)^{pred}\s+(?:kapat|kes|kapa)$", t):
        return [("accessibility_control", {"target": "predict", "action": "off"})]
    if re.match(rf"(?i)^{pred}\s+(?:ac|aç)$", t):
        return [("accessibility_control", {"target": "predict", "action": "on"})]
    if re.match(rf"(?i)^{pred}(?:\s+durumu)?$", t):
        return [("accessibility_control", {"target": "predict", "action": "on"})]
    dbl = (
        r"(?:[cç]ift\s+bo[sş]luk\s+nokta|"
        r"[cç]ift\s+bo[sş]lukla\s+nokta|"
        r"double\s+space\s+period)"
    )
    if re.match(rf"(?i)^{dbl}\s+(?:kapat|kes|kapa)$", t):
        return [("accessibility_control", {"target": "dblspace", "action": "off"})]
    if re.match(rf"(?i)^{dbl}\s+(?:ac|aç)$", t):
        return [("accessibility_control", {"target": "dblspace", "action": "on"})]
    if re.match(rf"(?i)^{dbl}(?:\s+durumu)?$", t):
        return [("accessibility_control", {"target": "dblspace", "action": "on"})]
    return None


def parse_taskbar(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    bar = r"(?:gorev\s+[cç]ubu[gğ]u(?:nu)?|görev\s+çubuğu(?:nu)?|taskbar)"
    if re.match(rf"(?i)^{bar}\s+(?:gizle|otomatik\s+gizle)$", t) or re.match(
        r"(?i)^otomatik\s+gizle$",
        t,
    ):
        return [("taskbar_control", {"target": "autohide", "action": "on"})]
    if re.match(rf"(?i)^{bar}\s+(?:goster|göster|sabitle)$", t):
        return [("taskbar_control", {"target": "autohide", "action": "off"})]
    if re.match(rf"(?i)^{bar}\s+durumu$", t):
        return [("taskbar_control", {"target": "autohide", "action": "get"})]
    if re.match(rf"(?i)^{bar}$", t):
        return [("taskbar_control", {"target": "autohide", "action": "get"})]
    wid = r"(?:widget\s+d[uü][gğ]mesi(?:ni)?|widget\s+butonu(?:nu)?)"
    if re.match(rf"(?i)^{wid}\s+(?:gizle|kapat|kes|kapa)$", t):
        return [("taskbar_control", {"target": "widgets", "action": "off"})]
    if re.match(rf"(?i)^{wid}\s+(?:goster|göster|ac|aç)$", t):
        return [("taskbar_control", {"target": "widgets", "action": "on"})]
    if re.match(rf"(?i)^{wid}$", t):
        return [("taskbar_control", {"target": "widgets", "action": "get"})]
    sch = (
        r"(?:arama\s+kutusu(?:nu)?|gorev\s+[cç]ubu[gğ]u\s+aramas[iı]|"
        r"search\s+box)"
    )
    if re.match(rf"(?i)^{sch}\s+(?:gizle|kapat|kes|kapa)$", t):
        return [("taskbar_control", {"target": "search", "action": "off"})]
    if re.match(rf"(?i)^{sch}\s+(?:goster|göster|ac|aç)$", t):
        return [("taskbar_control", {"target": "search", "action": "on"})]
    if re.match(rf"(?i)^{sch}$", t):
        return [("taskbar_control", {"target": "search", "action": "get"})]
    tv = (
        r"(?:g[oö]rev\s+g[oö]r[uü]n[uü]m[uü]\s+d[uü][gğ]mesi(?:ni)?|"
        r"g[oö]rev\s+g[oö]r[uü]n[uü]m[uü]\s+butonu(?:nu)?|"
        r"task\s+view\s+button)"
    )
    if re.match(rf"(?i)^{tv}\s+(?:gizle|kapat|kes|kapa)$", t):
        return [("taskbar_control", {"target": "taskview", "action": "off"})]
    if re.match(rf"(?i)^{tv}\s+(?:goster|göster|ac|aç)$", t):
        return [("taskbar_control", {"target": "taskview", "action": "on"})]
    if re.match(rf"(?i)^{tv}$", t):
        return [("taskbar_control", {"target": "taskview", "action": "get"})]
    cmb = (
        r"(?:g[oö]rev\s+[cç]ubu[gğ]u(?:nu)?\s+birle[sş]tir(?:me(?:yi)?)?|"
        r"simgeleri\s+birle[sş]tir|taskbar\s+combine)"
    )
    if re.match(rf"(?i)^{cmb}\s+(?:kapat|kes|kapa)$", t):
        return [("taskbar_control", {"target": "combine", "action": "off"})]
    if re.match(rf"(?i)^{cmb}\s+(?:ac|aç)$", t):
        return [("taskbar_control", {"target": "combine", "action": "on"})]
    if re.match(rf"(?i)^{cmb}$", t):
        return [("taskbar_control", {"target": "combine", "action": "on"})]
    aln = (
        r"(?:g[oö]rev\s+[cç]ubu[gğ]u(?:nu)?\s+ortala|"
        r"taskbar\s+center)"
    )
    if re.match(rf"(?i)^{aln}$", t):
        return [("taskbar_control", {"target": "align", "action": "center"})]
    left = (
        r"(?:g[oö]rev\s+[cç]ubu[gğ]u(?:nu)?\s+sola(?:\s+(?:al|h[iı]zala))?|"
        r"taskbar\s+left)"
    )
    if re.match(rf"(?i)^{left}$", t):
        return [("taskbar_control", {"target": "align", "action": "left"})]
    et = (
        r"(?:g[oö]rev\s+[cç]ubu[gğ]unda\s+(?:bitir|sonland[iı]r)|"
        r"end\s+task)"
    )
    if re.match(rf"(?i)^{et}\s+(?:kapat|kes|kapa)$", t):
        return [("taskbar_control", {"target": "endtask", "action": "off"})]
    if re.match(rf"(?i)^{et}\s+(?:ac|aç)$", t):
        return [("taskbar_control", {"target": "endtask", "action": "on"})]
    if re.match(rf"(?i)^{et}$", t):
        return [("taskbar_control", {"target": "endtask", "action": "on"})]
    cp = (
        r"(?:copilot\s+d[uü][gğ]mesi(?:ni)?|"
        r"copilot\s+butonu(?:nu)?|"
        r"g[oö]rev\s+[cç]ubu[gğ]u\s+copilot|"
        r"copilot\s+taskbar)"
    )
    if re.match(rf"(?i)^{cp}\s+(?:kapat|kes|kapa|gizle|hide)$", t):
        return [("taskbar_control", {"target": "copilot", "action": "off"})]
    if re.match(rf"(?i)^{cp}\s+(?:ac|aç|goster|göster|show)$", t):
        return [("taskbar_control", {"target": "copilot", "action": "on"})]
    if re.match(rf"(?i)^{cp}(?:\s+durumu)?$", t):
        return [("taskbar_control", {"target": "copilot", "action": "on"})]
    tk = (
        r"(?:dokunmatik\s+klavye\s+d[uü][gğ]mesi(?:ni)?|"
        r"dokunmatik\s+klavye\s+butonu(?:nu)?|"
        r"g[oö]rev\s+[cç]ubu[gğ]unda\s+dokunmatik\s+klavye|"
        r"touch\s+keyboard\s+button)"
    )
    if re.match(rf"(?i)^{tk}\s+(?:kapat|kes|kapa|gizle|hide)$", t):
        return [("taskbar_control", {"target": "touchkb", "action": "off"})]
    if re.match(rf"(?i)^{tk}\s+(?:ac|aç|goster|göster|show)$", t):
        return [("taskbar_control", {"target": "touchkb", "action": "on"})]
    if re.match(rf"(?i)^{tk}(?:\s+durumu)?$", t):
        return [("taskbar_control", {"target": "touchkb", "action": "on"})]
    pen = (
        r"(?:kalem\s+d[uü][gğ]mesi(?:ni)?|"
        r"kalem\s+butonu(?:nu)?|"
        r"windows\s+ink\s+d[uü][gğ]mesi(?:ni)?|"
        r"pen\s+button)"
    )
    if re.match(rf"(?i)^{pen}\s+(?:kapat|kes|kapa|gizle|hide)$", t):
        return [("taskbar_control", {"target": "pen", "action": "off"})]
    if re.match(rf"(?i)^{pen}\s+(?:ac|aç|goster|göster|show)$", t):
        return [("taskbar_control", {"target": "pen", "action": "on"})]
    if re.match(rf"(?i)^{pen}(?:\s+durumu)?$", t):
        return [("taskbar_control", {"target": "pen", "action": "on"})]
    chat = (
        r"(?:sohbet\s+d[uü][gğ]mesi(?:ni)?|"
        r"chat\s+d[uü][gğ]mesi(?:ni)?|"
        r"teams\s+d[uü][gğ]mesi(?:ni)?|"
        r"g[oö]rev\s+[cç]ubu[gğ]u\s+sohbet|"
        r"taskbar\s+chat)"
    )
    if re.match(rf"(?i)^{chat}\s+(?:kapat|kes|kapa|gizle|hide)$", t):
        return [("taskbar_control", {"target": "chat", "action": "off"})]
    if re.match(rf"(?i)^{chat}\s+(?:ac|aç|goster|göster|show)$", t):
        return [("taskbar_control", {"target": "chat", "action": "on"})]
    if re.match(rf"(?i)^{chat}(?:\s+durumu)?$", t):
        return [("taskbar_control", {"target": "chat", "action": "on"})]
    tban = (
        r"(?:g[oö]rev\s+[cç]ubu[gğ]u\s+animasyonu(?:nu)?|"
        r"taskbar\s+animation)"
    )
    if re.match(rf"(?i)^{tban}\s+(?:kapat|kes|kapa)$", t):
        return [("taskbar_control", {"target": "tbanim", "action": "off"})]
    if re.match(rf"(?i)^{tban}\s+(?:ac|aç)$", t):
        return [("taskbar_control", {"target": "tbanim", "action": "on"})]
    if re.match(rf"(?i)^{tban}(?:\s+durumu)?$", t):
        return [("taskbar_control", {"target": "tbanim", "action": "on"})]
    return None


def parse_display(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    if re.match(
        r"(?i)^(?:yaln[iı]z\s+bu\s+ekran|sadece\s+bu\s+ekran|"
        r"pc\s+ekran[iı]|internal\s+display)$",
        t,
    ):
        return [("display_control", {"mode": "internal"})]
    if re.match(
        r"(?i)^(?:ekran[iı]\s+kopyala|kopyala\s+ekran|"
        r"duplicate\s+display)$",
        t,
    ):
        return [("display_control", {"mode": "clone"})]
    if re.match(
        r"(?i)^(?:ekran[iı]\s+geni[sş]let|ekranlar[iı]\s+geni[sş]let|"
        r"extend\s+display)$",
        t,
    ):
        return [("display_control", {"mode": "extend"})]
    if re.match(
        r"(?i)^(?:ikinci\s+ekran|sadece\s+ikinci|"
        r"yaln[iı]z\s+ikinci\s+ekran|external\s+display)$",
        t,
    ):
        return [("display_control", {"mode": "external"})]
    return None


def parse_playback(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    if re.match(r"(?i)^(?:hoparl[oö]r(?:e)?(?:\s+gec|\s+geç)?)$", t):
        return [("playback_control", {"target": "speaker"})]
    if re.match(r"(?i)^(?:kulakl[iı]k(?:a)?(?:\s+gec|\s+geç)?)$", t):
        return [("playback_control", {"target": "headphone"})]
    if re.match(r"(?i)^(?:ses\s+[cç][iı]k[iı][sş][iı](?:\s+durumu)?)$", t):
        return [("playback_control", {"target": "get"})]
    return None


def parse_touchpad(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    pad = r"(?:dokunmatik\s+pad(?:i)?|touchpad)"
    if re.match(rf"(?i)^{pad}\s+(?:kapat|kes|kapa)$", t):
        return [("touchpad_control", {"action": "off"})]
    if re.match(rf"(?i)^{pad}\s+(?:ac|aç)$", t):
        return [("touchpad_control", {"action": "on"})]
    if re.match(rf"(?i)^{pad}(?:\s+durumu)?$", t):
        return [("touchpad_control", {"action": "get"})]
    return None


def parse_hotspot(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    hs = r"(?:mobil\s+hotspot|hotspot|internet\s+payla[sş])"
    if re.match(rf"(?i)^{hs}\s+(?:kapat|kes|kapa)$", t):
        return [("hotspot_control", {"action": "off"})]
    if re.match(rf"(?i)^{hs}\s+(?:ac|aç)$", t):
        return [("hotspot_control", {"action": "on"})]
    if re.match(rf"(?i)^{hs}(?:\s+durumu)?$", t):
        return [("hotspot_control", {"action": "on"})]
    return None


def parse_powerplan(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    if re.match(
        r"(?i)^(?:dengeli\s+(?:guc\s+)?plan[iı]|guc\s+plani\s+dengeli|"
        r"balanced\s+plan)$",
        t,
    ):
        return [("powerplan_control", {"plan": "balanced"})]
    if re.match(
        r"(?i)^(?:yuksek\s+performans(?:\s+plan[iı])?|"
        r"guc\s+plani\s+yuksek)$",
        t,
    ):
        return [("powerplan_control", {"plan": "high"})]
    if re.match(
        r"(?i)^(?:guc\s+tasarrufu\s+plan[iı]|guc\s+plani\s+tasarruf)$",
        t,
    ):
        return [("powerplan_control", {"plan": "saver"})]
    if re.match(r"(?i)^(?:guc\s+plani(?:\s+durumu)?)$", t):
        return [("powerplan_control", {"plan": "get"})]
    return None


def parse_appearance(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    sef = r"(?:[sş]effafl[iı]k(?:[iı])?|transparency)"
    if re.match(rf"(?i)^{sef}\s+(?:kapat|kes|kapa)$", t):
        return [("appearance_control", {"target": "transparency", "action": "off"})]
    if re.match(rf"(?i)^{sef}\s+(?:ac|aç)$", t):
        return [("appearance_control", {"target": "transparency", "action": "on"})]
    if re.match(rf"(?i)^{sef}$", t):
        return [("appearance_control", {"target": "transparency", "action": "on"})]
    ani = r"(?:animasyonlar(?:[iı])?|animasyon)"
    if re.match(rf"(?i)^{ani}\s+(?:kapat|kes|kapa)$", t):
        return [("appearance_control", {"target": "animation", "action": "off"})]
    if re.match(rf"(?i)^{ani}\s+(?:ac|aç)$", t):
        return [("appearance_control", {"target": "animation", "action": "on"})]
    if re.match(rf"(?i)^{ani}$", t):
        return [("appearance_control", {"target": "animation", "action": "get"})]
    bar = (
        r"(?:kayd[iı]rma\s+[cç]ubuklar[iı](?:n[iı])?|scrollbars?|"
        r"her zaman\s+kayd[iı]rma)"
    )
    if re.match(rf"(?i)^{bar}\s+(?:kapat|kes|kapa|gizle|hide)$", t):
        return [("appearance_control", {"target": "scrollbar", "action": "off"})]
    if re.match(rf"(?i)^{bar}\s+(?:ac|aç|goster|göster|show)$", t):
        return [("appearance_control", {"target": "scrollbar", "action": "on"})]
    if re.match(rf"(?i)^{bar}(?:\s+durumu)?$", t):
        return [("appearance_control", {"target": "scrollbar", "action": "on"})]
    shk = (
        r"(?:pencere\s+sallama(?:y[iı])?|aero\s+shake|"
        r"shake\s+to\s+minimize)"
    )
    if re.match(rf"(?i)^{shk}\s+(?:kapat|kes|kapa)$", t):
        return [("appearance_control", {"target": "shake", "action": "off"})]
    if re.match(rf"(?i)^{shk}\s+(?:ac|aç)$", t):
        return [("appearance_control", {"target": "shake", "action": "on"})]
    if re.match(rf"(?i)^{shk}(?:\s+durumu)?$", t):
        return [("appearance_control", {"target": "shake", "action": "on"})]
    peek = (
        r"(?:aero\s+peek|pencere\s+peek|g[oö]rev\s+[cç]ubu[gğ]u\s+peek|"
        r"desktop\s+peek)"
    )
    if re.match(rf"(?i)^{peek}\s+(?:kapat|kes|kapa)$", t):
        return [("appearance_control", {"target": "peek", "action": "off"})]
    if re.match(rf"(?i)^{peek}\s+(?:ac|aç)$", t):
        return [("appearance_control", {"target": "peek", "action": "on"})]
    if re.match(rf"(?i)^{peek}(?:\s+durumu)?$", t):
        return [("appearance_control", {"target": "peek", "action": "on"})]
    acc = (
        r"(?:baslik\s+rengi|ba[sş]l[iı]k\s+rengi|"
        r"baslik\s+[cç]ubugu\s+rengi|title\s+bar\s+(?:color|accent))"
    )
    if re.match(rf"(?i)^{acc}\s+(?:kapat|kes|kapa)$", t):
        return [("appearance_control", {"target": "accent", "action": "off"})]
    if re.match(rf"(?i)^{acc}\s+(?:ac|aç)$", t):
        return [("appearance_control", {"target": "accent", "action": "on"})]
    if re.match(rf"(?i)^{acc}(?:\s+durumu)?$", t):
        return [("appearance_control", {"target": "accent", "action": "on"})]
    drag = (
        r"(?:s[uü]r[uü]klerken\s+i[cç]erik|"
        r"pencereyi\s+s[uü]r[uü]klerken\s+g[oö]ster|"
        r"drag\s+full\s+windows)"
    )
    if re.match(rf"(?i)^{drag}\s+(?:kapat|kes|kapa)$", t):
        return [("appearance_control", {"target": "drag", "action": "off"})]
    if re.match(rf"(?i)^{drag}\s+(?:ac|aç)$", t):
        return [("appearance_control", {"target": "drag", "action": "on"})]
    if re.match(rf"(?i)^{drag}(?:\s+durumu)?$", t):
        return [("appearance_control", {"target": "drag", "action": "on"})]
    ssl = (
        r"(?:ekran\s+koruyucu\s+kilidi(?:ni)?|"
        r"screen\s*saver\s+(?:password|secure))"
    )
    if re.match(rf"(?i)^{ssl}\s+(?:kapat|kes|kapa)$", t):
        return [("appearance_control", {"target": "sssecure", "action": "off"})]
    if re.match(rf"(?i)^{ssl}\s+(?:ac|aç)$", t):
        return [("appearance_control", {"target": "sssecure", "action": "on"})]
    if re.match(rf"(?i)^{ssl}(?:\s+durumu)?$", t):
        return [("appearance_control", {"target": "sssecure", "action": "on"})]
    scr = r"(?:ekran\s+koruyucu(?:yu|su)?|screen\s*saver)"
    if re.match(rf"(?i)^{scr}\s+(?:kapat|kes|kapa)$", t):
        return [("appearance_control", {"target": "screensaver", "action": "off"})]
    if re.match(rf"(?i)^{scr}\s+(?:ac|aç)$", t):
        return [("appearance_control", {"target": "screensaver", "action": "on"})]
    if re.match(rf"(?i)^{scr}(?:\s+durumu)?$", t):
        return [("appearance_control", {"target": "screensaver", "action": "on"})]
    cues = (
        r"(?:eri[sş]im\s+alt\s+[cç]izgileri(?:ni)?|"
        r"klavye\s+ipu[cç]lar[iı](?:n[iı])?|"
        r"keyboard\s+cues?)"
    )
    if re.match(rf"(?i)^{cues}\s+(?:kapat|kes|kapa|gizle|hide)$", t):
        return [("appearance_control", {"target": "cues", "action": "off"})]
    if re.match(rf"(?i)^{cues}\s+(?:ac|aç|goster|göster|show)$", t):
        return [("appearance_control", {"target": "cues", "action": "on"})]
    if re.match(rf"(?i)^{cues}(?:\s+durumu)?$", t):
        return [("appearance_control", {"target": "cues", "action": "on"})]
    bp = r"(?:sistem\s+bip(?:i)?|bip\s+sesi(?:ni)?|system\s+beep)"
    if re.match(rf"(?i)^{bp}\s+(?:kapat|kes|kapa)$", t):
        return [("appearance_control", {"target": "beep", "action": "off"})]
    if re.match(rf"(?i)^{bp}\s+(?:ac|aç)$", t):
        return [("appearance_control", {"target": "beep", "action": "on"})]
    if re.match(rf"(?i)^{bp}(?:\s+durumu)?$", t):
        return [("appearance_control", {"target": "beep", "action": "on"})]
    ct = (
        r"(?:cleartype|"
        r"yaz[iı]\s+yumusatma(?:y[iı])?|"
        r"yaz[iı]\s+tipi\s+yumusatma|"
        r"font\s+smoothing)"
    )
    if re.match(rf"(?i)^{ct}\s+(?:kapat|kes|kapa)$", t):
        return [("appearance_control", {"target": "cleartype", "action": "off"})]
    if re.match(rf"(?i)^{ct}\s+(?:ac|aç)$", t):
        return [("appearance_control", {"target": "cleartype", "action": "on"})]
    if re.match(rf"(?i)^{ct}(?:\s+durumu)?$", t):
        return [("appearance_control", {"target": "cleartype", "action": "on"})]
    shd = (
        r"(?:pencere\s+g[oö]lgesi(?:ni)?|"
        r"pencere\s+g[oö]lgeleri(?:ni)?|"
        r"drop\s+shadow)"
    )
    if re.match(rf"(?i)^{shd}\s+(?:kapat|kes|kapa)$", t):
        return [("appearance_control", {"target": "shadow", "action": "off"})]
    if re.match(rf"(?i)^{shd}\s+(?:ac|aç)$", t):
        return [("appearance_control", {"target": "shadow", "action": "on"})]
    if re.match(rf"(?i)^{shd}(?:\s+durumu)?$", t):
        return [("appearance_control", {"target": "shadow", "action": "on"})]
    ht = (
        r"(?:[uü]zerine\s+gelince\s+alt[iı]n[iı]\s+[cç]iz|"
        r"gezgin\s+vurgu|"
        r"hot\s+tracking)"
    )
    if re.match(rf"(?i)^{ht}\s+(?:kapat|kes|kapa)$", t):
        return [("appearance_control", {"target": "hottrack", "action": "off"})]
    if re.match(rf"(?i)^{ht}\s+(?:ac|aç)$", t):
        return [("appearance_control", {"target": "hottrack", "action": "on"})]
    if re.match(rf"(?i)^{ht}(?:\s+durumu)?$", t):
        return [("appearance_control", {"target": "hottrack", "action": "on"})]
    ma = (
        r"(?:men[uü]\s+animasyonu(?:nu)?|"
        r"menu\s+animation)"
    )
    if re.match(rf"(?i)^{ma}\s+(?:kapat|kes|kapa)$", t):
        return [("appearance_control", {"target": "menuanim", "action": "off"})]
    if re.match(rf"(?i)^{ma}\s+(?:ac|aç)$", t):
        return [("appearance_control", {"target": "menuanim", "action": "on"})]
    if re.match(rf"(?i)^{ma}(?:\s+durumu)?$", t):
        return [("appearance_control", {"target": "menuanim", "action": "on"})]
    cmb = (
        r"(?:a[cç][iı]l[iı]r\s+kutu\s+animasyonu(?:nu)?|"
        r"combo\s+animasyonu|"
        r"combo\s*box\s+animation)"
    )
    if re.match(rf"(?i)^{cmb}\s+(?:kapat|kes|kapa)$", t):
        return [("appearance_control", {"target": "comboanim", "action": "off"})]
    if re.match(rf"(?i)^{cmb}\s+(?:ac|aç)$", t):
        return [("appearance_control", {"target": "comboanim", "action": "on"})]
    if re.match(rf"(?i)^{cmb}(?:\s+durumu)?$", t):
        return [("appearance_control", {"target": "comboanim", "action": "on"})]
    tta = (
        r"(?:ipucu\s+animasyonu(?:nu)?|"
        r"ipucu\s+animasyonlar[iı]|"
        r"tooltip\s+animation)"
    )
    if re.match(rf"(?i)^{tta}\s+(?:kapat|kes|kapa)$", t):
        return [("appearance_control", {"target": "tooltipanim", "action": "off"})]
    if re.match(rf"(?i)^{tta}\s+(?:ac|aç)$", t):
        return [("appearance_control", {"target": "tooltipanim", "action": "on"})]
    if re.match(rf"(?i)^{tta}(?:\s+durumu)?$", t):
        return [("appearance_control", {"target": "tooltipanim", "action": "on"})]
    sf = (
        r"(?:se[cç]im\s+solmas[iı]|"
        r"se[cç]im\s+soldurma|"
        r"selection\s+fade)"
    )
    if re.match(rf"(?i)^{sf}\s+(?:kapat|kes|kapa)$", t):
        return [("appearance_control", {"target": "selfade", "action": "off"})]
    if re.match(rf"(?i)^{sf}\s+(?:ac|aç)$", t):
        return [("appearance_control", {"target": "selfade", "action": "on"})]
    if re.match(rf"(?i)^{sf}(?:\s+durumu)?$", t):
        return [("appearance_control", {"target": "selfade", "action": "on"})]
    sm = (
        r"(?:liste\s+yumusak\s+kayd[iı]rma|"
        r"yumusak\s+kayd[iı]rma|"
        r"smooth\s+scroll(?:ing)?)"
    )
    if re.match(rf"(?i)^{sm}\s+(?:kapat|kes|kapa)$", t):
        return [("appearance_control", {"target": "smoothscroll", "action": "off"})]
    if re.match(rf"(?i)^{sm}\s+(?:ac|aç)$", t):
        return [("appearance_control", {"target": "smoothscroll", "action": "on"})]
    if re.match(rf"(?i)^{sm}(?:\s+durumu)?$", t):
        return [("appearance_control", {"target": "smoothscroll", "action": "on"})]
    tf = (
        r"(?:ipucu\s+soldurma(?:y[iı])?|"
        r"ipucu\s+solmas[iı]|"
        r"tooltip\s+fade)"
    )
    if re.match(rf"(?i)^{tf}\s+(?:kapat|kes|kapa)$", t):
        return [("appearance_control", {"target": "tooltipfade", "action": "off"})]
    if re.match(rf"(?i)^{tf}\s+(?:ac|aç)$", t):
        return [("appearance_control", {"target": "tooltipfade", "action": "on"})]
    if re.match(rf"(?i)^{tf}(?:\s+durumu)?$", t):
        return [("appearance_control", {"target": "tooltipfade", "action": "on"})]
    mf = (
        r"(?:men[uü]\s+soldurma(?:y[iı])?|"
        r"men[uü]\s+solmas[iı]|"
        r"menu\s+fade)"
    )
    if re.match(rf"(?i)^{mf}\s+(?:kapat|kes|kapa)$", t):
        return [("appearance_control", {"target": "menufade", "action": "off"})]
    if re.match(rf"(?i)^{mf}\s+(?:ac|aç)$", t):
        return [("appearance_control", {"target": "menufade", "action": "on"})]
    if re.match(rf"(?i)^{mf}(?:\s+durumu)?$", t):
        return [("appearance_control", {"target": "menufade", "action": "on"})]
    fm = (
        r"(?:d[uü]z\s+men[uü]ler(?:[iı])?|"
        r"flat\s+menus?)"
    )
    if re.match(rf"(?i)^{fm}\s+(?:kapat|kes|kapa)$", t):
        return [("appearance_control", {"target": "flatmenu", "action": "off"})]
    if re.match(rf"(?i)^{fm}\s+(?:ac|aç)$", t):
        return [("appearance_control", {"target": "flatmenu", "action": "on"})]
    if re.match(rf"(?i)^{fm}(?:\s+durumu)?$", t):
        return [("appearance_control", {"target": "flatmenu", "action": "on"})]
    ca = (
        r"(?:pencere\s+i[cç]i\s+animasyon(?:u(?:nu)?)?|"
        r"client\s+area\s+animation)"
    )
    if re.match(rf"(?i)^{ca}\s+(?:kapat|kes|kapa)$", t):
        return [("appearance_control", {"target": "clientanim", "action": "off"})]
    if re.match(rf"(?i)^{ca}\s+(?:ac|aç)$", t):
        return [("appearance_control", {"target": "clientanim", "action": "on"})]
    if re.match(rf"(?i)^{ca}(?:\s+durumu)?$", t):
        return [("appearance_control", {"target": "clientanim", "action": "on"})]
    return None


def parse_notifications(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    if re.search(r"(?i)goster|göster", t):
        return None
    note = r"(?:(?:windows\s+)?bildirim(?:ler[iı])?)"
    if re.match(rf"(?i)^{note}\s+(?:kapat|kes|kapa)$", t):
        return [("notification_control", {"action": "off"})]
    if re.match(rf"(?i)^{note}\s+(?:ac|aç)$", t):
        return [("notification_control", {"action": "on"})]
    if re.match(rf"(?i)^{note}\s+durumu$", t):
        return [("notification_control", {"action": "get"})]
    return None


def parse_idle(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    if re.match(
        r"(?i)^(?:ekran(?:[iı])?\s+kapanmas[iı]n|"
        r"ekran(?:[iı])?\s+a[cç][iı]k\s+tut|"
        r"monit[oö]r(?:[uü])?\s+a[cç][iı]k\s+tut|"
        r"ekran(?:[iı])?\s+kapatma|"
        r"ekran(?:[iı])?\s+uyutma)$",
        t,
    ):
        return [("idle_control", {"target": "display", "action": "never"})]
    if re.match(
        r"(?i)^(?:varsay[iı]lan\s+ekran\s+zaman\s+as[iı]m[iı]|"
        r"ekran\s+zaman\s+as[iı]m[iı]\s+(?:ac|aç))$",
        t,
    ):
        return [("idle_control", {"target": "display", "action": "default"})]
    if re.match(r"(?i)^ekran\s+zaman\s+as[iı]m[iı](?:\s+durumu)?$", t):
        return [("idle_control", {"target": "display", "action": "get"})]
    if re.match(
        r"(?i)^(?:bilgisayar\s+uyumas[iı]n|pc\s+uyumas[iı]n|"
        r"asla\s+uyuma|uyku\s+kapanmas[iı]n)$",
        t,
    ):
        return [("idle_control", {"target": "sleep", "action": "never"})]
    if re.match(
        r"(?i)^(?:varsay[iı]lan\s+uyku\s+zaman\s+as[iı]m[iı]|"
        r"uyku\s+zaman\s+as[iı]m[iı]\s+(?:ac|aç))$",
        t,
    ):
        return [("idle_control", {"target": "sleep", "action": "default"})]
    if re.match(r"(?i)^uyku\s+zaman\s+as[iı]m[iı](?:\s+durumu)?$", t):
        return [("idle_control", {"target": "sleep", "action": "get"})]
    return None


def parse_gamemode(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    gm = r"(?:oyun\s+modu(?:nu)?|game\s+mode)"
    if re.match(rf"(?i)^{gm}\s+(?:kapat|kes|kapa)$", t):
        return [("gamemode_control", {"action": "off"})]
    if re.match(rf"(?i)^{gm}\s+(?:ac|aç)$", t):
        return [("gamemode_control", {"action": "on"})]
    if re.match(rf"(?i)^{gm}\s+durumu$", t):
        return [("gamemode_control", {"action": "get"})]
    if re.match(rf"(?i)^{gm}$", t):
        return [("gamemode_control", {"action": "on"})]
    return None


def parse_snippingkey(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    key = (
        r"(?:print\s*screen(?:\s+tu[sş]u)?(?:\s+kesme(?:\s+arac[iı])?)?|"
        r"ekran\s+al[iı]nt[iı]s[iı]\s+tu[sş]u|"
        r"print\s*screen\s+k[iı]rpma)"
    )
    if re.match(rf"(?i)^{key}\s+(?:kapat|kes|kapa)$", t):
        return [("snippingkey_control", {"action": "off"})]
    if re.match(rf"(?i)^{key}\s+(?:ac|aç)$", t):
        return [("snippingkey_control", {"action": "on"})]
    if re.match(rf"(?i)^{key}\s+durumu$", t):
        return [("snippingkey_control", {"action": "get"})]
    if re.match(rf"(?i)^{key}$", t):
        return [("snippingkey_control", {"action": "on"})]
    return None


def parse_storage_sense(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    st = r"(?:depolama\s+alg[iı]s[iı](?:n[iı])?|storage\s+sense)"
    if re.match(rf"(?i)^{st}\s+(?:kapat|kes|kapa)$", t):
        return [("storage_sense_control", {"action": "off"})]
    if re.match(rf"(?i)^{st}\s+(?:ac|aç)$", t):
        return [("storage_sense_control", {"action": "on"})]
    if re.match(rf"(?i)^{st}\s+durumu$", t):
        return [("storage_sense_control", {"action": "get"})]
    if re.match(rf"(?i)^{st}$", t):
        return [("storage_sense_control", {"action": "on"})]
    return None


def parse_rotation(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    rot = (
        r"(?:d[oö]nd[uü]rme\s+kilidi(?:ni)?|rotation\s+lock|"
        r"ekran(?:[iı])?\s+dondur(?:me)?(?:\s+kilidi)?)"
    )
    if re.match(rf"(?i)^{rot}\s+(?:kapat|kes|kapa)$", t):
        return [("rotation_control", {"action": "off"})]
    if re.match(rf"(?i)^{rot}\s+(?:ac|aç)$", t):
        return [("rotation_control", {"action": "on"})]
    if re.match(rf"(?i)^{rot}\s+durumu$", t):
        return [("rotation_control", {"action": "get"})]
    if re.match(rf"(?i)^{rot}$", t):
        return [("rotation_control", {"action": "on"})]
    return None


def parse_metered(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    mt = (
        r"(?:[oö]l[cç][uü]l[uü]\s+ba[gğ]lant[iı]|"
        r"wifi\s+kota(?:s[iı])?|kota\s+wifi|"
        r"metered\s+(?:wifi|connection))"
    )
    if re.match(rf"(?i)^{mt}\s+(?:kapat|kes|kapa)$", t):
        return [("metered_control", {"action": "off"})]
    if re.match(rf"(?i)^{mt}\s+(?:ac|aç)$", t):
        return [("metered_control", {"action": "on"})]
    if re.match(rf"(?i)^{mt}\s+durumu$", t):
        return [("metered_control", {"action": "get"})]
    if re.match(rf"(?i)^{mt}$", t):
        return [("metered_control", {"action": "on"})]
    return None


def parse_snap(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    sn = (
        r"(?:pencere\s+yapistirma|pencere\s+yapıştırma|"
        r"pencereleri\s+oturt|snap\s+pencereleri|"
        r"pencere\s+yakalama)"
    )
    if re.match(rf"(?i)^{sn}\s+(?:kapat|kes|kapa)$", t):
        return [("snap_control", {"action": "off"})]
    if re.match(rf"(?i)^{sn}\s+(?:ac|aç)$", t):
        return [("snap_control", {"action": "on"})]
    if re.match(rf"(?i)^{sn}\s+durumu$", t):
        return [("snap_control", {"action": "get"})]
    if re.match(rf"(?i)^{sn}$", t):
        return [("snap_control", {"action": "on"})]
    if re.match(r"(?i)^snap\s+(?:kapat|kes|kapa)$", t):
        return [("snap_control", {"action": "off"})]
    if re.match(r"(?i)^snap\s+(?:ac|aç)$", t):
        return [("snap_control", {"action": "on"})]
    return None


def parse_clockseconds(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    ck = (
        r"(?:saat\s+saniye(?:si(?:ni)?)?|saatte\s+saniye|"
        r"saniyeyi\s+goster|saniyeyi\s+göster|"
        r"show\s+seconds)"
    )
    if re.match(rf"(?i)^{ck}\s+(?:kapat|kes|kapa|gizle|hide)$", t):
        return [("clockseconds_control", {"action": "off"})]
    if re.match(rf"(?i)^{ck}\s+(?:ac|aç|goster|göster|show)$", t):
        return [("clockseconds_control", {"action": "on"})]
    if re.match(rf"(?i)^{ck}\s+durumu$", t):
        return [("clockseconds_control", {"action": "get"})]
    if re.match(rf"(?i)^{ck}$", t):
        return [("clockseconds_control", {"action": "on"})]
    if re.match(r"(?i)^saniyeyi\s+(?:gizle|kapat)$", t):
        return [("clockseconds_control", {"action": "off"})]
    return None


def parse_touchscreen(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    ts = r"(?:dokunmatik\s+ekran(?:[iı])?|touch\s*screen)"
    if re.match(rf"(?i)^{ts}\s+(?:kapat|kes|kapa)$", t):
        return [("touchscreen_control", {"action": "off"})]
    if re.match(rf"(?i)^{ts}\s+(?:ac|aç)$", t):
        return [("touchscreen_control", {"action": "on"})]
    if re.match(rf"(?i)^{ts}(?:\s+durumu)?$", t):
        return [("touchscreen_control", {"action": "get"})]
    return None


def parse_capture(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    cap = (
        r"(?:oyun\s+kayd[iı](?:n[iı])?|arkaplan\s+kayd[iı]|"
        r"game\s+dvr|xbox\s+kay[iı]t)"
    )
    if re.match(rf"(?i)^{cap}\s+(?:kapat|kes|kapa)$", t):
        return [("capture_control", {"action": "off"})]
    if re.match(rf"(?i)^{cap}\s+(?:ac|aç)$", t):
        return [("capture_control", {"action": "on"})]
    if re.match(rf"(?i)^{cap}\s+durumu$", t):
        return [("capture_control", {"action": "get"})]
    if re.match(rf"(?i)^{cap}$", t):
        return [("capture_control", {"action": "on"})]
    return None


def parse_mouseacc(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    acc = (
        r"(?:fare\s+ivmesi(?:ni)?|mouse\s+acceleration|"
        r"fare\s+h[iı]zland[iı]rma)"
    )
    if re.match(rf"(?i)^{acc}\s+(?:kapat|kes|kapa)$", t):
        return [("mouseacc_control", {"action": "off"})]
    if re.match(rf"(?i)^{acc}\s+(?:ac|aç)$", t):
        return [("mouseacc_control", {"action": "on"})]
    if re.match(rf"(?i)^{acc}\s+durumu$", t):
        return [("mouseacc_control", {"action": "get"})]
    if re.match(rf"(?i)^{acc}$", t):
        return [("mouseacc_control", {"action": "on"})]
    return None


def parse_pointerfx(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    van = (
        r"(?:yazarken\s+imle[cç]i(?:ni)?\s+gizle|"
        r"yazarken\s+i[sş]aret[cç]iyi(?:ni)?\s+gizle|"
        r"hide\s+pointer\s+while\s+typing)"
    )
    if re.match(rf"(?i)^{van}\s+(?:kapat|kes|kapa)$", t):
        return [("pointerfx_control", {"target": "vanish", "action": "off"})]
    if re.match(rf"(?i)^{van}\s+(?:ac|aç)$", t):
        return [("pointerfx_control", {"target": "vanish", "action": "on"})]
    if re.match(rf"(?i)^{van}(?:\s+durumu)?$", t):
        return [("pointerfx_control", {"target": "vanish", "action": "on"})]
    tr = (
        r"(?:fare\s+izi(?:ni)?|imle[cç]\s+izi(?:ni)?|"
        r"pointer\s+trails?)"
    )
    if re.match(rf"(?i)^{tr}\s+(?:kapat|kes|kapa)$", t):
        return [("pointerfx_control", {"target": "trails", "action": "off"})]
    if re.match(rf"(?i)^{tr}\s+(?:ac|aç)$", t):
        return [("pointerfx_control", {"target": "trails", "action": "on"})]
    if re.match(rf"(?i)^{tr}(?:\s+durumu)?$", t):
        return [("pointerfx_control", {"target": "trails", "action": "on"})]
    ina = (
        r"(?:arka\s+pencerede\s+kayd[iı]r(?:ma)?|"
        r"etkin\s+olmayan\s+pencerede\s+kayd[iı]r(?:ma)?|"
        r"inactive\s+scroll)"
    )
    if re.match(rf"(?i)^{ina}\s+(?:kapat|kes|kapa)$", t):
        return [("pointerfx_control", {"target": "inactive", "action": "off"})]
    if re.match(rf"(?i)^{ina}\s+(?:ac|aç)$", t):
        return [("pointerfx_control", {"target": "inactive", "action": "on"})]
    if re.match(rf"(?i)^{ina}(?:\s+durumu)?$", t):
        return [("pointerfx_control", {"target": "inactive", "action": "on"})]
    clk = (
        r"(?:t[iı]klama\s+kilidi(?:ni)?|"
        r"click\s*lock)"
    )
    if re.match(rf"(?i)^{clk}\s+(?:kapat|kes|kapa)$", t):
        return [("pointerfx_control", {"target": "clicklock", "action": "off"})]
    if re.match(rf"(?i)^{clk}\s+(?:ac|aç)$", t):
        return [("pointerfx_control", {"target": "clicklock", "action": "on"})]
    if re.match(rf"(?i)^{clk}(?:\s+durumu)?$", t):
        return [("pointerfx_control", {"target": "clicklock", "action": "on"})]
    swp = (
        r"(?:solak\s+(?:fare|mouse)|"
        r"fare\s+d[uü][gğ]melerini(?:\s+(?:de[gğ]i[sş]tir|ters\s+[cç]evir))?|"
        r"swap\s+mouse\s+buttons?)"
    )
    if re.match(rf"(?i)^{swp}\s+(?:kapat|kes|kapa)$", t):
        return [("pointerfx_control", {"target": "swap", "action": "off"})]
    if re.match(rf"(?i)^{swp}\s+(?:ac|aç)$", t):
        return [("pointerfx_control", {"target": "swap", "action": "on"})]
    if re.match(rf"(?i)^{swp}(?:\s+durumu)?$", t):
        return [("pointerfx_control", {"target": "swap", "action": "on"})]
    rev = (
        r"(?:do[gğ]al\s+kayd[iı]rma(?:y[iı])?|"
        r"(?:fare\s+)?tekerle[gğ]i(?:ni)?\s+ters(?:\s+[cç]evir)?|"
        r"reverse\s+scroll|natural\s+scroll)"
    )
    if re.match(rf"(?i)^{rev}\s+(?:kapat|kes|kapa)$", t):
        return [("pointerfx_control", {"target": "reverse", "action": "off"})]
    if re.match(rf"(?i)^{rev}\s+(?:ac|aç)$", t):
        return [("pointerfx_control", {"target": "reverse", "action": "on"})]
    if re.match(rf"(?i)^{rev}(?:\s+durumu)?$", t):
        return [("pointerfx_control", {"target": "reverse", "action": "on"})]
    sn = (
        r"(?:fare\s+sonar[iı](?:n[iı])?|"
        r"imleci\s+bul|"
        r"ctrl\s+ile\s+imle[cç]|"
        r"mouse\s+sonar)"
    )
    if re.match(rf"(?i)^{sn}\s+(?:kapat|kes|kapa)$", t):
        return [("pointerfx_control", {"target": "sonar", "action": "off"})]
    if re.match(rf"(?i)^{sn}\s+(?:ac|aç)$", t):
        return [("pointerfx_control", {"target": "sonar", "action": "on"})]
    if re.match(rf"(?i)^{sn}(?:\s+durumu)?$", t):
        return [("pointerfx_control", {"target": "sonar", "action": "on"})]
    hv = (
        r"(?:[uü]zerine\s+gelince\s+odakla|"
        r"fare\s+ile\s+odak|"
        r"pencere\s+[uü]zerine\s+odak|"
        r"active\s+window\s+tracking|"
        r"x[\s-]?mouse)"
    )
    if re.match(rf"(?i)^{hv}\s+(?:kapat|kes|kapa)$", t):
        return [("pointerfx_control", {"target": "hover", "action": "off"})]
    if re.match(rf"(?i)^{hv}\s+(?:ac|aç)$", t):
        return [("pointerfx_control", {"target": "hover", "action": "on"})]
    if re.match(rf"(?i)^{hv}(?:\s+durumu)?$", t):
        return [("pointerfx_control", {"target": "hover", "action": "on"})]
    cs = (
        r"(?:imle[cç]\s+g[oö]lgesi(?:ni)?|"
        r"cursor\s+shadow)"
    )
    if re.match(rf"(?i)^{cs}\s+(?:kapat|kes|kapa)$", t):
        return [("pointerfx_control", {"target": "cursorshadow", "action": "off"})]
    if re.match(rf"(?i)^{cs}\s+(?:ac|aç)$", t):
        return [("pointerfx_control", {"target": "cursorshadow", "action": "on"})]
    if re.match(rf"(?i)^{cs}(?:\s+durumu)?$", t):
        return [("pointerfx_control", {"target": "cursorshadow", "action": "on"})]
    return None


def parse_autoplay(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    ap = r"(?:otomatik\s+oynatma(?:y[iı])?|autoplay)"
    if re.match(rf"(?i)^{ap}\s+(?:kapat|kes|kapa)$", t):
        return [("autoplay_control", {"action": "off"})]
    if re.match(rf"(?i)^{ap}\s+(?:ac|aç)$", t):
        return [("autoplay_control", {"action": "on"})]
    if re.match(rf"(?i)^{ap}(?:\s+durumu)?$", t):
        return [("autoplay_control", {"action": "on"})]
    return None


def parse_mono(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t or re.search(r"(?i)ayarlar[iı]?", t):
        return None
    mo = r"(?:mono\s+ses(?:i)?|tek\s+kanal\s+ses(?:i)?|mono\s+audio)"
    if re.match(rf"(?i)^{mo}\s+(?:kapat|kes|kapa)$", t):
        return [("mono_control", {"action": "off"})]
    if re.match(rf"(?i)^{mo}\s+(?:ac|aç)$", t):
        return [("mono_control", {"action": "on"})]
    if re.match(rf"(?i)^{mo}(?:\s+durumu)?$", t):
        return [("mono_control", {"action": "on"})]
    return None


def parse_rename(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    m = re.match(
        r'(?i)(?:yeniden\s+adland[iı]r|adland[iı]r|rename)\s+"([^"]+)"\s+"([^"]+)"',
        t,
    )
    if m:
        return [("rename_path", {"path": _norm(m.group(1)), "new_name": _norm(m.group(2))})]
    m = re.match(
        r"(?i)(?:yeniden\s+adland[iı]r|adland[iı]r|rename)\s+(.+?)\s+(?:olarak|->|=>)\s+(.+)$",
        t,
    )
    if m:
        return [("rename_path", {"path": _norm(m.group(1)), "new_name": _norm(m.group(2))})]
    m = re.match(r"(?i)(?:yeniden\s+adland[iı]r|adland[iı]r|rename)\s+(\S+)\s+(\S+)$", t)
    if m:
        return [("rename_path", {"path": _norm(m.group(1)), "new_name": _norm(m.group(2))})]
    return None


def parse_power(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    if re.match(
        r"(?i)^(?:(?:bilgisayar[iı]y[iı]|pc['’]?yi|pc)\s+)?"
        r"(?:uykuya\s+al|uyku(?:ya)?|sleep)$",
        t,
    ):
        return [("sleep_workstation", {})]
    if re.match(
        r"(?i)^(?:(?:bilgisayar[iı]y[iı]|pc['’]?yi|pc)\s+)?"
        r"(?:hazirda\s+bekle|hazırda\s+bekle|hibernate)$",
        t,
    ):
        return [("hibernate_workstation", {})]
    if re.match(
        r"(?i)^(?:ekran[iı]|monit[oö]r[uü])\s+(?:kapat|kapa|off)$",
        t,
    ):
        return [("monitor_off", {})]
    if re.match(
        r"(?i)^(?:kapatmay[iı]\s+(?:iptal|durdur)|kapatmayi\s+iptal|"
        r"shutdown\s+(?:abort|cancel))$",
        t,
    ):
        return [("abort_shutdown", {})]
    if re.match(
        r"(?i)^(?:(?:bilgisayar[iı]?y?[iı]?|pc['’]?yi|sistemi)\s+)?"
        r"(?:yeniden\s+baslat|yeniden\s+başlat|restart)$",
        t,
    ):
        return [("restart_workstation", {})]
    if re.match(
        r"(?i)^(?:bilgisayar[iı]?y?[iı]?|pc['’]?yi|sistemi)\s+"
        r"(?:kapat|kapa)$"
        r"|^(?:pc\s+kapat|shutdown)$",
        t,
    ):
        return [("shutdown_workstation", {})]
    return None


def parse_reveal(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    m = re.match(
        r"(?i)^(?:klas(?:o|ö)rde\s+goster|klas(?:o|ö)rde\s+göster|"
        r"yerini\s+ac|yerini\s+aç|explorerda\s+goster|explorerda\s+göster)\s+(.+)$",
        t,
    )
    if m:
        return [("reveal_in_explorer", {"path": _resolve_show_folder(_norm(m.group(1)))})]
    m = re.match(
        r"(?i)^(.+?)\s+(?:klas(?:o|ö)rde\s+goster|klas(?:o|ö)rde\s+göster|"
        r"yerini\s+ac|yerini\s+aç)$",
        t,
    )
    if m:
        raw = _norm(m.group(1))
        if raw.lower() in {"bunu", "onu", "sunu", "şunu"}:
            return None
        return [("reveal_in_explorer", {"path": _resolve_show_folder(raw)})]
    return None


_APP_RE = r"(notepad|not\s*defteri|paint|word|excel|chrome|edge|vscode|code)"


def parse_open_with(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    m = re.match(rf"(?i)^{_APP_RE}\s+ile\s+(?:ac|aç|open)\s+(.+)$", t)
    if m:
        return [("open_with", {"app": _norm(m.group(1)), "path": _norm(m.group(2))})]
    m = re.match(rf"(?i)^(.+?)\s+{_APP_RE}\s+ile\s+(?:ac|aç|open)$", t)
    if m:
        raw = _norm(m.group(1))
        if raw.lower() in {"bunu", "onu", "sunu", "şunu"}:
            return None
        return [("open_with", {"path": raw, "app": _norm(m.group(2))})]
    return None


def parse_print(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    if re.match(r"(?i)^(?:yazdir|yazdır|print)$", t):
        return [("press_keys", {"keys": "ctrl+p"})]
    m = re.match(r"(?i)^(?:yazdir|yazdır|print)\s+(.+)$", t)
    if m:
        raw = _norm(m.group(1))
        if raw.lower() in {"bunu", "onu", "sunu", "şunu"}:
            return None
        return [("print_path", {"path": raw})]
    m = re.match(r"(?i)^(.+?)\s+(?:yazdir|yazdır|print)$", t)
    if m:
        raw = _norm(m.group(1))
        if raw.lower() in {"bunu", "onu", "sunu", "şunu"}:
            return None
        return [("print_path", {"path": raw})]
    return None


def parse_file_info(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    m = re.match(
        r"(?i)^(?:ozellikleri|özellikleri|boyutu|boyutunu)\s+(.+)$",
        t,
    )
    if m:
        raw = _norm(m.group(1))
        if raw.lower() in {"bunu", "onu", "sunu", "şunu"}:
            return None
        return [("file_info", {"path": raw})]
    m = re.match(
        r"(?i)^(.+?)\s+(?:ozellikleri|özellikleri|boyutu|boyutunu|bilgisi)$",
        t,
    )
    if m:
        raw = _norm(m.group(1))
        if raw.lower() in {"bunu", "onu", "sunu", "şunu", "sistem"}:
            return None
        return [("file_info", {"path": raw})]
    return None


def parse_clipboard_image(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    m = re.match(
        r"(?i)^(?:panodaki\s+(?:resmi|gorseli|görseli)|pano\s+resmi|"
        r"clipboard\s+image)\s+kaydet(?:\s+(.+))?$",
        t,
    )
    if not m:
        return None
    dest_raw = _norm(m.group(1) or "")
    dest = ""
    if dest_raw:
        low = dest_raw.lower()
        if "masa" in low or "desktop" in low:
            dest = resolve_path("masaustu")
        elif "indirilen" in low or "download" in low:
            dest = resolve_path("indirilenler")
        else:
            dest = dest_raw
    return [("save_clipboard_image", {"destination": dest})]


def parse_shortcut(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    m = re.match(
        r"(?i)^(?:masa[uü]st[uü]ne\s+)?k[iı]sayol(?:unu\s+olustur|unu\s+oluştur)?\s+(.+)$",
        t,
    )
    if m:
        raw = _norm(m.group(1))
        if raw.lower() in {"bunu", "onu", "sunu", "şunu"}:
            return None
        return [("create_shortcut", {"path": raw, "destination": ""})]
    m = re.match(
        r"(?i)^(.+?)\s+(?:masa[uü]st[uü]ne\s+)?k[iı]sayol(?:\s+olustur|\s+oluştur)?$",
        t,
    )
    if m:
        raw = _norm(m.group(1))
        if raw.lower() in {"bunu", "onu", "sunu", "şunu"}:
            return None
        return [("create_shortcut", {"path": raw, "destination": ""})]
    return None


_QUICK_APPS: tuple[tuple[str, str], ...] = (
    (
        r"(?i)^(?:g[oö]rev\s*y[oö]neticisi|task\s*mgr|taskmgr)(?:\s+(?:ac|aç|open))?$",
        "taskmgr",
    ),
    (r"(?i)^(?:hesap\s*makinesi|calculator)(?:\s+(?:ac|aç|open))?$", "calc"),
    (r"(?i)^(?:windows\s+)?ayarlar(?:[iı])?(?:\s+(?:ac|aç|open))?$", "ms-settings:"),
    (
        r"(?i)^(?:kamera|kameray[iı]|camera)(?:\s+(?:ac|aç|open))?$",
        "microsoft.windows.camera:",
    ),
    (r"(?i)^(?:takvim|takvimi|calendar)(?:\s+(?:ac|aç|open))?$", "outlookcal:"),
    (r"(?i)^(?:not\s*defteri|notepad)(?:\s+(?:ac|aç|open))?$", "notepad"),
    (r"(?i)^(?:paint)(?:\s+(?:ac|aç|open))?$", "mspaint"),
    (
        r"(?i)^(?:yapiskan\s+notlar|yapışkan\s+notlar|sticky\s+notes?)(?:\s+(?:ac|aç|open))?$",
        "stikynot:",
    ),
    (
        r"(?i)^(?:foto\s+uygulamas[iı]|photos?)(?:\s+(?:ac|aç|open))?$",
        "ms-photos:",
    ),
    (
        r"(?i)^(?:saat\s+uygulamas[iı]|alarmlar(?:[iı])?|kronometre)(?:\s+(?:ac|aç|open))?$",
        "ms-clock:",
    ),
    (r"(?i)^(?:posta|eposta|e-posta|mail)(?:\s+(?:ac|aç|open))?$", "outlookmail:"),
    (
        r"(?i)^(?:(?:windows\s+)?terminal|wt)(?:\s+(?:ac|aç|open))?$",
        "wt",
    ),
    (
        r"(?i)^(?:komut\s+sat[iı]r[iı]|cmd)(?:\s+(?:ac|aç|open))?$",
        "cmd",
    ),
    (
        r"(?i)^(?:powershell(?:\s+penceresi)?|windows\s+powershell)"
        r"(?:\s+(?:ac|aç|open))?$",
        "powershell",
    ),
    (
        r"(?i)^(?:denetim\s+masas[iı]|kontrol\s+paneli|control\s+panel)"
        r"(?:\s+(?:ac|aç|open))?$",
        "control",
    ),
    (
        r"(?i)^(?:cihaz\s+y[oö]neticisi|device\s+manager)"
        r"(?:\s+(?:ac|aç|open))?$",
        "devmgmt.msc",
    ),
    (
        r"(?i)^(?:(?:microsoft\s+)?word)(?:\s+(?:ac|aç|open))?$",
        "winword",
    ),
    (
        r"(?i)^(?:(?:microsoft\s+)?excel)(?:\s+(?:ac|aç|open))?$",
        "excel",
    ),
    (
        r"(?i)^(?:(?:microsoft\s+)?edge)(?:\s+(?:ac|aç|open))?$",
        "msedge",
    ),
    (r"(?i)^(?:spotify)(?:\s+(?:ac|aç|open))?$", "spotify"),
    (
        r"(?i)^(?:vscode|visual\s+studio\s+code)(?:\s+(?:ac|aç|open))?$",
        "code",
    ),
    (
        r"(?i)^(?:ses\s+kar[iı]s[iı]m[iı]|ses\s+mixer(?:i)?|volume\s+mixer)$",
        "sndvol",
    ),
    (
        r"(?i)^(?:b[uü]y[uü]te[cç]|magnifier|ekran\s+b[uü]y[uü]te[cç]i)$",
        "magnify",
    ),
    (r"(?i)^(?:whatsapp)(?:\s+(?:ac|aç|open))?$", "whatsapp:"),
    (r"(?i)^(?:telegram)(?:\s+(?:ac|aç|open))?$", "Telegram"),
    (r"(?i)^(?:discord)(?:\s+(?:ac|aç|open))?$", "Discord"),
    (
        r"(?i)^(?:(?:microsoft\s+)?teams)(?:\s+(?:ac|aç|open))?$",
        "msteams:",
    ),
    (
        r"(?i)^(?:onenote|one\s+note)(?:\s+(?:ac|aç|open))?$",
        "onenote:",
    ),
    (
        r"(?i)^(?:youtube)(?:\s+(?:ac|aç|open))?$",
        "https://www.youtube.com",
    ),
    (
        r"(?i)^(?:gmail)(?:\s+(?:ac|aç|open))?$",
        "https://mail.google.com",
    ),
    (
        r"(?i)^(?:harita(?:lar)?|google\s+maps|yol\s+tarifi)"
        r"(?:\s+(?:ac|aç|open))?$",
        "https://maps.google.com",
    ),
    (
        r"(?i)^(?:instagram)(?:\s+(?:ac|aç|open))?$",
        "https://www.instagram.com",
    ),
    (
        r"(?i)^(?:netflix)(?:\s+(?:ac|aç|open))?$",
        "https://www.netflix.com",
    ),
    (
        r"(?i)^(?:chatgpt|chat\s+gpt)(?:\s+(?:ac|aç|open))?$",
        "https://chatgpt.com",
    ),
    (
        r"(?i)^(?:twitter)(?:\s+(?:ac|aç|open))?$",
        "https://x.com",
    ),
    (
        r"(?i)^(?:windows\s+magaza|windows\s+mağaza|microsoft\s+store)"
        r"(?:\s+(?:ac|aç|open))?$",
        "ms-windows-store:",
    ),
    (
        r"(?i)^(?:windows\s+guncelleme(?:si)?|windows\s+güncelleme(?:si)?|"
        r"guncelleme\s+kontrol(?:u|ü)?)(?:\s+(?:ac|aç|open))?$",
        "ms-settings:windowsupdate",
    ),
    (
        r"(?i)^(?:ses\s+ayarlar[iı])(?:\s+(?:ac|aç|open))?$",
        "ms-settings:sound",
    ),
    (
        r"(?i)^(?:ekran\s+ayarlar[iı]|goruntu\s+ayarlar[iı]|görüntü\s+ayarları)"
        r"(?:\s+(?:ac|aç|open))?$",
        "ms-settings:display",
    ),
    (
        r"(?i)^(?:bluetooth\s+ayarlar[iı])(?:\s+(?:ac|aç|open))?$",
        "ms-settings:bluetooth",
    ),
    (
        r"(?i)^(?:ag\s+ayarlar[iı]|ağ\s+ayarları|internet\s+ayarlar[iı])"
        r"(?:\s+(?:ac|aç|open))?$",
        "ms-settings:network",
    ),
    (
        r"(?i)^(?:ekran\s+klavyesi|ekran\s+klavye|osk)(?:\s+(?:ac|aç|open))?$",
        "osk",
    ),
    (
        r"(?i)^(?:disk\s+temizligi|disk\s+temizliği|cleanmgr)"
        r"(?:\s+(?:ac|aç|open))?$",
        "cleanmgr",
    ),
    (
        r"(?i)^(?:kaynak\s+izleyici|resource\s+monitor)"
        r"(?:\s+(?:ac|aç|open))?$",
        "resmon",
    ),
    (
        r"(?i)^(?:gece\s+isigi|gece\s+ışığı|mavi\s+isik|mavi\s+ışık|"
        r"night\s+light)\s+ayarlar[iı](?:\s+(?:ac|aç|open))?$",
        "ms-settings:nightlight",
    ),
    (
        r"(?i)^(?:odak\s+ayarlar[iı]|focus\s+assist)"
        r"(?:\s+(?:ac|aç|open))?$",
        "ms-settings:quiethours",
    ),
    (
        r"(?i)^(?:olay\s+goruntuleyici|olay\s+görüntüleyici|event\s+viewer)"
        r"(?:\s+(?:ac|aç|open))?$",
        "eventvwr",
    ),
    (
        r"(?i)^(?:windows\s+hizmetleri|hizmetler(?:i)?\s+yoneticisi|"
        r"hizmetler(?:i)?\s+yöneticisi)(?:\s+(?:ac|aç|open))?$",
        "services.msc",
    ),
    (
        r"(?i)^(?:(?:windows\s+)?gorev\s+zamanlayic[iı]s[iı]|"
        r"(?:windows\s+)?görev\s+zamanlayıcısı)(?:\s+(?:ac|aç|open))?$",
        "taskschd.msc",
    ),
    (
        r"(?i)^(?:google)(?:\s+(?:ac|aç|open))?$",
        "https://www.google.com",
    ),
    (
        r"(?i)^(?:trendyol)(?:\s+(?:ac|aç|open))?$",
        "https://www.trendyol.com",
    ),
    (
        r"(?i)^(?:hepsiburada|hepsi\s+burada)(?:\s+(?:ac|aç|open))?$",
        "https://www.hepsiburada.com",
    ),
    (
        r"(?i)^(?:sahibinden)(?:\s+(?:ac|aç|open))?$",
        "https://www.sahibinden.com",
    ),
    (
        r"(?i)^(?:klavye\s+ayarlar[iı])(?:\s+(?:ac|aç|open))?$",
        "ms-settings:keyboard",
    ),
    (
        r"(?i)^(?:fare\s+ayarlar[iı]|mouse\s+ayarlar[iı])"
        r"(?:\s+(?:ac|aç|open))?$",
        "ms-settings:mousetouchpad",
    ),
    (
        r"(?i)^(?:g[uü][cç]\s+ayarlar[iı]|pil\s+ayarlar[iı]|"
        r"g[uü][cç]\s+ve\s+uyku)(?:\s+(?:ac|aç|open))?$",
        "ms-settings:powersleep",
    ),
    (
        r"(?i)^(?:pil\s+tasarrufu\s+ayarlar[iı]|"
        r"enerji\s+tasarrufu\s+ayarlar[iı])(?:\s+(?:ac|aç|open))?$",
        "ms-settings:batterysaver",
    ),
    (
        r"(?i)^(?:(?:yak[iı]ndan\s+paylas(?:im)?|yakin\s+paylasim)"
        r"\s+ayarlar[iı])(?:\s+(?:ac|aç|open))?$",
        "ms-settings:crossdevice",
    ),
    (
        r"(?i)^(?:ucak\s+modu\s+ayarlar[iı]|uçak\s+modu\s+ayarlar[iı])"
        r"(?:\s+(?:ac|aç|open))?$",
        "ms-settings:network-airplanemode",
    ),
    (
        r"(?i)^(?:pano\s+ayarlar[iı]|clipboard\s+settings)"
        r"(?:\s+(?:ac|aç|open))?$",
        "ms-settings:clipboard",
    ),
    (
        r"(?i)^(?:klasor\s+ayarlar[iı]|klasör\s+ayarları|"
        r"gezgin\s+ayarlar[iı]|klasor\s+secenekleri)"
        r"(?:\s+(?:ac|aç|open))?$",
        "control folders",
    ),
    (
        r"(?i)^(?:saat\s+ayarlar[iı]|tarih\s+(?:ve\s+)?saat"
        r"(?:\s+ayarlar[iı])?)(?:\s+(?:ac|aç|open))?$",
        "ms-settings:dateandtime",
    ),
    (
        r"(?i)^(?:depolama(?:\s+ayarlar[iı])?|"
        r"depolama\s+alg[iı]s[iı]\s+ayarlar[iı])"
        r"(?:\s+(?:ac|aç|open))?$",
        "ms-settings:storagesense",
    ),
    (
        r"(?i)^(?:varsay[iı]lan\s+uygulamalar|varsay[iı]lanlar)"
        r"(?:\s+(?:ac|aç|open))?$",
        "ms-settings:defaultapps",
    ),
    (
        r"(?i)^(?:(?:sistem\s+|pc\s+|bilgisayar\s+)?hakk[iı]nda)"
        r"(?:\s+(?:ac|aç|open))?$",
        "ms-settings:about",
    ),
    (
        r"(?i)^(?:disk\s+y[oö]netimi|diskmgmt)(?:\s+(?:ac|aç|open))?$",
        "diskmgmt.msc",
    ),
    (
        r"(?i)^(?:(?:microsoft\s+)?powerpoint|power\s*point)"
        r"(?:\s+(?:ac|aç|open))?$",
        "powerpnt",
    ),
    (
        r"(?i)^(?:zoom)(?:\s+(?:ac|aç|open))?$",
        "zoom",
    ),
    (
        r"(?i)^(?:outlook)(?:\s+(?:ac|aç|open))?$",
        "outlookmail:",
    ),
    (
        r"(?i)^(?:facebook)(?:\s+(?:ac|aç|open))?$",
        "https://www.facebook.com",
    ),
    (
        r"(?i)^(?:tiktok|tik\s+tok)(?:\s+(?:ac|aç|open))?$",
        "https://www.tiktok.com",
    ),
    (
        r"(?i)^(?:wikipedia|vikipedi)(?:\s+(?:ac|aç|open))?$",
        "https://tr.wikipedia.org",
    ),
    (
        r"(?i)^(?:n11)(?:\s+(?:ac|aç|open))?$",
        "https://www.n11.com",
    ),
    (
        r"(?i)^(?:dil\s+ayarlar[iı]|b[oö]lge\s+ayarlar[iı]|"
        r"dil\s+ve\s+b[oö]lge)(?:\s+(?:ac|aç|open))?$",
        "ms-settings:regionlanguage",
    ),
    (
        r"(?i)^(?:gizlilik(?:\s+ayarlar[iı])?)(?:\s+(?:ac|aç|open))?$",
        "ms-settings:privacy",
    ),
    (
        r"(?i)^(?:kamera\s+ayarlar[iı]|kamera\s+gizliligi)(?:\s+(?:ac|aç|open))?$",
        "ms-settings:privacy-webcam",
    ),
    (
        r"(?i)^(?:mikrofon\s+ayarlar[iı]|mikrofon\s+gizliligi)(?:\s+(?:ac|aç|open))?$",
        "ms-settings:privacy-microphone",
    ),
    (
        r"(?i)^(?:konum\s+ayarlar[iı]|konum\s+gizliligi)(?:\s+(?:ac|aç|open))?$",
        "ms-settings:privacy-location",
    ),
    (
        r"(?i)^(?:hesap\s+ayarlar[iı]|windows\s+hesaplar[iı]|hesaplar)"
        r"(?:\s+(?:ac|aç|open))?$",
        "ms-settings:accounts",
    ),
    (
        r"(?i)^(?:yaz[iı]c[iı]lar(?:\s+ayarlar[iı])?|"
        r"yaz[iı]c[iı]\s+ayarlar[iı])(?:\s+(?:ac|aç|open))?$",
        "ms-settings:printers",
    ),
    (
        r"(?i)^(?:baslang[iı][cç]\s+uygulamalar[iı]|startup\s+apps?)"
        r"(?:\s+(?:ac|aç|open))?$",
        "ms-settings:startupapps",
    ),
    (
        r"(?i)^(?:performans\s+izleyici|perfmon)"
        r"(?:\s+(?:ac|aç|open))?$",
        "perfmon",
    ),
    (
        r"(?i)^(?:sistem\s+yap[iı]land[iı]rmas[iı]|msconfig)"
        r"(?:\s+(?:ac|aç|open))?$",
        "msconfig",
    ),
    (
        r"(?i)^(?:firefox)(?:\s+(?:ac|aç|open))?$",
        "firefox",
    ),
    (
        r"(?i)^(?:skype)(?:\s+(?:ac|aç|open))?$",
        "skype:",
    ),
    (
        r"(?i)^(?:steam)(?:\s+(?:ac|aç|open))?$",
        "steam",
    ),
    (
        r"(?i)^(?:vlc)(?:\s+(?:ac|aç|open))?$",
        "vlc",
    ),
    (
        r"(?i)^(?:linkedin|linked\s*in)(?:\s+(?:ac|aç|open))?$",
        "https://www.linkedin.com",
    ),
    (
        r"(?i)^(?:amazon(?:\s+tr)?)(?:\s+(?:ac|aç|open))?$",
        "https://www.amazon.com.tr",
    ),
    (
        r"(?i)^(?:yemeksepeti|yemek\s+sepeti)(?:\s+(?:ac|aç|open))?$",
        "https://www.yemeksepeti.com",
    ),
    (
        r"(?i)^(?:reddit)(?:\s+(?:ac|aç|open))?$",
        "https://www.reddit.com",
    ),
    (
        r"(?i)^(?:windows\s+g[uü]venli[gğ]i|defender|"
        r"windows\s+defender)(?:\s+(?:ac|aç|open))?$",
        "ms-settings:windowsdefender",
    ),
    (
        r"(?i)^(?:bildirim\s+ayarlar[iı])(?:\s+(?:ac|aç|open))?$",
        "ms-settings:notifications",
    ),
    (
        r"(?i)^(?:kolay\s+eri[sş]im)(?:\s+(?:ac|aç|open))?$",
        "ms-settings:easeofaccess",
    ),
    (
        r"(?i)^(?:anlatici\s+ayarlar[iı]|anlatıcı\s+ayarları|"
        r"narrator\s+ayarlar[iı])(?:\s+(?:ac|aç|open))?$",
        "ms-settings:easeofaccess-narrator",
    ),
    (
        r"(?i)^(?:y[uü]ksek\s+kontrast\s+ayarlar[iı]|"
        r"high\s+contrast\s+ayarlar[iı])(?:\s+(?:ac|aç|open))?$",
        "ms-settings:easeofaccess-highcontrast",
    ),
    (
        r"(?i)^(?:b[uü]y[uü]te[cç]\s+ayarlar[iı]|magnifier\s+ayarlar[iı])"
        r"(?:\s+(?:ac|aç|open))?$",
        "ms-settings:easeofaccess-magnifier",
    ),
    (
        r"(?i)^(?:renk\s+filtresi\s+ayarlar[iı]|color\s+filter\s+ayarlar[iı])"
        r"(?:\s+(?:ac|aç|open))?$",
        "ms-settings:easeofaccess-colorfilter",
    ),
    (
        r"(?i)^(?:g[oö]rev\s+[cç]ubu[gğ]u\s+ayarlar[iı]|taskbar\s+ayarlar[iı])"
        r"(?:\s+(?:ac|aç|open))?$",
        "ms-settings:taskbar",
    ),
    (
        r"(?i)^(?:wifi\s+ayarlar[iı]|wi-?fi\s+ayarlar[iı])"
        r"(?:\s+(?:ac|aç|open))?$",
        "ms-settings:network-wifi",
    ),
    (
        r"(?i)^(?:chrome|google\s+chrome)(?:\s+(?:ac|aç|open))?$",
        "chrome",
    ),
    (
        r"(?i)^(?:uzak\s+masa[uü]st[uü]|remote\s+desktop|mstsc)"
        r"(?:\s+(?:ac|aç|open))?$",
        "mstsc",
    ),
    (
        r"(?i)^(?:obs(?:\s+studio)?)(?:\s+(?:ac|aç|open))?$",
        "obs",
    ),
    (
        r"(?i)^(?:karakter\s+haritas[iı]|charmap)(?:\s+(?:ac|aç|open))?$",
        "charmap",
    ),
    (
        r"(?i)^(?:twitch)(?:\s+(?:ac|aç|open))?$",
        "https://www.twitch.tv",
    ),
    (
        r"(?i)^(?:pinterest)(?:\s+(?:ac|aç|open))?$",
        "https://www.pinterest.com",
    ),
    (
        r"(?i)^(?:github|git\s+hub)(?:\s+(?:ac|aç|open))?$",
        "https://github.com",
    ),
    (
        r"(?i)^(?:google\s+drive|drive)(?:\s+(?:ac|aç|open))?$",
        "https://drive.google.com",
    ),
    (
        r"(?i)^(?:copilot|microsoft\s+copilot)(?:\s+(?:ac|aç|open))?$",
        "https://copilot.microsoft.com",
    ),
    (
        r"(?i)^(?:gemini)(?:\s+(?:ac|aç|open))?$",
        "https://gemini.google.com",
    ),
    (
        r"(?i)^(?:canva)(?:\s+(?:ac|aç|open))?$",
        "https://www.canva.com",
    ),
    (
        r"(?i)^(?:opera)(?:\s+(?:ac|aç|open))?$",
        "opera",
    ),
    (
        r"(?i)^(?:ntv)(?:\s+(?:ac|aç|open))?$",
        "https://www.ntv.com.tr",
    ),
    (
        r"(?i)^(?:google\s+(?:photos|fotograflar|fotoğraflar))"
        r"(?:\s+(?:ac|aç|open))?$",
        "https://photos.google.com",
    ),
)


def parse_quick_app(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    for pat, target in _QUICK_APPS:
        if re.match(pat, t):
            return [("open_app", {"target": target})]
    return None


def parse_empty_temp(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if re.search(
        r"(?i)(?:gecici|geçici|temp)\s+(?:dosyalar[iı](?:n[iı])?\s+)?(?:sil|temizle|bosalt|boşalt)",
        t,
    ) or re.match(r"(?i)^(?:temp\s+temizle|temp\s+sil)$", t):
        return [("empty_temp", {})]
    return None


def parse_disk(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    if re.match(
        r"(?i)^(?:disk(?:\s+(?:durumu|alani|alanı|boslugu|boşluğu))?|"
        r"bos\s+alan|boş\s+alan)$",
        t,
    ):
        return [("disk_usage", {})]
    m = re.match(r"(?i)^disk(?:\s+(?:durumu|alani|alanı))?\s+(.+)$", t)
    if m:
        raw = _norm(m.group(1))
        if raw.lower() not in {"part", "partt", "partı"}:
            return [("disk_usage", {"path": raw})]
    return None


def parse_copy_text(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    m = re.match(
        r"(?i)^(?:(?:icerigi|içeriği|icerigini|içeriğini|metni|metnini)\s+kopyala|"
        r"panoya\s+kopyala)\s+(.+)$",
        t,
    )
    if m:
        raw = _norm(m.group(1))
        if raw.lower() not in {"bunu", "onu", "sunu", "şunu"}:
            return [("copy_text_clipboard", {"path": raw})]
    m = re.match(
        r"(?i)^(.+?)\s+(?:icerigini|içeriğini|metnini)\s+kopyala$",
        t,
    )
    if m:
        raw = _norm(m.group(1))
        if raw.lower() not in {"bunu", "onu", "sunu", "şunu", "icerigi", "içeriği"}:
            return [("copy_text_clipboard", {"path": raw})]
    return None


def parse_mkdir(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    m = re.match(r"(?i)^(?:mkdir|create\s+dir|create\s+folder)\s+(.+)$", t)
    if m:
        return [("create_dir", {"path": _norm(m.group(1))})]
    m = re.match(
        r"(?i)^(?:yeni\s+)?klas(?:o|ö)r\s+(?:olustur|oluştur|yap)\s+(.+)$",
        t,
    )
    if m:
        return [("create_dir", {"path": _resolve_show_folder(m.group(1))})]
    m = re.match(r"(?i)^yeni\s+klas(?:o|ö)r\s+(.+)$", t)
    if m:
        return [("create_dir", {"path": _resolve_show_folder(m.group(1))})]
    m = re.match(
        r"(?i)^(.+?)(?:nde|nda|[dt][ea])\s+(?:yeni\s+)?klas(?:o|ö)r\s+"
        r"(?:olustur|oluştur|yap)\s+(.+)$",
        t,
    )
    if m:
        parent = _resolve_show_folder(m.group(1))
        name = Path(_norm(m.group(2))).name
        if not name or name in {".", ".."}:
            return None
        return [("create_dir", {"path": str(Path(parent) / name)})]
    return None


def parse_search(instruction: str) -> list[tuple[str, dict]] | None:
    t = instruction.strip().rstrip("?.!")
    m = re.match(
        r"(?i)^(?:windows\s+ara|program\s+ara|uygulama(?:y[iı])?\s+ara|"
        r"baslat\s+ara|başlat\s+ara)\s+(.+)$",
        t,
    )
    if m:
        q = _norm(m.group(1))
        if q and q.lower() not in {"menusu", "menüsü"}:
            return [("start_menu_search", {"query": q})]
    m = re.match(
        r"(?i)^(?:ara|search)\s+(.+?)\s+(?:in|içinde|icinde|klasör|klasor)\s+(.+)$",
        t,
    )
    if m:
        return [("search_files", {"query": _norm(m.group(1)), "root": _norm(m.group(2))})]
    m = re.match(
        r"(?i)^(indirilenlerde|indirilenlerdeki|downloadsta|downloads['’]?ta|"
        r"masa[uü]st[uü]nde|desktop['’]?te|"
        r"resimlerde|picturesta|"
        r"videolarda|videosta|"
        r"muzikte|müzikte|musicte|"
        r"tempte|gecicede|geçicide|appdata['’]?da)\s+"
        r"(?:ara|bul)\s+(.+)$",
        t,
    )
    if m:
        folder = _folder_alias(m.group(1))
        return [
            (
                "search_files",
                {"query": _norm(m.group(2)), "root": resolve_path(folder)},
            )
        ]
    m = re.match(
        r"(?i)^(?:dosya\s+ara|dosyayi\s+ara|dosyayı\s+ara|bul)\s+(.+)$",
        t,
    )
    if m:
        return [("search_files", {"query": _norm(m.group(1)), "root": str(Path.home())})]
    m = re.match(r"(?i)^(?:ara|search)\s+(.+)$", t)
    if m:
        return [("search_files", {"query": _norm(m.group(1)), "root": str(Path.home())})]
    return None


def parse_pointer(instruction: str) -> list[tuple[str, dict]] | None:
    """Fare/klavye — kaydir, tikla, yaz, tus."""
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    m = re.match(r"(?i)^(?:cift|çift)\s+t[iı]kla\s+(.+)$", t)
    if m:
        return [("click_text", {"text": _norm(m.group(1)), "button": "left", "clicks": 2})]
    m = re.match(r"(?i)^(?:sag|sağ)\s+t[iı]kla\s+(.+)$", t)
    if m:
        return [("click_text", {"text": _norm(m.group(1)), "button": "right"})]
    m = re.match(r"(?i)^(?:ekranda\s+)?t[iı]kla\s+(.+)$", t)
    if m:
        return [("click_text", {"text": _norm(m.group(1))})]
    if re.match(
        r"(?i)^(?:asagi(?:ya)?\s+kaydir|aşağı(?:ya)?\s+kaydır|"
        r"kaydir\s+asagi|asagi\s+in|aşağı\s+in)$",
        t,
    ):
        return [("mouse_scroll", {"amount": -5})]
    if re.match(
        r"(?i)^(?:yukari(?:ya)?\s+kaydir|yukarı(?:ya)?\s+kaydır|"
        r"kaydir\s+yukari|yukari\s+cik|yukarı\s+çık)$",
        t,
    ):
        return [("mouse_scroll", {"amount": 5})]
    if re.match(r"(?i)^(?:asagi|aşağı)$", t):
        return [("mouse_scroll", {"amount": -5})]
    if re.match(r"(?i)^(?:yukari|yukarı)$", t):
        return [("mouse_scroll", {"amount": 5})]
    if re.match(r"(?i)^(?:sayfa\s+asagi|sayfa\s+aşağı)$", t):
        return [("press_keys", {"keys": "pagedown"})]
    if re.match(r"(?i)^(?:sayfa\s+yukari|sayfa\s+yukarı)$", t):
        return [("press_keys", {"keys": "pageup"})]
    m = re.match(r"(?i)^(?:klavyeden\s+yaz|ekrana\s+yaz|type)\s+(.+)$", t)
    if m:
        return [("type_text", {"text": m.group(1).strip()})]
    key_map = (
        (
            r"(?i)^(?:masaustun[uü]\s+goster|masaüstünü\s+göster|show\s+desktop|"
            r"masaustune\s+gec|masaüstüne\s+geç)$",
            "win+d",
        ),
        (
            r"(?i)^(?:gorev\s+gorunumu|görev\s+görünümü|"
            r"gorev\s+gorunumunu\s+ac|görev\s+görünümünü\s+aç|task\s+view)$",
            "win+tab",
        ),
        (
            r"(?i)^(?:sonraki\s+masa[uü]st[uü]|diger\s+masa[uü]st[uü]|diğer\s+masaüstü)$",
            "win+ctrl+right",
        ),
        (r"(?i)^(?:onceki\s+masa[uü]st[uü]|önceki\s+masaüstü)$", "win+ctrl+left"),
        (r"(?i)^(?:yeni\s+masa[uü]st[uü])$", "win+ctrl+d"),
        (r"(?i)^(?:sanal\s+masa[uü]st[uü]n[uü]\s+kapat)$", "win+ctrl+f4"),
        (r"(?i)^(?:bildirimler|bildirim\s+merkezi)$", "win+n"),
        (
            r"(?i)^(?:guc\s+kullanici\s+menusu|güç\s+kullanıcı\s+menüsü|"
            r"win\s*\+?\s*x)$",
            "win+x",
        ),
        (r"(?i)^(?:widget(?:ler)?|ogeler|öğeler)$", "win+w"),
        (r"(?i)^(?:hizli\s+ayarlar|hızlı\s+ayarlar|eylem\s+merkezi)$", "win+a"),
        (r"(?i)^(?:emoji(?:\s+paneli)?|ifade\s+paneli)$", "win+."),
        (
            r"(?i)^(?:kesit\s+al|ekran\s+kesiti|kirpma\s+araci|kırpma\s+aracı|"
            r"snip(?:ping)?)$",
            "win+shift+s",
        ),
        (
            r"(?i)^(?:ekran\s+kaydi|ekran\s+kaydı|kayit\s+baslat|kayıt\s+başlat|"
            r"kaydi\s+durdur|kaydı\s+durdur)$",
            "win+alt+r",
        ),
        (
            r"(?i)^(?:oyun\s+cubugu|oyun\s+çubuğu|game\s+bar|xbox\s+cubugu|"
            r"xbox\s+çubuğu)$",
            "win+g",
        ),
        (r"(?i)^(?:dosya\s+gezgini|gezgini\s+ac|gezgini\s+aç)$", "win+e"),
        (r"(?i)^(?:yinele|ileri\s+al|ctrl\s*\+?\s*y)$", "ctrl+y"),
        (
            r"(?i)^(?:sekmeyi\s+geri\s+ac|sekmeyi\s+geri\s+aç|kapanan\s+sekmeyi\s+ac)$",
            "ctrl+shift+t",
        ),
        (r"(?i)^(?:yeni\s+pencere)$", "ctrl+n"),
        (r"(?i)^(?:gizli\s+(?:pencere|sekme)|incognito)$", "ctrl+shift+n"),
        (r"(?i)^(?:yer\s+imleri|favoriler)$", "ctrl+shift+o"),
        (
            r"(?i)^(?:yer\s+imi\s+cubugu|yer\s+imi\s+çubuğu|favori\s+cubugu|"
            r"favori\s+çubuğu)$",
            "ctrl+shift+b",
        ),
        (
            r"(?i)^(?:sayfa\s+gecmisi|sayfa\s+geçmişi|tarayici\s+gecmisi|"
            r"tarayıcı\s+geçmişi)$",
            "ctrl+h",
        ),
        (r"(?i)^(?:favorilere\s+ekle)$", "ctrl+d"),
        (r"(?i)^(?:indirme\s+listesi|tarayici\s+indirmeleri|tarayıcı\s+indirmeleri)$", "ctrl+j"),
        (r"(?i)^(?:sola\s+yasla|pencereyi\s+sola|sola\s+hizala|yarim\s+sola)$", "win+left"),
        (
            r"(?i)^(?:saga\s+yasla|sağa\s+yasla|pencereyi\s+saga|pencereyi\s+sağa|"
            r"saga\s+hizala|sağa\s+hizala|yarim\s+saga|yarim\s+sağa)$",
            "win+right",
        ),
        (r"(?i)^(?:pencereyi\s+(?:kapla|buyut|büyüt)|ekran[iı]\s+kapla)$", "win+up"),
        (
            r"(?i)^(?:pencereyi\s+(?:kucult|küçült)|eski\s+haline(?:\s+getir)?|"
            r"pencereyi\s+geri\s+yukle|pencereyi\s+geri\s+yükle)$",
            "win+down",
        ),
        (
            r"(?i)^(?:diger\s+ekrana|diğer\s+ekrana|diger\s+monitore|diğer\s+monitöre|"
            r"sonraki\s+ekran)$",
            "win+shift+right",
        ),
        (r"(?i)^(?:onceki\s+ekran|önceki\s+ekran)$", "win+shift+left"),
        (r"(?i)^(?:projeksiyon|yansit|yansıt|win\s*\+?\s*p)$", "win+p"),
        (r"(?i)^(?:kablosuz\s+ekran|ekrana\s+baglan|ekrana\s+bağlan|miracast)$", "win+k"),
        (r"(?i)^(?:pencereyi\s+kapat|aktif\s+pencereyi\s+kapat|alt\s*\+?\s*f4)$", "alt+f4"),
        (
            r"(?i)^(?:ust\s+klas(?:o|ö)r|üst\s+klasör|ust\s+dizine(?:\s+cik)?|"
            r"üst\s+dizine(?:\s+çık)?|bir\s+ust(?:\s+klas(?:o|ö)r)?|"
            r"bir\s+üst(?:\s+klasör)?)$",
            "alt+up",
        ),
        (
            r"(?i)^(?:(?:seciliyi\s+|seçiliyi\s+)?ozellikler(?:i)?|"
            r"(?:seciliyi\s+|seçiliyi\s+)?özellikler(?:i)?|"
            r"ozellikleri\s+goster|özellikleri\s+göster)$",
            "alt+enter",
        ),
        (
            r"(?i)^(?:seciliyi\s+(?:yeniden\s+)?adland[iı]r|"
            r"seçiliyi\s+(?:yeniden\s+)?adlandır|adi\s+duzenle|adı\s+düzenle|"
            r"f2)$",
            "f2",
        ),
        (
            r"(?i)^(?:seciliyi\s+sil|seçiliyi\s+sil|seciliyi\s+cop\s+at|"
            r"seçiliyi\s+çöp\s+at)$",
            "delete",
        ),
        (r"(?i)^(?:satir\s+basi|satır\s+başı|basa\s+git|başa\s+git)$", "home"),
        (r"(?i)^(?:satir\s+sonu|satır\s+sonu)$", "end"),
        (r"(?i)^(?:kopyala)$", "ctrl+c"),
        (r"(?i)^(?:enter(?:['’]?a)?\s+bas|enter|giris(?:\s+tusu(?:na)?)?\s+bas)$", "enter"),
        (r"(?i)^(?:escape|esc)$", "escape"),
        (r"(?i)^(?:tab(?:['’]?a)?\s+bas|sekme|sonraki(?:\s+alan)?)$", "tab"),
        (r"(?i)^(?:onceki(?:\s+alan)?|önceki(?:\s+alan)?|shift\s*\+?\s*tab)$", "shift+tab"),
        (r"(?i)^(?:yapistir|yapıştır|ctrl\s*\+?\s*v)$", "ctrl+v"),
        (r"(?i)^(?:secimi\s+kopyala|kopyala\s+secimi|ctrl\s*\+?\s*c)$", "ctrl+c"),
        (r"(?i)^(?:geri\s+al|ctrl\s*\+?\s*z)$", "ctrl+z"),
        (r"(?i)^(?:geri\s+sil|backspace)$", "backspace"),
        (r"(?i)^(?:alt\s*tab|pencereler\s+arasi|pencereler\s+arası)$", "alt+tab"),
        (r"(?i)^(?:bosluk|boşluk|oynat|duraklat|space)$", "space"),
        (r"(?i)^(?:sola|sol\s+ok)$", "left"),
        (r"(?i)^(?:saga|sağa|sag\s+ok|sağ\s+ok)$", "right"),
        (r"(?i)^(?:geri\s+git|geri\s+don|geri\s+dön)$", "alt+left"),
        (r"(?i)^(?:ileri\s+git|ileri)$", "alt+right"),
        (r"(?i)^(?:ana\s+sayfa|homepage)$", "alt+home"),
        (r"(?i)^(?:yeni\s+sekme|sekme\s+ac|sekme\s+aç)$", "ctrl+t"),
        (r"(?i)^(?:sonraki\s+sekme|sekme\s+ileri)$", "ctrl+tab"),
        (r"(?i)^(?:onceki\s+sekme|önceki\s+sekme)$", "ctrl+shift+tab"),
        (r"(?i)^(?:t[uü]m\s+sekmeleri\s+kapat|sekmelerin\s+hepsini\s+kapat)$", "ctrl+shift+w"),
        (r"(?i)^(?:sekmeyi\s+kapat|sekme\s+kapat)$", "ctrl+w"),
        (r"(?i)^(?:adres\s+cubugu|adres\s+çubuğu|adresi\s+sec|adresi\s+seç)$", "ctrl+l"),
        (r"(?i)^(?:zorla\s+yenile|sert\s+yenile|hard\s+refresh)$", "ctrl+f5"),
        (r"(?i)^(?:yenile|sayfayi\s+yenile|sayfayı\s+yenile)$", "f5"),
        (r"(?i)^(?:tam\s+ekran)$", "f11"),
        (r"(?i)^(?:gelistirici\s+araclari|geliştirici\s+araçları|f12)$", "f12"),
        (r"(?i)^(?:farkli\s+kaydet|farklı\s+kaydet|save\s+as)$", "ctrl+shift+s"),
        (r"(?i)^(?:kaydet|dosyayi\s+kaydet|dosyayı\s+kaydet|ctrl\s*\+?\s*s)$", "ctrl+s"),
        (r"(?i)^(?:kalin\s+yap|kalın\s+yap|yazi\s+kalin|yazı\s+kalın|bold)$", "ctrl+b"),
        (r"(?i)^(?:italik(?:\s+yap)?|italic)$", "ctrl+i"),
        (r"(?i)^(?:alti\s+ciz|altı\s+çiz|altini\s+ciz|altını\s+çiz|underline)$", "ctrl+u"),
        (r"(?i)^(?:yaziyi\s+ortala|yazıyı\s+ortala|ortala)$", "ctrl+e"),
        (r"(?i)^(?:tumunu\s+sec|tümünü\s+seç|hepsini\s+sec)$", "ctrl+a"),
        (r"(?i)^(?:sayfada\s+bul|ctrl\s*\+?\s*f)$", "ctrl+f"),
        (r"(?i)^(?:kes|ctrl\s*\+?\s*x)$", "ctrl+x"),
        (
            r"(?i)^(?:yakinlastirmayi\s+sifirla|yakınlaştırmayı\s+sıfırla|"
            r"zoom\s+sifirla|zoom\s+sıfırla)$",
            "ctrl+0",
        ),
        (r"(?i)^(?:yakinlastir|yakınlaştır)$", "ctrl+="),
        (r"(?i)^(?:uzaklastir|uzaklaştır)$", "ctrl+-"),
        (r"(?i)^(?:yeni\s+satir|yeni\s+satır)$", "enter"),
        (
            r"(?i)^(?:baslat\s+menusu|başlat\s+menüsü|baslat\s+menusunu\s+ac|"
            r"windows\s+tusu|windows\s+tuşu)$",
            "win",
        ),
        (
            r"(?i)^(?:calistir\s+penceresi|çalıştır\s+penceresi|"
            r"win\s*\+?\s*r)$",
            "win+r",
        ),
        (r"(?i)^(?:calistir|çalıştır)$", "win+r"),
        (
            r"(?i)^(?:pencere\s+duzeni|pencere\s+düzeni|snap(?:\s+ayarlari)?|"
            r"win\s*\+?\s*z)$",
            "win+z",
        ),
    )
    for pat, keys in key_map:
        if re.match(pat, t):
            return [("press_keys", {"keys": keys})]
    return None


_RETRY_RE = re.compile(r"(?i)^(tekrar(?:\s+et)?|yeniden(?:\s+dene)?|bir daha|aynisini yap)\s*$")

_ORDINALS = {
    "ilk": 0,
    "birinci": 0,
    "ikinci": 1,
    "ucuncu": 2,
    "üçüncü": 2,
    "dorduncu": 3,
    "dördüncü": 3,
    "besinci": 4,
    "beşinci": 4,
    "sonuncu": -1,
    "son": -1,
}


_FOLLOW_VERB = (
    r"(ac|aç|open|goster|göster|oku|read|sil|delete|"
    r"zipla|zip['’]?le|cikar|çıkar|unzip|kopyala|yedekle|yazdir|yazdır|"
    r"k[iı]sayol)"
)


def is_retry_instruction(instruction: str) -> bool:
    return bool(_RETRY_RE.match(instruction.strip().rstrip("?.!")))


def is_followup_phrase(instruction: str) -> bool:
    t = instruction.strip().rstrip("?.!")
    if re.match(rf"(?i)^(?:bunu|onu|sunu|şunu)\s+{_FOLLOW_VERB}$", t):
        return True
    if re.match(
        rf"(?i)^\d+\s*[\.)]\s*(?:yi|yı|yu|yü|sini)?\s*{_FOLLOW_VERB}$",
        t,
    ):
        return True
    if re.match(
        rf"(?i)^(ilk|birinci|ikinci|ucuncu|üçüncü|dorduncu|dördüncü|"
        rf"besinci|beşinci|sonuncu|son)"
        rf"(?:ini|yi|yı|yu|yü|sunu|sünü|unu)?\s*{_FOLLOW_VERB}$",
        t,
    ):
        return True
    if re.match(
        r"(?i)^(?:bunu|onu|sunu|şunu|"
        r"ilk|birinci|ikinci|ucuncu|üçüncü|dorduncu|dördüncü|"
        r"besinci|beşinci|sonuncu|son|"
        r"\d+\s*[\.)])"
        r"(?:ini|yi|yı|yu|yü|sunu|sünü|unu|sini)?\s+"
        r"(?:(?:icerigini|içeriğini|metnini)\s+kopyala|panoya\s+kopyala)$",
        t,
    ):
        return True
    if re.search(
        r"(?i)(?:masaustune|masaüstüne|desktop['’]?e|indirilenlere)\s+"
        r"(?:kopyala|tasi|taşı|k[iı]sayol)$",
        t,
    ):
        return True
    if re.match(
        r"(?i)^(?:kopyala|tasi|taşı|k[iı]sayol)\s+"
        r"(?:masaustune|masaüstüne|desktop['’]?e|indirilenlere)$",
        t,
    ):
        return True
    if re.search(r"(?i)yeniden\s+adland", t):
        return True
    if re.match(
        r"(?i)^(?:bunu|onu|sunu|şunu|"
        r"ilk|birinci|ikinci|ucuncu|üçüncü|dorduncu|dördüncü|"
        r"besinci|beşinci|sonuncu|son)"
        r"(?:ini|yi|yı|yu|yü|sunu|sünü|unu)?\s+.+\s+yap$",
        t,
    ):
        return True
    if re.search(
        r"(?i)(?:klas(?:o|ö)rde\s+goster|klas(?:o|ö)rde\s+göster|"
        r"yerini\s+ac|yerini\s+aç|explorerda\s+goster|yolunu\s+kopyala|yolu\s+kopyala)",
        t,
    ):
        return True
    if re.search(r"(?i)\s+ile\s+(?:ac|aç)$", t) and re.search(
        rf"(?i){_APP_RE}",
        t,
    ):
        return True
    if re.search(r"(?i)(?:ozellikleri|özellikleri|boyutu)$", t):
        return True
    return False


def _item_path(item: dict) -> str:
    return str(item.get("path") or item.get("name") or "")


def _dest_alias(word: str) -> str:
    w = word.lower()
    if "masa" in w or "desktop" in w:
        return "masaustu"
    return "indirilenler"


def _copy_to_alias(src: str, alias: str) -> list[tuple[str, dict]]:
    dest_dir = resolve_path(alias)
    dest = str(Path(dest_dir) / Path(src).name)
    return [("copy_path", {"source": src, "destination": dest})]


def _move_to_alias(src: str, alias: str) -> list[tuple[str, dict]]:
    dest_dir = resolve_path(alias)
    dest = str(Path(dest_dir) / Path(src).name)
    return [("move_path", {"source": src, "destination": dest})]


def _tools_for_verb(verb: str, path: str) -> list[tuple[str, dict]]:
    v = verb.lower().replace("\u2019", "").replace("'", "")
    if v in {"ac", "aç", "open", "goster", "göster"}:
        return [("open_app", {"target": path})]
    if v in {"oku", "read"}:
        return [("read_file", {"path": path})]
    if v in {"sil", "delete"}:
        return [("delete_path", {"path": path})]
    if v in {"zipla", "ziple"}:
        return [("zip_path", {"path": path})]
    if v in {"cikar", "çıkar", "unzip"}:
        return [("unzip_path", {"path": path})]
    if v in {"kopyala", "yedekle"}:
        return [("duplicate_path", {"path": path})]
    if v in {"yazdir", "yazdır"}:
        return [("print_path", {"path": path})]
    if v in {"kisayol", "kısayol"}:
        return [("create_shortcut", {"path": path, "destination": ""})]
    return []


def parse_followup(
    instruction: str,
    items: list[dict] | None = None,
    last_path: str | None = None,
) -> list[tuple[str, dict]] | None:
    """Onceki liste/dosyaya atif: ikinciyi ac/oku/sil, bunu masaustune tasi."""
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    items = list(items or [])

    m = re.match(rf"(?i)^(?:bunu|onu|sunu|şunu)\s+{_FOLLOW_VERB}$", t)
    if m:
        if not last_path:
            return None
        verb = m.group(1)
        if (
            verb.lower()
            in {
                "sil",
                "delete",
                "oku",
                "read",
                "kopyala",
                "yedekle",
                "yazdir",
                "yazdır",
                "kisayol",
                "kısayol",
            }
            and items
        ):
            p = Path(last_path)
            if not p.suffix:
                return None
        return _tools_for_verb(verb, last_path)

    m = re.match(
        rf"(?i)^(\d+)\s*[\.)]\s*(?:yi|yı|yu|yü|sini)?\s+{_FOLLOW_VERB}$",
        t,
    )
    if m and items:
        idx = int(m.group(1)) - 1
        if 0 <= idx < len(items):
            return _tools_for_verb(m.group(2), _item_path(items[idx]))
        return None

    m = re.match(
        rf"(?i)^(ilk|birinci|ikinci|ucuncu|üçüncü|dorduncu|dördüncü|"
        rf"besinci|beşinci|sonuncu|son)"
        rf"(?:ini|yi|yı|yu|yü|sunu|sünü|unu)?\s+{_FOLLOW_VERB}$",
        t,
    )
    if m and items:
        idx = _ORDINALS.get(m.group(1).lower(), 0)
        if idx < 0:
            item = items[idx]
        elif idx < len(items):
            item = items[idx]
        else:
            return None
        return _tools_for_verb(m.group(2), _item_path(item))

    m = re.match(
        r"(?i)^(?:bunu|onu|sunu|şunu)\s+"
        r"(?:(?:icerigini|içeriğini|metnini)\s+kopyala|panoya\s+kopyala)$",
        t,
    )
    if m:
        if not last_path:
            return None
        if items:
            p = Path(last_path)
            if not p.suffix:
                return None
        return [("copy_text_clipboard", {"path": last_path})]
    m = re.match(
        r"(?i)^(ilk|birinci|ikinci|ucuncu|üçüncü|dorduncu|dördüncü|"
        r"besinci|beşinci|sonuncu|son)"
        r"(?:ini|yi|yı|yu|yü|sunu|sünü|unu)?\s+"
        r"(?:(?:icerigini|içeriğini|metnini)\s+kopyala|panoya\s+kopyala)$",
        t,
    )
    if m and items:
        idx = _ORDINALS.get(m.group(1).lower(), 0)
        if idx < 0:
            item = items[idx]
        elif idx < len(items):
            item = items[idx]
        else:
            return None
        return [("copy_text_clipboard", {"path": _item_path(item)})]

    m = re.match(
        r"(?i)^(?:(?:bunu|onu|sunu|şunu)\s+)?"
        r"(masaustune|masaüstüne|desktop['’]?e|indirilenlere)\s+"
        r"(kopyala|tasi|taşı|k[iı]sayol)$",
        t,
    ) or re.match(
        r"(?i)^(kopyala|tasi|taşı|k[iı]sayol)\s+"
        r"(masaustune|masaüstüne|desktop['’]?e|indirilenlere)$",
        t,
    )
    if m and last_path:
        a, b = m.group(1).lower(), m.group(2).lower()
        if a in {"kopyala", "tasi", "taşı", "kisayol", "kısayol"}:
            verb, destw = a, b
        else:
            destw, verb = a, b
        alias = _dest_alias(destw)
        if verb in {"kisayol", "kısayol"}:
            return [
                (
                    "create_shortcut",
                    {"path": last_path, "destination": resolve_path(alias)},
                )
            ]
        if verb in {"tasi", "taşı"}:
            return _move_to_alias(last_path, alias)
        return _copy_to_alias(last_path, alias)

    m = re.match(
        r"(?i)^(?:bunu|onu|sunu|şunu)\s+"
        r"(?:klas(?:o|ö)rde\s+goster|klas(?:o|ö)rde\s+göster|"
        r"yerini\s+ac|yerini\s+aç|explorerda\s+goster|explorerda\s+göster)$",
        t,
    )
    if m and last_path:
        if items:
            p = Path(last_path)
            if not p.suffix:
                return None
        return [("reveal_in_explorer", {"path": last_path})]
    m = re.match(
        r"(?i)^(ilk|birinci|ikinci|ucuncu|üçüncü|dorduncu|dördüncü|"
        r"besinci|beşinci|sonuncu|son)"
        r"(?:ini|yi|yı|yu|yü|sunu|sünü|unu)?\s+"
        r"(?:klas(?:o|ö)rde\s+goster|klas(?:o|ö)rde\s+göster|"
        r"yerini\s+ac|yerini\s+aç)$",
        t,
    )
    if m and items:
        idx = _ORDINALS.get(m.group(1).lower(), 0)
        if idx < 0:
            item = items[idx]
        elif idx < len(items):
            item = items[idx]
        else:
            return None
        return [("reveal_in_explorer", {"path": _item_path(item)})]
    m = re.match(
        r"(?i)^(?:(?:bunu|onu|sunu|şunu)\s+)?(?:yolunu|yolu)\s+kopyala$",
        t,
    )
    if m and last_path:
        if items:
            p = Path(last_path)
            if not p.suffix:
                return None
        return [("copy_path_clipboard", {"path": last_path})]
    m = re.match(
        r"(?i)^(ilk|birinci|ikinci|ucuncu|üçüncü|dorduncu|dördüncü|"
        r"besinci|beşinci|sonuncu|son)"
        r"(?:ini|yi|yı|yu|yü|sunu|sünü|unu)?\s+(?:yolunu|yolu)\s+kopyala$",
        t,
    )
    if m and items:
        idx = _ORDINALS.get(m.group(1).lower(), 0)
        if idx < 0:
            item = items[idx]
        elif idx < len(items):
            item = items[idx]
        else:
            return None
        return [("copy_path_clipboard", {"path": _item_path(item)})]

    m = re.match(
        rf"(?i)^(?:bunu|onu|sunu|şunu)\s+{_APP_RE}\s+ile\s+(?:ac|aç|open)$",
        t,
    )
    if m and last_path:
        if items:
            p = Path(last_path)
            if not p.suffix:
                return None
        return [("open_with", {"path": last_path, "app": _norm(m.group(1))})]
    m = re.match(
        rf"(?i)^(ilk|birinci|ikinci|ucuncu|üçüncü|dorduncu|dördüncü|"
        rf"besinci|beşinci|sonuncu|son)"
        rf"(?:ini|yi|yı|yu|yü|sunu|sünü|unu)?\s+{_APP_RE}\s+ile\s+(?:ac|aç|open)$",
        t,
    )
    if m and items:
        idx = _ORDINALS.get(m.group(1).lower(), 0)
        if idx < 0:
            item = items[idx]
        elif idx < len(items):
            item = items[idx]
        else:
            return None
        return [("open_with", {"path": _item_path(item), "app": _norm(m.group(2))})]
    m = re.match(rf"(?i)^{_APP_RE}\s+ile\s+(?:ac|aç|open)$", t)
    if m and last_path:
        if items:
            p = Path(last_path)
            if not p.suffix:
                return None
        return [("open_with", {"path": last_path, "app": _norm(m.group(1))})]
    m = re.match(
        r"(?i)^(?:bunu|onu|sunu|şunu)\s+(?:ozellikleri|özellikleri|boyutu)$",
        t,
    )
    if m and last_path:
        if items:
            p = Path(last_path)
            if not p.suffix:
                return None
        return [("file_info", {"path": last_path})]
    m = re.match(
        r"(?i)^(ilk|birinci|ikinci|ucuncu|üçüncü|dorduncu|dördüncü|"
        r"besinci|beşinci|sonuncu|son)"
        r"(?:ini|yi|yı|yu|yü|sunu|sünü|unu)?\s+(?:ozellikleri|özellikleri|boyutu)$",
        t,
    )
    if m and items:
        idx = _ORDINALS.get(m.group(1).lower(), 0)
        if idx < 0:
            item = items[idx]
        elif idx < len(items):
            item = items[idx]
        else:
            return None
        return [("file_info", {"path": _item_path(item)})]

    m = re.match(
        r"(?i)^(?:bunu|onu|sunu|şunu)\s+(?:yeniden\s+adland[iı]r|adland[iı]r)\s+(.+)$",
        t,
    )
    if m and last_path:
        if items:
            p = Path(last_path)
            if not p.suffix:
                return None
        return [("rename_path", {"path": last_path, "new_name": _norm(m.group(1))})]
    m = re.match(r"(?i)^(?:bunu|onu|sunu|şunu)\s+(.+?)\s+yap$", t)
    if m and last_path:
        name = _norm(m.group(1))
        if name.lower() in {"ac", "aç", "sil", "oku", "open", "delete"}:
            return None
        if items:
            p = Path(last_path)
            if not p.suffix:
                return None
        return [("rename_path", {"path": last_path, "new_name": name})]
    m = re.match(
        r"(?i)^(ilk|birinci|ikinci|ucuncu|üçüncü|dorduncu|dördüncü|"
        r"besinci|beşinci|sonuncu|son)"
        r"(?:ini|yi|yı|yu|yü|sunu|sünü|unu)?\s+"
        r"(?:yeniden\s+adland[iı]r|adland[iı]r)\s+(.+)$",
        t,
    )
    if m and items:
        idx = _ORDINALS.get(m.group(1).lower(), 0)
        if idx < 0:
            item = items[idx]
        elif idx < len(items):
            item = items[idx]
        else:
            return None
        return [("rename_path", {"path": _item_path(item), "new_name": _norm(m.group(2))})]
    m = re.match(
        r"(?i)^(ilk|birinci|ikinci|ucuncu|üçüncü|dorduncu|dördüncü|"
        r"besinci|beşinci|sonuncu|son)"
        r"(?:ini|yi|yı|yu|yü|sunu|sünü|unu)?\s+(.+?)\s+yap$",
        t,
    )
    if m and items:
        name = _norm(m.group(2))
        if name.lower() in {"ac", "aç", "sil", "oku", "open", "delete"}:
            return None
        idx = _ORDINALS.get(m.group(1).lower(), 0)
        if idx < 0:
            item = items[idx]
        elif idx < len(items):
            item = items[idx]
        else:
            return None
        return [("rename_path", {"path": _item_path(item), "new_name": name})]

    m = re.match(rf"(?i)^(.+?)\s+{_FOLLOW_VERB}$", t)
    if m and items:
        needle = _norm(m.group(1)).lower()
        if needle in {"bunu", "onu", "sunu", "şunu"}:
            return None
        for it in items:
            name = str(it.get("name") or "").lower()
            stem = Path(name).stem.lower()
            if needle == name or needle == stem or (len(needle) >= 3 and name.startswith(needle)):
                return _tools_for_verb(m.group(2), _item_path(it))
    return None


def parse_intent(instruction: str) -> list[tuple[str, dict]] | None:
    """Dogal dil: 'X nedir', 'X hakkinda', 'chrome ac' — tarif degil, arac."""
    t = instruction.strip().rstrip("?.! ")
    if not t:
        return None
    web_q = parse_web_query(t)
    if web_q:
        return [("web_research", {"query": web_q})]

    if re.search(r"(?i)hava\s+durumu", t) and len(t) < 80:
        return [("web_research", {"query": t})]

    m = re.match(r"(?i)^(?:cevir|çevir|translate)\s+(.+)$", t)
    if m:
        return [("web_research", {"query": f"{_norm(m.group(1))} ceviri"})]

    m = re.match(
        r"(?i)^(indirilenler[iı]?|downloads|masa[uü]st[uü](?:n[uü])?|desktop|"
        r"belgeler[iı]?|documents|resimler[iı]?|pictures|"
        r"videolar[iı]?|videos|muzik|müzik|music|"
        r"temp|gecici|geçici|appdata)\s+(listele|goster|göster|ac|aç|open)$",
        t,
    )
    if m:
        path = resolve_path(_folder_alias(m.group(1)))
        act = m.group(2).lower()
        if act in ("ac", "aç", "open"):
            return [("open_app", {"target": path})]
        return [("list_dir", {"path": path})]

    m = re.match(
        r"(?i)^(.+?)\s+klas(?:o|ö)r(?:[uü]n[uü]|[uü])\s+(?:ac|aç|open)$",
        t,
    )
    if m:
        return [("open_app", {"target": _resolve_show_folder(m.group(1))})]

    m = re.match(r"(?i)^(.+?)\s+(?:nedir|kimdir|ne\s+demek)$", t)
    if m:
        q = _norm(m.group(1))
        if len(q) >= 2 and q.lower() not in _INTENT_STOP:
            return [("web_research", {"query": q})]

    m = re.match(
        r"(?i)^(.+?)\s+hakk[iı]nda(?:\s+(?:bilgi|bilgi\s+ver|anlat|ara))?$",
        t,
    )
    if m:
        q = _norm(m.group(1))
        if len(q) >= 2 and q.lower() not in _INTENT_STOP:
            return [("web_research", {"query": q})]

    m = re.match(
        r"(?i)^(?:l[uü]tfen\s+)?(.+?)(?:['’][yıiuü])?\s+"
        r"(?:ac|aç|open|baslat|başlat)(?:ar\s+m[iı]s[iı]n)?$",
        t,
    )
    if m:
        target = _norm(m.group(1))
        if target.lower() not in {"dosya", "klasor", "klasör", "pencere", "bunu", "onu"}:
            return [("open_app", {"target": target})]
    return None


def parse_direct(instruction: str) -> list[tuple[str, dict]] | None:
    """Ollama yokken basit Turkce/Ingilizce talimatlari araca cevirir."""
    t = instruction.strip()
    low = t.lower()
    recursive_hint = bool(_RECURSIVE_HINT_RE.search(t))

    # ps: / powershell:
    m = re.match(r"(?i)(?:ps|powershell)\s*:\s*(.+)", t)
    if m:
        return [("run_powershell", {"command": m.group(1).strip()})]

    # cmd:
    m = re.match(r"(?i)cmd\s*:\s*(.+)", t)
    if m:
        return [("run_cmd", {"command": m.group(1).strip()})]

    # ac / open
    m = re.match(r"(?i)(?:ac|aç|open)\s+(.+)", t)
    if m:
        return [("open_app", {"target": _resolve_show_folder(_norm(m.group(1)))})]

    if re.search(r"(?i)pencere(?:leri)?\s+listele|listele\s+pencere", t):
        return [("list_windows", {})]

    # listele / list
    m = re.match(r"(?i)(?:listele|list)\s+(.+)", t)
    if m:
        raw = _strip_recursive_hint(_norm(m.group(1)))
        return [
            (
                "list_dir",
                {
                    "path": resolve_path(raw),
                    "recursive": recursive_hint,
                },
            ),
        ]

    for fn in (
        parse_media,
        parse_brightness,
        parse_pointer,
        parse_display,
        parse_explorer,
        parse_a11y,
        parse_taskbar,
        parse_volume,
        parse_playback,
        parse_wifi,
        parse_theme,
        parse_bluetooth,
        parse_nightlight,
        parse_focus,
        parse_privacy,
        parse_energy,
        parse_touchpad,
        parse_hotspot,
        parse_powerplan,
        parse_appearance,
        parse_notifications,
        parse_idle,
        parse_gamemode,
        parse_snippingkey,
        parse_storage_sense,
        parse_rotation,
        parse_metered,
        parse_snap,
        parse_clockseconds,
        parse_touchscreen,
        parse_capture,
        parse_mouseacc,
        parse_pointerfx,
        parse_autoplay,
        parse_mono,
    ):
        got = fn(t)
        if got:
            return got

    show = parse_show_folder(t)
    if show:
        return [
            (
                "list_dir",
                {
                    "path": _resolve_show_folder(show),
                    "recursive": recursive_hint,
                },
            )
        ]

    for fn in (
        parse_latest_open,
        parse_power,
        parse_close_window,
        parse_window_cmd,
        parse_archive,
        parse_rename,
        parse_reveal,
        parse_clipboard_image,
        parse_open_with,
        parse_print,
        parse_file_info,
        parse_shortcut,
        parse_quick_app,
    ):
        got = fn(t)
        if got:
            return got
    tmpc = parse_empty_temp(t)
    if tmpc:
        return tmpc
    disk = parse_disk(t)
    if disk:
        return disk
    copyt = parse_copy_text(t)
    if copyt:
        return copyt

    if re.match(
        r"(?i)^(?:pil|batarya|sarj|şarj)(?:\s+durumu|\s+ne\s+kadar|\s+kac|\s+kaç)?$",
        t.strip().rstrip("?.!"),
    ):
        return [("battery_status", {})]

    if re.search(
        r"(?i)(?:bilgisayar[iı]y[iı]\s+kilitle|bilgisayar[iı]?\s+kilitle|"
        r"ekran[iı]?\s+kilitle|oturumu\s+kilitle|(?:pc|windows)\s+kilitle)",
        t,
    ):
        return [("lock_workstation", {})]

    if re.search(r"(?i)geri\s+d[oö]n[uü][sş][uü]m.*bo[sş]alt|recycle.*empty", t):
        return [("empty_recycle_bin", {})]
    if re.search(r"(?i)geri\s+d[oö]n[uü][sş][uü]m|cop\s+kutusu|recycle\s*bin", t) and re.search(
        r"(?i)\b(?:ac|aç|open|goster|göster)\b", t
    ):
        return [("open_app", {"target": "shell:RecycleBinFolder"})]

    # oku / read
    if re.match(
        r"(?i)^(?:secimi\s+oku|seçimi\s+oku|seciliyi\s+oku|seçiliyi\s+oku|"
        r"secili\s+metni\s+oku|seçili\s+metni\s+oku)$",
        t.strip().rstrip("?.!"),
    ):
        return [("read_selection", {})]
    if re.match(
        r"(?i)^(?:panoyu\s+oku|oku\s+panoyu|oku\s+pano|panodaki\s+metni\s+oku)$",
        t.strip().rstrip("?.!"),
    ):
        return [("clipboard_read", {})]
    m = re.match(r"(?i)(?:oku|read)\s+(.+)", t)
    if m:
        return [("read_file", {"path": _norm(m.group(1))})]

    # tasi / move — ayirici veya tirnakli yol gerekli (bosluklu yollar icin)
    m = re.match(
        r'(?i)(?:tasi|taşı|move)\s+"([^"]+)"\s+"([^"]+)"',
        t,
    )
    if m:
        return [("move_path", {"source": _norm(m.group(1)), "destination": _norm(m.group(2))})]
    m = re.match(r"(?i)(?:tasi|taşı|move)\s+(.+?)\s+(?:to|->|=>| 'ye |'a | e )\s*(.+)", t)
    if m:
        return [("move_path", {"source": _norm(m.group(1)), "destination": _norm(m.group(2))})]

    # kopyala / copy
    m = re.match(
        r'(?i)(?:kopyala|copy)\s+"([^"]+)"\s+"([^"]+)"',
        t,
    )
    if m:
        return [("copy_path", {"source": _norm(m.group(1)), "destination": _norm(m.group(2))})]
    m = re.match(r"(?i)(?:kopyala|copy)\s+(.+?)\s+(?:to|->|=>| 'ye |'a | e )\s*(.+)", t)
    if m:
        return [("copy_path", {"source": _norm(m.group(1)), "destination": _norm(m.group(2))})]
    m = re.match(r"(?i)^(?:kopyala|yedekle|kopyasini\s+al|kopyasını\s+al)\s+(.+)$", t)
    if m:
        return [("duplicate_path", {"path": _norm(m.group(1))})]

    # sil / delete
    m = re.match(r"(?i)(?:sil|delete)\s+(.+)", t)
    if m:
        return [("delete_path", {"path": _norm(m.group(1))})]

    # internet arastirma (yazim hatasi: interneete / internete) — dosya arasindan once
    web_q = parse_web_query(t)
    if web_q:
        return [("web_research", {"query": web_q})]

    # ara / search
    searched = parse_search(t)
    if searched:
        return searched

    # klasor olustur
    made = parse_mkdir(t)
    if made:
        return made

    # yaz / write
    m = re.match(r"(?i)(?:yaz|write)\s+(.+?)\s+(?:into|to|dosyaya|->)\s+(.+)", t, re.S)
    if m:
        return [("write_file", {"path": _norm(m.group(2)), "content": m.group(1)})]

    # hatirla / remember
    m = re.match(r"(?i)(?:hatirla|hatırla|remember)\s+(.+?)\s*=\s*(.+)", t)
    if m:
        return [("remember", {"key": _norm(m.group(1)), "value": _norm(m.group(2))})]

    m = re.match(r"(?i)(?:bildirim\s+goster|bildirim\s+göster|notify)\s+(.+)", t)
    if m:
        return [("notify", {"message": _norm(m.group(1))})]
    if re.search(r"(?i)baslangica\s+ekle|windows\s+ile\s+baslat|oturumda\s+baslat", t):
        mode = "daemon" if "daemon" in low else "ui"
        return [("enable_startup", {"mode": mode})]
    if re.search(r"(?i)baslangictan\s+kaldir|baslangictan\s+kaldır|oturumdan\s+kaldir", t):
        return [("disable_startup", {})]
    if re.search(r"(?i)baslangic\s+durumu|startup\s+status", t):
        return [("startup_status", {})]

    if "sistem bilg" in low or "system info" in low:
        return [("system_info", {})]

    if "surec" in low or "process" in low:
        return [("get_processes", {"top": 15})]

    if "pano" in low or "clipboard" in low:
        m = re.match(
            r"(?i)(?:panoyu\s+izle|izle\s+pano|izle\s+clipboard)\s+(?:icin|için|ile)\s+(.+)",
            t,
        )
        if m:
            return [("watch_clipboard", {"instruction": _norm(m.group(1))})]
        if re.search(r"(?i)gecmisini\s+sil|gecmisi\s+sil|history\s+clear", t):
            return [("clipboard_clear_history", {})]
        if re.search(r"(?i)ge[cç]mi[sş]i|clipboard\s+history", t):
            return [("clipboard_history", {})]
        m = re.match(
            r"(?i)(?:pano|clipboard)\s+(?:yapistir|yapıştır|geri|al|restore)?\s*#?(\d+)$", t
        )
        if m:
            return [("clipboard_restore", {"index": int(m.group(1))})]
        if "yaz" in low or "write" in low:
            m = re.search(r"(?i)(?:yaz|write)\s+(.+)", t)
            if m:
                return [("clipboard_write", {"text": m.group(1).strip()})]
        return [("clipboard_read", {})]

    # ekran / pencere / indeks / izleme
    if re.search(r"(?i)pencere(?:leri)?\s+listele|listele\s+pencere", t):
        return [("list_windows", {})]
    if re.search(
        r"(?i)ekran[ıi]?\s+(anlat|acikla|açıkla)|ne\s+gor(?:uyorum|unuyor)|"
        r"ekran[ıi]?\s+describe|ekrana\s+bak",
        t,
    ):
        return [("screen_describe", {})]
    if re.search(r"(?i)ekran[ıi]?\s+oku|ekrandaki\s+(yazi|yazı|metin)|ocr", t):
        return [("screen_read_text", {})]
    if re.search(r"(?i)ekran\s+goruntusu|screenshot|ekran[ıi]?\s+al", t):
        return [("screen_capture", {})]
    m = re.match(r"(?i)(?:ekranda\s+bul|ekranda\s+ara)\s+(.+)", t)
    if m:
        return [("find_on_screen", {"text": _norm(m.group(1))})]
    m = re.match(r"(?i)(?:one getir|öne getir|aktif et|odaklan)\s+(.+)", t)
    if m:
        return [("activate_window", {"title": _norm(m.group(1))})]
    if "indeks durum" in low or "index status" in low:
        return [("index_status", {})]
    m = re.match(r"(?i)(?:belgelerde|anlam(?:sal)?|indekste)\s+ara\s+(.+)", t)
    if m:
        return [("search_documents", {"query": _norm(m.group(1))})]
    m = re.match(r"(?i)(?:indeksle|indexle)\s+(.+)", t)
    if m:
        return [("index_documents", {"path": resolve_path(_norm(m.group(1)))})]
    if re.search(r"(?i)izleyici(?:ler)?|list.?watch", t) and "izle " not in low:
        return [("list_watches", {})]
    m = re.match(
        r"(?i)(?:panoyu\s+izle|izle\s+pano|izle\s+clipboard)\s+(?:icin|için|ile)\s+(.+)", t
    )
    if m:
        return [("watch_clipboard", {"instruction": _norm(m.group(1))})]
    m = re.match(r"(?i)(?:izle|watch)\s+(.+?)\s+(?:icin|için|ile|talimat)\s+(.+)", t)
    if m:
        raw_path = _norm(m.group(1))
        if raw_path.lower() in {"pano", "clipboard"}:
            return [("watch_clipboard", {"instruction": _norm(m.group(2))})]
        return [
            (
                "watch_folder",
                {
                    "path": resolve_path(raw_path),
                    "instruction": _norm(m.group(2)),
                },
            )
        ]

    m = re.match(r"(?i)(?:araştır|arastir|research)\s+(.+)", t)
    if m:
        return [("web_research", {"query": _norm(m.group(1))})]
    m = re.match(r"(?i)(?:oku|fetch|getir)\s+(https?://\S+)", t)
    if m:
        return [("web_fetch", {"url": m.group(1).strip()})]

    if low in ("yardim", "help", "?"):
        return None

    return parse_intent(instruction)


def _help_text() -> str:
    pas = resolve_path("pas")
    return f"""
PC Agent — Ornek talimatlar:
  listele C:\\Users
  ac notepad
  ps: Get-Date
  ara rapor in {pas}
  kopyala kaynak.txt -> hedef.txt
  tasi eski.yol -> yeni.yol
  sil C:\\temp\\test.txt
  sistem bilgisi
  hatirla indirilenler = C:\\Users\\...\\Downloads

Zamanlama (SQL veritabanina kaydedilir):
  planla her gun 08:30 listele C:\\Users\\Downloads
  planla saat 18:00'de ara pdf in C:\\Users\\Downloads
  planla yarin 14:30 kopyala rapor.xlsx C:\\Backup
  planla 30 dakikada bir ps: Get-Date
  planla 2026-07-08 09:00 listele {pas}
  planla pazartesi 09:00 ara fatura in C:\\Users
  gorevler
  gorev iptal 3
  5 dakika sonra hatirlat kahve
  hatirlat 18:30 ilac

Zamanlayici arka plan:
  pc-agent --daemon

Ekran ve masaustu:
  ekrani anlat / ekrana bak
  ekrani oku
  ekran goruntusu al
  indirilenleri listele
  son indirdigimi ac
  ikinciyi ac / ikinciyi oku / ikinciyi sil
  bunu masaustune kopyala / tasi
  geri donusum kutusunu ac
  geri donusumu bosalt
  bilgisayari kilitle
  pencereleri kucult / chrome kucult
  pil durumu
  wifi durumu
  sesi kapat / sesi yukselt / sesi kis
  uyku / hazirda bekle / ekrani kapat
  bildirimleri kapat / ekran kapanmasin / oyun modu
  depolama algisi / dondurme kilidi / kompakt gorunum
  wifi kota / pencere yapistirma / saat saniyesi
  fare ivmesi / suzme tuslari / onay kutulari
  degistirme tuslari / kaydirma cubuklari / pencere sallama
  yazarken imleci gizle / fare izi / otomatik oynatma
  mono ses / arka pencerede kaydir / gezgini bu pc
  panodaki resmi kaydet
  resimleri listele / temp ac
  kisayol rapor.txt
  gecici dosyalari sil
  gorev yoneticisi
  notepad ile ac rapor.txt
  notepad ile ac rapor.txt
  yazdir rapor.txt
  rapor.txt ozellikleri
  kopyala rapor.txt
  kopyala rapor.txt
  klasorde goster rapor.txt
  son belgeyi ac
  chrome kapat
  son ekran goruntusunu ac
  yeniden adlandir a.txt olarak b.txt
  chrome kapat
  saat kac
  hava durumu istanbul
  pas icinde ne var
  masaustunu ac
  D:\\klasor klasorunu ac
  pencereleri listele
  one getir Chrome
  tikla Kaydet
  panoyu izle icin belgelerde ara {{text}}
  pano gecmisi
  pano 2
  bildirim goster Gorev bitti
  baslangica ekle
  baslangic durumu

Belge indeksi / izleme:
  indeksle {pas}
  belgelerde ara fatura
  indeks durumu
  izle {pas} icin listele {{path}}
  izleyiciler

Ollama kuruluysa dogal dil de calisir:
  "Her aksam 7'de Indirilenler klasorunu listele"
"""


def _capabilities_text() -> str:
    pas = resolve_path("pas")
    code = str(project_root() / "code")
    return f"""Yapabileceklerim:

Dosya ve klasor
  • Listele, oku, yaz, kopyala, tasi, sil, ara
  • Ornek: pas klasorundeki dosyalari sirala
  • Ornek: listele {pas}

Program ve sistem
  • Program ac, PowerShell/CMD calistir
  • gorev yoneticisi / hesap makinesi / ayarlar
  • kamera / takvim / not defteri / paint / yapiskan notlar
  • saat uygulamasi / posta
  • terminal / komut satiri / powershell
  • denetim masasi / cihaz yoneticisi
  • word / excel / edge / spotify / vscode
  • whatsapp / telegram / discord / teams / onenote
  • youtube / gmail
  • harita / instagram / netflix / chatgpt
  • windows magaza / windows guncelleme
  • ses ayarlari / ekran ayarlari / bluetooth ayarlari / ag ayarlari
  • ekran klavyesi / disk temizligi / kaynak izleyici
  • gece isigi ayarlari / odak ayarlari / olay goruntuleyici
  • windows hizmetleri / gorev zamanlayicisi
  • google / trendyol / hepsiburada / sahibinden
  • klavye ayarlari / fare ayarlari / guc ayarlari / saat ayarlari
  • depolama / varsayilan uygulamalar / hakkinda / disk yonetimi
  • powerpoint / zoom / outlook
  • facebook / tiktok / wikipedia / n11
  • dil ayarlari / gizlilik / hesap ayarlari / yazicilar
  • baslangic uygulamalari / performans izleyici / msconfig
  • firefox / skype / steam / vlc
  • linkedin / amazon / yemeksepeti / reddit
  • windows guvenligi / bildirim ayarlari / kolay erisim / wifi ayarlari
  • chrome / uzak masaustu / obs / karakter haritasi
  • twitch / pinterest / github / google drive
  • copilot / gemini / canva / opera / ntv / google photos
  • ses karisimi / buyutec
  • windows ara <program> / program ara <ad>
  • Sistem bilgisi, surec listesi, pano okuma/yazma

Zamanlama
  • Belirli saatte veya tekrarlayan gorev planla
  • Ornek: planla her gun 08:00 listele Indirilenler
  • gorevler / gorev iptal 3
  • 5 dakika sonra hatirlat kahve
  • hatirlat 18:30 ilac

Ozel yollar
  • pas = {pas} | indirilenler = Downloads | masaustu = Desktop
  • indirilenleri listele / masaustunu ac / belgeleri goster
  • son indirdigimi ac / son pdf'i ac
  • ikinciyi ac / oku / sil  /  tekrar
  • bunu masaustune kopyala / tasi
  • geri donusum kutusunu ac / bosalt
  • bilgisayari kilitle
  • <klasor> icinde ne var  /  <klasor> klasorunu ac
  • chrome kapat
  • saat kac  /  hava durumu istanbul  /  cevir hello

Sohbet
  • Dogal dilde talimat (Ollama ile)
  • Acik komutlar her zaman calisir

Ogrenme (otomatik)
  • Sik kullandiginiz yollar kaydedilir (3+ kez)
  • Duzeltme: "pas derken {pas} kastettim"
  • ne ogrendin / ogrendiklerim
  • ogrenmeyi sil <anahtar>

Ses
  • ajan dikte / dikteyi bitir; kaydet; bilgisayari kapat (onay)
  • bekle / devam et — dinlemeyi duraklat
  • secimi oku / panoyu oku
  • masaustunu goster / gorev gorunumu / sonraki masaustu
  • chrome'a gec / yinele / sekmeyi geri ac / dosya gezgini
  • sola yasla / pencereyi kapla / diger ekrana / pencereyi kapat
  • gizli pencere / favoriler / sayfa gecmisi
  • kesit al / hizli ayarlar / emoji / sonraki sekme / ekran kaydi
  • ust klasor / ozellikler / seciliyi adlandir
  • tum sekmeleri kapat / zorla yenile / yakinlastirmayi sifirla
  • widgetler / kablosuz ekran / yer imi cubugu / ana sayfa
  • farkli kaydet / kalin yap / italik / alti ciz / oyun cubugu
  • seciliyi sil / yaziyi ortala
  • sonraki sarki / parlakligi arttir / yazdir
  • karanlik mod / aydinlik mod / wifi kes / wifi kapat / wifi baglan
  • gece isigi ac/kapat / bluetooth ac/kapat / rahatsiz etme
  • kamerayi kapat / mikrofonu kapat / konumu kapat (izin)
  • pil tasarrufu / yakindan paylas / ucak modu
  • gizli dosyalar / dosya uzantilari / masaustu simgeleri
  • windows pano gecmisi ac — Win+V (pano gecmisi liste degil)
  • anlatici / yuksek kontrast / yapiskan tuslar
  • buyuteci kapat — buyutec uygulama kalir
  • gorev cubugunu gizle / widget dugmesini gizle / arama kutusunu gizle
  • renk filtresi / renkleri ters cevir — yuksek kontrast degil
  • yalniz bu ekran / ekrani kopyala / ekrani genislet / ikinci ekran
  • hoparlor / kulaklik — projeksiyon Win+P kalir
  • dokunmatik pad / mobil hotspot / yuksek performans / seffaflik
  • bildirimleri kapat / ekran kapanmasin / oyun modu / print screen kesme
  • depolama algisi / dondurme kilidi / gorev gorunumu dugmesi / kompakt gorunum
  • wifi kota / pencere yapistirma / saat saniyesi / dokunmatik ekran / oyun kaydi
  • fare ivmesi / suzme tuslari / gorev cubugu birlestir / onay kutulari
  • degistirme tuslari / fare tuslari / gorev cubugunu ortala / kaydirma cubuklari
  • yazarken imleci gizle / fare izi / baslik rengi / aero peek / otomatik oynatma
  • mono ses / arka pencerede kaydir / suruklerken icerik / gezgini bu pc
  • tiklama kilidi / solak fare / dogal kaydirma / sistem dosyalari / copilot dugmesi
  • dokunmatik klavye dugmesi / ekran koruyucu / fare sonari / gezgin menuleri
  • kalem dugmesi / sohbet dugmesi / sistem bip / cleartype / uzerine gelince odakla
  • pencere golgesi / tam satir sec / silme onayi / numlock acilista / klasor ipuclari
  • gezgin ayri surec / sikistirilmis renk / uzerine gelince altini ciz / imlec golgesi
  • sik kullanilan klasorler / gezgin agaci genislet / bos suruculeri gizle / menu animasyonu
  • simge golgesi / acilir kutu animasyonu / ipucu animasyonu / yumusak kaydirma
  • paylasim sihirbazi / gorev cubugu animasyonu / yari saydam secim / gezgin kucuk resimler
  • ipucu soldurma / menu soldurma / duz menuler / ekran koruyucu kilidi
  • gezgini acilista geri yukle
  • gorsel ses / otomatik duzeltme / yazi onerileri / cift bosluk nokta
  • pencere ici animasyon
  • kamera / gizlilik / kamera ayarlari
  • calistir / pencere duzeni
  • klavye ayarlari / fare ayarlari / guc ayarlari / saat ayarlari
  • dil ayarlari / gizlilik / yazicilar / baslangic uygulamalari
  • windows guvenligi / bildirim ayarlari / kolay erisim
  • asagi/yukari, sayfa asagi, oynat, yeni sekme, geri git
  • baslat menusu / tam ekran / yenile
  • klavyeden yaz, enter'a bas, yapistir
  • beni gizle / tepsiye at — tepsiye gizlenir (Ctrl+Alt+A geri)
  • Mikrofon butonu veya sesli komut
  • Sesli yanit otomatik (eller serbest)
  • ses durum — kontrol

Ekran ve masaustu
  • ekrani anlat / ekrana bak / ekrani oku / ekran goruntusu al
  • pencereleri listele, one getir Chrome
  • tikla Kaydet — ekrandaki yaziya tikla
  • fare/klavye (Ollama ile dogal dil)
  • bildirim goster <metin>
  • baslangica ekle / baslangictan kaldir / baslangic durumu

Belge indeksi
  • indeksle <klasor>  — belgelerde ara <soru>
  • indeks durumu

Klasor izleme
  • izle <klasor> icin <talimat>
  • panoyu izle icin <talimat>
  • pano gecmisi / pano 2 — son kopyalananlari geri al
  • izleyiciler

Internet arastirma
  • internette ara <konu>
  • <konu> nedir  /  <konu> hakkinda
  • arastir <konu>
  • arastir <konu>
  • web ara <konu>

Kod modu
  • proje {code} — proje klasoru
  • hello.py yaz ekrana merhaba yazdir ve calistir
  • kod yaz test.py: print("test")
  • kod calistir hello.py
  • kod modu — yardim

Tehlikeli islemlerde (silme, shell) onay sorarim."""


HELP_TEXT = _help_text()
CAPABILITIES_TEXT = _capabilities_text()
