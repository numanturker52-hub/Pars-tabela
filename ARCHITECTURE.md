# PC Agent — Mimari

## Genel Bakis

PC Agent, Windows uzerinde calisan yerel bir otomasyon ajanidir. Kullanici talimatini alir, guvenlik katmanindan gecirir, uygun araci calistirir ve sonucu loglar / ogrenir.

```
┌─────────────┐     ┌──────────────────┐
│  agent.cli  │     │  agent.ui_app    │
│  (CLI)      │     │  (GUI + Confirm) │
└──────┬──────┘     └────────┬─────────┘
       │                     │
       └──────────┬──────────┘
                  ▼
       ┌─────────────────────┐
       │  AgentOrchestrator  │
       │  analysis / summarize│
       └─────────┬───────────┘
                 │
    ┌────────────┼────────────┬──────────────┬─────────────┐
    ▼            ▼            ▼              ▼             ▼
 Database     Brain       CodeMode      Learner    TaskScheduler
 (SQLite)   (Ollama)    (kod uret)    (alias/      (SQL poll
                         / calistir)   duzeltme)    thread)
                 │
                 ▼
       ┌─────────────────────┐
       │  _execute_tool()    │
       │  1. Pydantic args   │
       │  2. path_guard      │
       │  3. safety.check    │
       │  4. confirm_action  │
       │  5. TOOL_MAP fn     │
       └─────────┬───────────┘
                 ▼
       ┌──────────────────────────────────────────────┐
       │  tools/actions.py   disa acilan yuz + _fail │
       │  tools/files.py     yol islemleri            │
       │  tools/session.py   kilit, ses, pano         │
       │  tools/settings.py  kayit, SPI, aygit        │
       │  tools/shell.py     kabuk, program, sistem   │
       │  tools/radio.py     ortak ac/kapa yazicilari │
       │  tools/web.py       tools/screen.py          │
       │  tools/desktop.py   fare, klavye, pencere    │
       └──────────────────────────────────────────────┘
```

## Talimat Akisi

1. **Giris** — CLI (`agent/cli.py`), GUI (`agent/ui_app.py`) veya zamanlayici (`TaskScheduler`) talimat iletir.
2. **Oncelik** — `Learner.before_run()` ozel komutlari (ne ogrendin, duzeltme) yakalar.
3. **Kisa yollar** — `CodeMode.try_handle()`, `parse_schedule_instruction()`, `instant_reply()` (saat), `parse_followup()` (ikinciyi ac/oku/sil / tekrar), `parse_direct()` / `parse_intent()`.
4. **LLM yolu** — Ollama aciksa `Brain.chat_with_tools()` arac dongusu calistirir.
5. **Arac calistirma** — `_execute_tool()` tum yollarda ortak noktadir; GUI `on_tool` ile canli durum gosterir.
6. **Sonuc** — `action_preamble` + `summarize_tool_outputs`; gecmis SQL'e yazilir; `Learner.after_run()` kullanim/alias ogrenir.

## Katmanlar

### AgentOrchestrator (`agent/orchestrator.py`)

Merkezi koordinator. `_tool_errors` ile gercek basari/hata takibi yapar; string sezgisi kullanmaz. Analiz/salt-okunur kurallar `agent/analysis.py`, dogal dil ozeti `agent/summarize.py`.

### Arac semasi (`agent/tool_schemas.py`)

LLM function-calling JSON'u Pydantic modellerinden uretilir (`TOOL_SCHEMAS` = `build_tool_schemas()`). `TOOL_MAP` calistirilabilir dosya/web/ekran/GUI araclari icerir. `screen_describe` gorsel model gerektirdiginden orchestrator'da ozel ele alinir (`Brain.describe_image`).

Arac govdeleri `files`, `session`, `settings` ve `shell` icindedir. `actions` bu isimleri disari verir. Yamalanan yardimcilar (`run_powershell`, `_reg_dword`, okuyucu/yazici) cagri aninda `actions` uzerinden okunur; sozcuk tablolari `agent/act_words.py` icindedir. Cumle kaliplari `fallback.py` ve `toggle_match.py` icinde kalir.

### Ekrani gorme ve GUI otomasyonu

- `tools/screen.py` — `screen_capture` (Pillow), `screen_read_text` / `find_on_screen` / `click_text` (OCR). `click_text` onay ister.
- `tools/desktop.py` — fare/klavye (`pyautogui`) ve pencere yonetimi (`pygetwindow`). Etkilesimli oldugundan `check_tool` onay ister; `auto_confirm_gui` ile otomatiklestirilir.
- `Brain.describe_image` — ekran goruntusunu Ollama gorsel modeline (base64) gonderir; `vision_model` config anahtari.
- Bagimliliklar opsiyoneldir (`.[desktop]`); kurulu degilse araclar zarif hata dondurur.

