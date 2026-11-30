from __future__ import annotations

import json

from agent.language import strip_script_noise
from agent.tools.registry import TOOL_MAP


def _on_off_line(name: str, value: object, *, status: bool) -> str:
    state = "açık" if value == "on" else "kapalı"
    if status:
        return f"{name} durumu: {state}"
    return f"{name} {state}"


def summarize_tool_outputs(instruction: str, outputs: list[dict]) -> str:
    """Dogal dil ozeti — instruction yalnizca imza uyumu icin tutulur."""
    del instruction
    ok = sum(1 for o in outputs if o.get("ok"))
    fail = len(outputs) - ok
    lines: list[str] = []

    for o in outputs:
        if not o.get("ok"):
            lines.append(f"Hata: {o.get('error', o)}")
            continue

        if "items" in o:
            path = o.get("path", "")
            items = o.get("items", [])
            dirs = [i for i in items if i.get("is_dir")]
            files = [i for i in items if not i.get("is_dir")]
            lines.append(f"{path}")
            lines.append(f"{len(dirs)} klasor, {len(files)} dosya\n")
            shown = 0
            for i in sorted(
                items,
                key=lambda x: (not x.get("is_dir"), x.get("name", "").lower()),
            ):
                if shown >= 40:
                    lines.append(f"... ve {len(items) - shown} oge daha")
                    break
                icon = "[DIR] " if i.get("is_dir") else "      "
                size = ""
                if not i.get("is_dir") and i.get("size") is not None:
                    sz = i["size"]
                    if sz < 1024 * 1024:
                        size = f" ({sz:,} B)"
                    else:
                        size = f" ({sz / (1024 * 1024):.1f} MB)"
                lines.append(f"{icon}{i.get('name')}{size}")
                shown += 1
            continue

        if "stdout" in o and o["stdout"].strip():
            raw = o["stdout"].strip()
            if raw.startswith("{") and "Caption" in raw:
                try:
                    data = json.loads(raw)
                    if isinstance(data, list):
                        data = data[0] if data else {}
                    lines.append("Sistem bilgisi:")
                    lines.append(f"  OS: {data.get('Caption', '?')}")
                    lines.append(f"  Surum: {data.get('Version', '?')}")
                    free = data.get("FreePhysicalMemory")
                    total = data.get("TotalVisibleMemorySize")
                    if free and total:
                        lines.append(
                            f"  Bellek: {int(free) // 1024} MB bos / "
                            f"{int(total) // 1024} MB toplam",
                        )
                    continue
                except Exception:
                    pass
            lines.append(raw[:1200])
            continue

        if "task_id" in o:
            lines.append(f"Gorev #{o['task_id']} planlandi — sonraki: {o.get('next_run_at')}")
        elif "watch_id" in o:
            lines.append(
                f"Izleyici #{o['watch_id']} eklendi — {o.get('path', '')} ({o.get('events', '')})"
            )
        elif "description" in o:
            lines.append(o.get("description") or "")
            if o.get("path"):
                lines.append(f"Goruntu: {o['path']}")
        elif "text" in o and "url" not in o and not o.get("restored"):
            body = (o.get("text") or "").strip()
            lines.append(body[:2000] if body else "(Ekranda okunabilir metin yok)")
        elif "windows" in o:
            wins = o.get("windows") or []
            lines.append(f"{o.get('count', len(wins))} acik pencere")
            for w in wins[:20]:
                lines.append(f"  {w.get('title', '?')}")
        elif "clicked" in o:
            lines.append(f"Tiklandi: {o.get('clicked')} @ {o.get('x')},{o.get('y')}")
        elif "matches" in o and o.get("query") and not o.get("url"):
            hits = o.get("matches") or []
            lines.append(f"Ekranda {len(hits)} eslesme: {o.get('query')}")
            for h in hits[:8]:
                lines.append(f"  {h.get('text')} @ {h.get('x')},{h.get('y')}")
        elif "watches" in o:
            watches = o.get("watches") or []
            lines.append(f"{o.get('count', len(watches))} klasor izleyici")
            for w in watches[:15]:
                st = "aktif" if w.get("enabled") else "pasif"
                lines.append(f"  #{w.get('id')} [{st}] {w.get('path', '')}")
        elif "indexed_files" in o:
            extra = f" (atlanan: {o['skipped']})" if o.get("skipped") else ""
            lines.append(
                f"Indekslendi: {o.get('indexed_files', 0)} dosya, {o.get('chunks', 0)} parca{extra}"
            )
        elif "files" in o and "chunks" in o:
            lines.append(f"Indeks: {o.get('files', 0)} dosya / {o.get('chunks', 0)} parca")
        elif "matches" in o:
            lines.append(f"{len(o['matches'])} eslesme:")
            for m in o["matches"][:15]:
                lines.append(f"  {m}")
        elif "results" in o and isinstance(o["results"], list):
            results = o["results"]
            first = results[0] if results else {}
            if isinstance(first, dict) and "path" in first and "url" not in first:
                lines.append(
                    f"Belge aramasi: {o.get('query', '')} ({o.get('count', len(results))} sonuc)\n"
                )
                for i, r in enumerate(results[:8], 1):
                    lines.append(f"{i}. {r.get('path', '?')} (skor {r.get('score', '?')})")
                    snip = (r.get("snippet") or "")[:200]
                    if snip:
                        lines.append(f"   {snip}")
            else:
                count = o.get("count", len(results))
                lines.append(f"Internet aramasi: {o.get('query', '')} ({count} sonuc)\n")
                for i, r in enumerate(results[:8], 1):
                    lines.append(f"{i}. {r.get('title', '?')}")
                    if r.get("url"):
                        lines.append(f"   {r['url']}")
                    if r.get("snippet"):
                        lines.append(f"   {r['snippet'][:200]}")
                if o.get("details"):
                    lines.append("\nDetay okunan sayfalar:")
                    for d in o["details"][:3]:
                        lines.append(f"- {d.get('title', d.get('url'))}")
                        ex = (d.get("page_excerpt") or "")[:400]
                        if ex:
                            lines.append(f"  {ex}")
        elif "content" in o and o.get("url"):
            lines.append(f"Sayfa: {o['url']}\n{(o.get('content') or '')[:1200]}")
        elif "tasks" in o:
            lines.append(f"{o.get('count', 0)} zamanlanmis gorev")
        elif "enabled" in o and "mode" in o:
            if o.get("enabled"):
                mode = o.get("mode") or "ui"
                lines.append(f"Windows acilisinda acik ({mode}): {o.get('path', '')}")
            else:
                lines.append("Windows acilisinda kapali")
        elif o.get("emptied"):
            lines.append("Geri donusum kutusu bosaltildi")
        elif o.get("zipped"):
            lines.append(f"Zip: {o.get('archive') or o.get('path')}")
        elif o.get("unzipped"):
            lines.append(f"Acildi: {o.get('destination') or o.get('path')}")
        elif o.get("minimized") is not None and "action" not in o:
            lines.append(f"{o.get('minimized', 0)} pencere kucultuldu")
        elif o.get("present") is False and "percent" in o:
            lines.append("Pil yok (masaüstü)")
        elif o.get("percent") is not None and "present" in o:
            lines.append(f"Pil %{o.get('percent')}")
        elif "enabled" in o and "adapters" in o:
            lines.append("Bluetooth açık" if o.get("enabled") else "Bluetooth kapalı")
        elif "adapters" in o:
            ads = o.get("adapters") or []
            if not ads:
                lines.append("Wi-Fi bağlı değil")
            else:
                for a in ads[:6]:
                    speed = f" {a.get('speed')}" if a.get("speed") else ""
                    lines.append(f"Wi-Fi: {a.get('name', '?')} {a.get('status', '')}{speed}")
        elif o.get("volume"):
            key = str(o.get("volume"))
            if o.get("read"):
                label = {"mute": "sessiz", "unmute": "açık"}.get(key, key)
                lines.append(f"Ses durumu: {label}")
            else:
                label = {
                    "mute": "sessiz",
                    "unmute": "açık",
                    "up": "yükseltildi",
                    "down": "kısildi",
                }.get(key, key)
                extra = f" ({o['steps']} adim)" if o.get("steps") else ""
                lines.append(f"Ses {label}{extra}")
        elif o.get("media"):
            label = {
                "next": "sonraki parça",
                "prev": "önceki parça",
                "stop": "durduruldu",
                "play": "oynat/duraklat",
            }.get(str(o.get("media")), str(o.get("media")))
            lines.append(f"Medya: {label}")
        elif o.get("brightness") is not None:
            level = o.get("brightness")
            if o.get("read"):
                lines.append(f"Parlaklık: %{level}")
            else:
                lines.append(f"Parlaklık %{level}")
        elif o.get("theme"):
            label = {"dark": "koyu", "light": "açık"}.get(str(o.get("theme")), str(o.get("theme")))
            if o.get("read"):
                lines.append(f"Tema durumu: {label}")
            else:
                lines.append(f"Tema: {label}")
        elif o.get("bluetooth") in {"on", "off"}:
            lines.append("Bluetooth açıldı" if o.get("bluetooth") == "on" else "Bluetooth kapandı")
        elif o.get("nightlight") in {"on", "off"}:
            state = "açık" if o.get("nightlight") == "on" else "kapalı"
            if o.get("record"):
                lines.append(f"Gece ışığı {state}")
            elif o.get("gamma"):
                if o.get("nightlight") == "on":
                    lines.append("Gece ışığı (gamma) açıldı")
                else:
                    lines.append("Gece ışığı (gamma) kapandı")
            elif o.get("nightlight") == "on":
                lines.append("Gece ışığı açıldı")
            else:
                lines.append("Gece ışığı kapandı")
        elif o.get("focus") in {"on", "off"}:
            state = "açık" if o.get("focus") == "on" else "kapalı"
            if o.get("read"):
                lines.append(f"Rahatsız etme durumu: {state}")
            else:
                lines.append(f"Rahatsız etme {state}")
        elif o.get("privacy") in {"on", "off"}:
            names = {
                "camera": "Kamera",
                "microphone": "Mikrofon",
                "location": "Konum",
            }
            name = names.get(str(o.get("target") or ""), "Gizlilik")
            state = "açık" if o.get("privacy") == "on" else "kapalı"
            if o.get("read"):
                lines.append(f"{name} izni durumu: {state}")
            else:
                lines.append(f"{name} izni {state}")
        elif o.get("battery_saver") in {"on", "off"}:
            state = "açık" if o.get("battery_saver") == "on" else "kapalı"
            if o.get("read"):
                lines.append(f"Pil tasarrufu durumu: {state}")
            else:
                lines.append(f"Pil tasarrufu {state}")
        elif o.get("nearby_share") in {"on", "off"}:
            state = "açık" if o.get("nearby_share") == "on" else "kapalı"
            if o.get("read"):
                lines.append(f"Yakından paylaş durumu: {state}")
            else:
                lines.append(f"Yakından paylaş {state}")
        elif o.get("airplane") in {"on", "off"}:
            state = "açık" if o.get("airplane") == "on" else "kapalı"
            if o.get("read"):
                lines.append(f"Uçak modu durumu: {state}")
            else:
                lines.append(f"Uçak modu {state}")
        elif o.get("explorer") in {"on", "off"}:
            names = {
                "hidden": "Gizli dosyalar",
                "extensions": "Dosya uzantıları",
                "desktop": "Masaüstü simgeleri",
                "clipboard": "Windows pano geçmişi",
                "compact": "Kompakt görünüm",
                "preview": "Önizleme paneli",
                "checkbox": "Onay kutuları",
                "launch": "Gezgin Bu PC",
                "superhidden": "Sistem dosyaları",
                "menus": "Gezgin menüleri",
                "row": "Tam satır seçimi",
                "tips": "Klasör ipuçları",
                "confirm": "Silme onayı",
                "separate": "Gezgin ayrı süreç",
                "compcolor": "Sıkıştırılmış renk",
                "recent": "Son dosyalar",
                "frequent": "Sık kullanılan klasörler",
                "navexpand": "Açık klasörü genişlet",
                "allfolders": "Gezgin tüm klasörler",
                "emptydrives": "Boş sürücüler",
                "iconshadow": "Simge gölgesi",
                "sharewizard": "Paylaşım sihirbazı",
                "alphasel": "Yarı saydam seçim",
                "thumbs": "Gezgin küçük resimler",
                "overlay": "Kısayol oku",
                "persist": "Gezgin açılışta geri yükle",
            }
            name = names.get(str(o.get("target") or ""), "Gezgin")
            lines.append(_on_off_line(name, o.get("explorer"), status=bool(o.get("read"))))
        elif o.get("accessibility") in {"on", "off"}:
            names = {
                "narrator": "Anlatıcı",
                "contrast": "Yüksek kontrast",
                "sticky": "Yapışkan tuşlar",
                "filter": "Süzme tuşları",
                "togglekeys": "Değiştirme tuşları",
                "mousekeys": "Fare tuşları",
                "magnifier": "Büyüteç",
                "colorfilter": "Renk filtresi",
                "numlock": "NumLock açılışta",
                "showsounds": "Görsel ses",
                "autocorrect": "Otomatik düzeltme",
                "predict": "Yazı önerileri",
                "dblspace": "Çift boşluk nokta",
            }
            name = names.get(str(o.get("target") or ""), "Erişilebilirlik")
            lines.append(
                _on_off_line(name, o.get("accessibility"), status=bool(o.get("read")))
            )
        elif o.get("taskbar") in {"left", "center"}:
            if o.get("read"):
                lines.append(
                    "Görev çubuğu hizası: sol"
                    if o.get("taskbar") == "left"
                    else "Görev çubuğu hizası: orta"
                )
            else:
                lines.append(
                    "Görev çubuğu sola hizalandı"
                    if o.get("taskbar") == "left"
                    else "Görev çubuğu ortalandı"
                )
        elif o.get("taskbar") in {"on", "off"}:
            names = {
                "autohide": "Görev çubuğu gizleme",
                "widgets": "Widget düğmesi",
                "search": "Arama kutusu",
                "taskview": "Görev görünümü düğmesi",
                "combine": "Görev çubuğu birleştirme",
                "endtask": "Görev çubuğunda sonlandır",
                "copilot": "Copilot düğmesi",
                "touchkb": "Dokunmatik klavye düğmesi",
                "pen": "Kalem düğmesi",
                "chat": "Sohbet düğmesi",
                "tbanim": "Görev çubuğu animasyonu",
            }
            name = names.get(str(o.get("target") or ""), "Görev çubuğu")
            lines.append(_on_off_line(name, o.get("taskbar"), status=bool(o.get("read"))))
        elif o.get("display"):
            key = str(o.get("display"))
            if o.get("read"):
                names = {
                    "internal": "Ekran düzeni: yalnız bu ekran",
                    "clone": "Ekran düzeni: kopya",
                    "extend": "Ekran düzeni: genişletilmiş",
                    "external": "Ekran düzeni: ikinci ekran",
                }
            else:
                names = {
                    "internal": "Yalnız bu ekran",
                    "clone": "Ekran kopyalandı",
                    "extend": "Ekranlar genişletildi",
                    "external": "İkinci ekran",
                }
            lines.append(names.get(key, key))
        elif o.get("playback"):
            if o.get("playback") == "speaker":
                extra = f" ({o.get('device')})" if o.get("device") else ""
                lines.append(f"Hoparlör{extra}")
            elif o.get("playback") == "headphone":
                extra = f" ({o.get('device')})" if o.get("device") else ""
                lines.append(f"Kulaklık{extra}")
            else:
                devices = list(o.get("devices") or [])
                default = next(
                    (str(row.get("name") or "") for row in devices if row.get("default")),
                    "",
                )
                if default:
                    lines.append(f"Ses çıkışı: {len(devices)} aygıt, varsayılan {default}")
                else:
                    lines.append(f"Ses çıkışı: {len(devices)} aygıt")
        elif o.get("touchpad") in {"on", "off"}:
            lines.append(
                _on_off_line("Dokunmatik pad", o.get("touchpad"), status=bool(o.get("read")))
            )
        elif o.get("hotspot") in {"on", "off"}:
            lines.append(_on_off_line("Hotspot", o.get("hotspot"), status=bool(o.get("read"))))
        elif o.get("powerplan"):
            key = str(o.get("powerplan"))
            if o.get("read"):
                names = {
                    "balanced": "Güç planı: dengeli",
                    "saver": "Güç planı: tasarruf",
                    "high": "Güç planı: yüksek",
                }
            else:
                names = {
                    "balanced": "Dengeli güç planı",
                    "saver": "Güç tasarrufu planı",
                    "high": "Yüksek performans",
                }
            lines.append(names.get(key, key))
        elif o.get("appearance") in {"on", "off"}:
            names = {
                "transparency": "Şeffaflık",
                "animation": "Animasyon",
                "scrollbar": "Kaydırma çubukları",
                "shake": "Pencere sallama",
                "peek": "Aero Peek",
                "accent": "Başlık rengi",
                "drag": "Sürüklerken içerik",
                "screensaver": "Ekran koruyucu",
                "cues": "Erişim alt çizgileri",
                "beep": "Sistem bip",
                "cleartype": "ClearType",
                "shadow": "Pencere gölgesi",
                "hottrack": "Gezgin vurgu",
                "menuanim": "Menü animasyonu",
                "comboanim": "Açılır kutu animasyonu",
                "tooltipanim": "İpucu animasyonu",
                "selfade": "Seçim solması",
                "smoothscroll": "Yumuşak kaydırma",
                "tooltipfade": "İpucu soldurma",
                "menufade": "Menü soldurma",
                "flatmenu": "Düz menüler",
                "sssecure": "Ekran koruyucu kilidi",
                "clientanim": "Pencere içi animasyon",
            }
            name = names.get(str(o.get("target") or ""), "Görünüm")
            lines.append(_on_off_line(name, o.get("appearance"), status=bool(o.get("read"))))
        elif o.get("notifications") in {"on", "off"}:
            lines.append(
                _on_off_line("Bildirimler", o.get("notifications"), status=bool(o.get("read")))
            )
        elif o.get("idle") in {"never", "timed"}:
            who = "Ekran" if o.get("target") == "display" else "Uyku"
            sec = int(o.get("seconds") or 0)
            if sec >= 60 and sec % 60 == 0:
                span = f"{sec // 60} dk"
            else:
                span = f"{sec} sn"
            if o.get("read"):
                if o.get("idle") == "never":
                    lines.append(f"{who} zaman aşımı: kapanmaz")
                else:
                    lines.append(f"{who} zaman aşımı: {span}")
            elif o.get("idle") == "never":
                lines.append(f"{who} kapanmaz")
            else:
                lines.append(f"{who} {span} sonra")
        elif o.get("gamemode") in {"on", "off"}:
            lines.append(_on_off_line("Oyun modu", o.get("gamemode"), status=bool(o.get("read"))))
        elif o.get("snippingkey") in {"on", "off"}:
            lines.append(
                _on_off_line("Print Screen kesme", o.get("snippingkey"), status=bool(o.get("read")))
            )
        elif o.get("storage_sense") in {"on", "off"}:
            lines.append(
                _on_off_line("Depolama algısı", o.get("storage_sense"), status=bool(o.get("read")))
            )
        elif o.get("rotation") in {"on", "off"}:
            lines.append(
                _on_off_line("Döndürme kilidi", o.get("rotation"), status=bool(o.get("read")))
            )
        elif o.get("metered") in {"on", "off"}:
            lines.append(_on_off_line("Kota Wi-Fi", o.get("metered"), status=bool(o.get("read"))))
        elif o.get("snap") in {"on", "off"}:
            lines.append(
                _on_off_line("Pencere yapıştırma", o.get("snap"), status=bool(o.get("read")))
            )
        elif o.get("clockseconds") in {"on", "off"}:
            lines.append(
                _on_off_line("Saat saniyesi", o.get("clockseconds"), status=bool(o.get("read")))
            )
        elif o.get("touchscreen") in {"on", "off"}:
            lines.append(
                _on_off_line("Dokunmatik ekran", o.get("touchscreen"), status=bool(o.get("read")))
            )
        elif o.get("capture") in {"on", "off"}:
            lines.append(_on_off_line("Oyun kaydı", o.get("capture"), status=bool(o.get("read"))))
        elif o.get("mouseacc") in {"on", "off"}:
            lines.append(_on_off_line("Fare ivmesi", o.get("mouseacc"), status=bool(o.get("read"))))
        elif o.get("pointerfx") in {"on", "off"}:
            names = {
                "vanish": "Yazarken imleç",
                "trails": "Fare izi",
                "inactive": "Arka pencerede kaydırma",
                "clicklock": "Tıklama kilidi",
                "swap": "Solak fare",
                "reverse": "Doğal kaydırma",
                "sonar": "Fare sonar",
                "hover": "Fare ile odak",
                "cursorshadow": "İmleç gölgesi",
            }
            name = names.get(str(o.get("target") or ""), "İmleç")
            lines.append(_on_off_line(name, o.get("pointerfx"), status=bool(o.get("read"))))
        elif o.get("autoplay") in {"on", "off"}:
            lines.append(
                _on_off_line("Otomatik oynatma", o.get("autoplay"), status=bool(o.get("read")))
            )
        elif o.get("mono") in {"on", "off"}:
            lines.append(_on_off_line("Mono ses", o.get("mono"), status=bool(o.get("read"))))
        elif o.get("wifi") in {"disconnect", "connect", "on", "off"}:
            if o.get("wifi") == "disconnect":
                lines.append("Wi-Fi kesildi")
            elif o.get("wifi") == "off":
                lines.append("Wi-Fi radyo kapalı")
            elif o.get("wifi") == "on":
                lines.append("Wi-Fi radyo açık")
            else:
                extra = f" ({o.get('profile')})" if o.get("profile") else ""
                lines.append(f"Wi-Fi bağlandı{extra}")
        elif o.get("keys"):
            keys = str(o.get("keys") or "")
            say = {
                "win+d": "Masaüstü",
                "win+tab": "Görev görünümü",
                "win+ctrl+right": "Sonraki masaüstü",
                "win+ctrl+left": "Önceki masaüstü",
                "win+ctrl+d": "Yeni masaüstü",
                "win+ctrl+f4": "Masaüstü kapatıldı",
                "win+n": "Bildirimler",
                "win+w": "Widgetler",
                "win+a": "Hızlı ayarlar",
                "win+.": "Emoji",
                "win+shift+s": "Kesit",
                "win+alt+r": "Ekran kaydı",
                "win+g": "Oyun çubuğu",
                "win+e": "Dosya gezgini",
                "win+k": "Kablosuz ekran",
                "ctrl+tab": "Sonraki sekme",
                "ctrl+shift+tab": "Önceki sekme",
                "ctrl+y": "Yinelendi",
                "ctrl+shift+t": "Sekme geri açıldı",
                "ctrl+n": "Yeni pencere",
                "ctrl+shift+n": "Gizli pencere",
                "ctrl+shift+o": "Yer imleri",
                "ctrl+shift+b": "Yer imi çubuğu",
                "ctrl+h": "Geçmiş",
                "ctrl+d": "Yer imi eklendi",
                "ctrl+j": "İndirmeler",
                "ctrl+shift+w": "Sekmeler kapatıldı",
                "ctrl+f5": "Zorla yenilendi",
                "ctrl+0": "Yakınlaştırma sıfır",
                "ctrl+c": "Kopyalandı",
                "ctrl+s": "Kaydedildi",
                "ctrl+shift+s": "Farklı kaydet",
                "ctrl+b": "Kalın",
                "ctrl+i": "İtalik",
                "ctrl+u": "Altı çizili",
                "ctrl+e": "Ortalandı",
                "ctrl+v": "Yapıştırıldı",
                "ctrl+p": "Yazdır",
                "win+left": "Sola yaslandı",
                "win+right": "Sağa yaslandı",
                "win+up": "Pencere kaplandı",
                "win+down": "Pencere küçültüldü",
                "win+shift+right": "Diğer ekran",
                "win+shift+left": "Önceki ekran",
                "win+p": "Projeksiyon",
                "win+r": "Çalıştır",
                "win+z": "Pencere düzeni",
                "win+x": "Güç kullanıcı menüsü",
                "alt+f4": "Pencere kapatıldı",
                "alt+home": "Ana sayfa",
                "alt+up": "Üst klasör",
                "alt+enter": "Özellikler",
                "f2": "Adlandır",
                "delete": "Silindi",
                "f12": "Geliştirici",
                "home": "Satır başı",
                "end": "Satır sonu",
            }.get(keys, f"Tuş: {keys}")
            lines.append(say)
        elif o.get("renamed"):
            lines.append(f"Yeni ad: {o.get('destination') or o.get('path')}")
        elif o.get("duplicated"):
            lines.append(f"Kopya: {o.get('destination') or o.get('path')}")
        elif o.get("revealed"):
            lines.append(f"Explorer: {o.get('revealed')}")
        elif o.get("copied_path"):
            lines.append(f"Yol kopyalandi: {o.get('copied_path')}")
        elif o.get("sleeping"):
            lines.append("Uyku")
        elif o.get("hibernating"):
            lines.append("Hazırda bekle")
        elif o.get("shutting_down"):
            lines.append(f"Kapatma: {o.get('delay', 60)} sn (iptal: kapatmayi iptal)")
        elif o.get("restarting"):
            lines.append(f"Yeniden baslatma: {o.get('delay', 60)} sn (iptal: kapatmayi iptal)")
        elif o.get("shutdown_aborted"):
            lines.append("Kapatma iptal edildi")
        elif o.get("monitor_off"):
            lines.append("Ekran kapatildi")
        elif o.get("saved_image"):
            lines.append(f"Resim kaydedildi: {o.get('path')}")
        elif o.get("printed"):
            lines.append(f"Yazdirildi: {o.get('printed')}")
        elif o.get("info") and o.get("size") is not None:
            sz = int(o.get("size") or 0)
            if sz < 1024:
                size_s = f"{sz} B"
            elif sz < 1024 * 1024:
                size_s = f"{sz / 1024:.1f} KB"
            else:
                size_s = f"{sz / (1024 * 1024):.1f} MB"
            kind = "klasor" if o.get("is_dir") else "dosya"
            lines.append(f"{kind} {size_s} — {o.get('modified', '')}")
            if o.get("path"):
                lines.append(str(o.get("path")))
        elif o.get("created_shortcut"):
            lines.append(f"Kisayol: {o.get('shortcut') or o.get('path')}")
        elif o.get("emptied_temp"):
            extra = f" ({o.get('skipped', 0)} atlandi)" if o.get("skipped") else ""
            lines.append(f"Temp temizlendi: {o.get('count', 0)} oge{extra}")
        elif o.get("disk"):
            free = int(o.get("free") or 0) / (1024**3)
            total = int(o.get("total") or 0) / (1024**3)
            lines.append(f"Disk: {free:.1f} GB bos / {total:.1f} GB toplam")
        elif o.get("copied_text"):
            extra = " (kesildi)" if o.get("truncated") else ""
            lines.append(f"Panoya alindi: {o.get('path')} ({o.get('chars', 0)} karakter){extra}")
        elif o.get("deleted"):
            extra = " (geri donusum)" if o.get("trashed") else ""
            lines.append(f"Silindi: {o.get('deleted')}{extra}")
        elif o.get("locked"):
            lines.append("Oturum kilitlendi")
        elif o.get("action") in {"close", "minimize", "maximize", "restore"}:
            lines.append(f"Pencere {o['action']}: {o.get('title', '')}")
        elif o.get("searched"):
            lines.append(f"Başlat: {o.get('searched')}")
        elif o.get("opened"):
            extra = f" ({o['app']})" if o.get("app") else ""
            lines.append(f"Acildi: {o['opened']}{extra}")
        elif o.get("title") and "message" in o:
            lines.append(f"Bildirim: {o.get('title')}: {o.get('message')}")
        elif "removed" in o:
            lines.append(
                "Baslangictan kaldirildi" if o.get("removed") else "Baslangicta zaten yoktu"
            )
        elif "clips" in o:
            clips = o.get("clips") or []
            lines.append(f"{o.get('count', len(clips))} pano kaydi")
            for c in clips[:20]:
                preview = str(c.get("text") or "").replace("\n", " ")[:80]
                lines.append(f"  {c.get('index')}. {preview}")
        elif o.get("restored"):
            lines.append(f"Panoya alindi #{o.get('index')}: {o.get('text', '')}")
        elif "cleared_clips" in o:
            lines.append(f"Pano gecmisi temizlendi ({o.get('cleared_clips', 0)} kayit)")
        elif "path" in o:
            lines.append(f"Tamam: {o.get('path') or o.get('destination') or o.get('opened')}")
        else:
            lines.append(json.dumps(o, ensure_ascii=False)[:300])

    if not lines:
        return f"Islem tamam ({ok} basarili, {fail} hata)."
    return "\n".join(lines)


def clean_llm_answer(answer: str) -> str:
    """Sahte/hatali JSON arac cevaplarini temizler."""
    text = answer.strip()
    if text.startswith("{") and "name" in text and "parameters" in text:
        try:
            data = json.loads(text)
            name = data.get("name") or data.get("tool")
            if name and name not in TOOL_MAP:
                from agent.paths import resolve_path

                pas = resolve_path("pas")
                return (
                    f"Bu islem icin arac bulunamadi ({name}).\n"
                    "Lutfen daha acik yazin, ornek:\n"
                    "  pas klasorundeki dosyalari sirala\n"
                    f"  listele {pas}"
                )
        except json.JSONDecodeError:
            pass
    return strip_script_noise(answer)