### Proaktif tetikleyiciler (`agent/watcher.py`)

- `WatchManager` — `watchdog` ile klasor izler; `path=clipboard` kayitlari pano degisikliginde tetiklenir (`{text}`).
- Pano gecmisi: `clipboard_history` tablosu (son 50). `ensure_clipboard()` zamanlayici acilinca kopyalari kaydeder.
- Cekirdek mantik (`event_matches`, `_should_fire`) kutuphaneden bagimsiz ve birim testli.
- Kayitlar SQL `watches` tablosunda; araclar: `watch_folder`, `list_watches`, `cancel_watch`, `enable_watch`, `disable_watch` (orchestrator'da ozel ele alinir, her degisiklikte `reload`).
- Daemon acilista `scheduler.start()` + `watcher.start()`; Ctrl+C ikisini de durdurur.
- Opsiyonel bagimlilik: `.[triggers]` (watchdog).

### Yerel dosya zekasi (`agent/knowledge.py`)

- `Indexer` — metin belgelerini kelime bazli ortusmeli parcalara boler (`chunk_text`), Ollama `/api/embeddings` ile vektorler, SQL `doc_chunks` tablosuna yazar.
- Arama: sorgu embedding'i ile saklanan parcalar arasinda kosinus benzerligi (`cosine_similarity`), en iyi K sonuc.
- Artimli indeksleme: `mtime` degismeyen dosyalar atlanir. `embed` disindaki mantik kutuphaneden bagimsiz ve testli.
- Araclar: `index_documents`, `search_documents`, `clear_index`, `index_status` (orchestrator'da ozel ele alinir). Model: `embed_model` config.

### Akilli beyin (`agent/brain.py`)

- Cok turlu arac dongusu: tool sonuclari (hatalar dahil) modele geri beslenir; ayni cagri 3 kez tekrarlanirsa dongu kirilir.
- `_final_synthesis` — adim limiti veya dongu kirilinca araclarsiz tek cagri ile toparlayici cevap uretir (kalip mesaj yerine).
- Kendini duzeltme: bir arac ust uste (2.) hata verince modele duzeltme yonlendirmesi (`system`) eklenir.
- `describe_image` — ekran goruntusunu gorsel modele gonderir (vision).

### Sistem paneli (`agent/ui_app.py` + `agent/ui_helpers.py`)

- Sidebar "Sistem Paneli" penceresi: izleyiciler, son `audit.jsonl` kayitlari, indeks ozeti.
- Gorunum metinleri `system_panel_snapshot` / `format_watch_card` / `format_audit_line` ile uretilir (Tk bagimsiz, testli).
- GUI kapanisinda `scheduler.stop()` + `watcher.stop()`.
- `auto_confirm_gui` fare/klavye/pencere onayini atlar; anahtarlar `save_user_flags` ile config.json'a yazilir.
- `notifications` (varsayilan acik) gorev/izleyici bitince Windows toast gosterir; GUI anahtari kalici.
- `agent/win_tray.py` — ctypes tepsi ikonu + `RegisterHotKey` (ek paket yok). Kapatma tepsiye gizler; `Ctrl+Alt+A` goster/gizle. `config.json`: `tray`, `hotkey`.
- `privacy_control` — HKCU ConsentStore (webcam / microphone / location) Allow-Deny. `gizlilik` ve `kamera` sayfa/uygulama olarak kalir.
- `battery_saver_control` / `nearby_share_control` / `airplane_control` — pil tasarrufu (powercfg), yakindan paylas (HKCU), ucak modu (HKLM).
- `explorer_control` — gizli dosya / uzanti / masaustu simge / Win+V pano (HKCU Explorer+Clipboard). `pano gecmisi` ajan listesi, `masaustunu goster` Win+D kalir.
- `accessibility_control` — anlatici/buyutec surec, yuksek kontrast, yapiskan tuslar (SPI) ve renk filtresi (HKCU ColorFiltering). `buyutec` uygulama, `yapiskan notlar` notlar kalir.
- `taskbar_control` — otomatik gizle (`SHAppBarMessage`, Win11 `StuckRects3` yedek), widget dugmesi (`TaskbarDa`), arama kutusu (`SearchboxTaskbarMode`). `widgetler` Win+W, `gorev gorunumu` Win+Tab kalir. Renk filtresi kayit + Magnification invert. `volume_control` mute/unmute Core Audio (tus toggle degil).
- `wifi_control` — `kes` profili koparir, `kapat` NetAdapter radyoyu keser. Yazma izni yoksa `admin_required`.
- `display_control` — `get` acik duzeni okur; yazma DisplaySwitch internal/clone/extend/external. `projeksiyon` Win+P kalir.
- `touchpad_control` / `hotspot_control` / `powerplan_control` / `appearance_control` — pad, hotspot (HKLM), powercfg sema, seffaflik+animasyon. `pil tasarrufu` ve `fare ayarlari` ayri kalir.
- `parse_direct` kontrol parserlari sirali tablo (`goster` list_dir oncesi).
- `notification_control` / `idle_control` / `gamemode_control` / `snippingkey_control` — toast anahtari, ekran/uyku zaman asimi, oyun modu, Print Screen kesme. `bildirimler` Win+N, `ekrani kapat` anlik, `oyun cubugu` Win+G, `kesit al` Win+Shift+S kalir.
- `storage_sense_control` / `rotation_control` — depolama algisi, dondurme kilidi. Gezgin `compact`/`preview`; gorev cubugu `taskview` dugmesi. `depolama` sayfa, `gorev gorunumu` Win+Tab kalir.
- `metered_control` / `snap_control` / `clockseconds_control` / `touchscreen_control` / `capture_control` — kota Wi-Fi (HKLM), snap, saat saniyesi, dokunmatik ekran, Game DVR. `wifi kapat`, `pencere duzeni`, `ekran kaydi`, `dokunmatik pad` ayri kalir.
- `mouseacc_control` — fare ivmesi (SPI). Suzme tuslari (`filter`); gorev cubugu `combine`; gezgin `checkbox`. `fare ayarlari`, `yapiskan tuslar`, `renk filtresi`, `gorev cubugunu gizle` ayri.
- Degistirme tuslari (`togglekeys`) ve fare tuslari (`mousekeys`) SPI. Gorev cubugu `align` (TaskbarAl). Gorunum `scrollbar` / `shake`. `ortala` Ctrl+E, `sola hizala` Win+Left, `asagi kaydir` kaydirma kalir.
- `pointerfx_control` — yazarken imlec (`vanish`) ve fare izi (`trails`). Gorunum `accent` (DWM ColorPrevalence) / `peek` (EnableAeroPeek). `autoplay_control`. `oynat`, `onizleme paneli`, `renk filtresi`, `fare ivmesi` ayri.
- `mono_control` — gezgin `separate` / `compcolor` / `recent`; gorunum `hottrack`; pointerfx `cursorshadow`. `renk filtresi`, `uzerine gelince odakla`, `pencere golgesi`, `gezgini hizli erisim` ayri.
- Gezgin `frequent` / `navexpand` / `allfolders` / `emptydrives`; gorunum `menuanim`. `son dosyalar`, `ekrani genislet`, `gizli dosyalar`, `animasyonlari kapat`, `gezgin menuleri` ayri.
- Gezgin `iconshadow`; gorunum `comboanim` / `tooltipanim` / `selfade` / `smoothscroll`. `pencere golgesi`, `imlec golgesi`, `klasor ipuclari`, `seciliyi sil`, `dogal kaydirma` ayri.
- Gezgin `sharewizard` / `alphasel` / `thumbs` / `overlay`; gorev cubugu `tbanim`. `yakindan paylas`, `animasyonlari kapat`, `seffaflik`, `onizleme paneli`, `kisayol` olusturma ayri.
- Gorunum `tooltipfade` / `menufade` / `flatmenu` / `sssecure`; gezgin `persist`. `ipucu animasyonu`, `menu animasyonu`, `gezgin menuleri`, `ekran koruyucu`, `bilgisayari kilitle`, `numlock acilista` ayri.
- Erisilebilirlik `showsounds` / `autocorrect` / `predict` / `dblspace`; gorunum `clientanim`. `sesi kapat`, `otomatik oynatma`, `yazarken imleci gizle`, `bosluk`, `animasyonlari kapat` ayri.

### Bildirim ve oturum acilisi

- `agent/notify.py` — `winotify` ile kisa toast; kutuphane yoksa `ok=False`.
- `agent/startup.py` — `%APPDATA%\...\Startup\PC-Agent.cmd` yazar (`ui` = launcher, `daemon` = `--daemon`).
- `TaskScheduler.on_complete` ve `WatchManager.on_fire` orchestrator toast'larina baglanir.
- Araclar orchestrator'da ozel: `notify`, `remind`, `enable_startup`, `disable_startup`, `startup_status`. `enable`/`disable` onay ister.
- `remind` / `5 dakika sonra hatirlat ...` once tipinde gorev yazar; calisinca `notify` toast'u gosterir.

### Brain (`agent/brain.py`)

Ollama `/api/chat` (tool calling) ve gerekirse `/api/generate` fallback. Ollama yoksa `fallback.parse_direct()` devreye girer.

### Guvenlik (`agent/safety.py`)

- **Pydantic** (`tool_schemas.py`) — LLM arguman tip/aralik dogrulama
- **Allowlist shell** — `Get-*` vb. salt okunur; boru varsa her segment allowlist'te olmali
- **Blocklist** — `format`, `rm -rf`, `diskpart`, PowerShell `;` / `iex`
- **Onay** — `confirm_action()` CLI input veya GUI dialog (`set_confirm_hook`); `--daemon` onay atlamaz
- **SSRF** — `web_fetch` loopback / ozel IP reddeder; DNS-rebinding'e karsi istek boyunca `getaddrinfo` koruma altinda
- **Path guard** — bos `allowed_roots` guvenli varsayilan; `["*"]` kisitlamayi kapatir
- **Injection** — dosya/web arac ciktilari LLM'e `untrusted_content` isaretiyle gider
- **Geri alinabilirlik** — `delete_path` Geri Donusum Kutusu (`send2trash`), `write_file` atomik + `.bak`

### Path cozumleme (`agent/paths.py`)

Builtin alias'lar mevcut disk/home/proje adaylarindan cozulur (`pas` yoksa `E:\PAS` fallback). `config.json` `path_aliases` ve ogrenilmis alias'lar ustune yazar. `sanitize_path_input` LLM onek/gurultusunu temizler (`d:\\ pas` -> `d:\\pas`); var olan yol alias sonek eslesmesinden once korunur. `actions._expand()` her path isleminde `resolve_path()` cagirir. `list_dir` opsiyonel `recursive=true` ile alt klasorleri tarar.

### Path guard (`agent/path_guard.py`)

Opsiyonel `allowed_roots` config ile yol sinirlamasi. Bos liste = `default_allowed_roots()` (proje koku + ust klasor, PAS, kullanici klasorleri); yalnizca `["*"]` kisitlamayi kapatir. `list_dir` ve var olan klasoru `open_app` ile acmak guard disindadir (yikici degil).

### Veritabani (`agent/db/`)

SQLite: `preferences`, `instruction_history`, `scheduled_tasks`, `task_runs`, `learned_facts`, `usage_log`.

### Zamanlayici (`agent/scheduler.py`)

Arka plan thread'i `due_tasks` sorgular; `run_internal(auto_confirm=True)` ile gorev calistirir. GUI'de `scheduler_in_ui: true` ile otomatik baslar. Sidebar'da gorevleri aktif/pasif yapma ve silme desteklenir; `next_run_at` gosterilir.

### Ses (`agent/voice.py`)

- **TTS** — pyttsx3 (yerel)
- **STT** — Vosk (offline, `models/vosk-tr`) veya Google (internet, `stt_engine: auto`)

## Konfigurasyon (`config.json`)

| Anahtar | Aciklama |
|---------|----------|
| `ollama_url` | Ollama API |
| `auto_confirm_*` | Yazma/shell/silme onay bayraklari |
| `stt_engine` | `auto` / `vosk` / `google` |
| `scheduler_in_ui` | GUI acilisinda zamanlayici |
| `allowed_roots` | Yol kisitlamasi. Bos = guvenli varsayilan; `["*"]` = serbest |
| `path_aliases` | Extra alias haritasi (`{"lab": "D:\\lab"}`) |
| `code_project` | Kod modu klasoru; goreli ise proje kokune baglanir |
| `code_auto_run` | Kod yazinca otomatik calistir (varsayilan `false`) |
| `audit_log` | Arac denetim logu (JSONL); bos = kapali |
| `notifications` | Gorev/izleyici toast'lari (varsayilan `true`) |

## Test Stratejisi

- `pytest` + `tmp_path` — gecici DB, proje dizinine yazilmaz
- `unittest.mock` — Ollama, subprocess, ag cagrilari mock'lanir
- `test_regression.py` — agent.log'dan turetilen bug testleri
- `test_audit.py` — denetim logu; `test_orchestrator.py` uctan uca arac-dongu

### Denetim logu (`agent/audit.py`)

`AuditLog` her arac yurutmesini JSONL satiri olarak yazar (`tool, args, ok, error_code, duration_ms, source, silent`). `source` cagri baglamini (manual/scheduled/task#N) belirtir. Hassas/buyuk alanlar kirpilir. Orchestrator `_execute_tool` sarmalayici olarak sureyi olcer ve kaydeder. Hem `agent.log` (RotatingFileHandler) hem `audit.jsonl` boyut tabanli dondurulur (2 MB, 3 yedek).

## CI

GitHub Actions: `ruff check`, `ruff format --check`, `mypy agent`, `pytest --cov=agent`.

## Paketleme

```bash
pip install -e ".[dev]"
pc-agent "help"
pc-agent-ui
```

Entry point: `agent.cli:main` (CLI), `agent.ui_app:main` (GUI). Versiyon `agent.__version__`.
