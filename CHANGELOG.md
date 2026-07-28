# Changelog

## [1.1.10] — 2026-07-28

### Arayuz
- Sidebar metinleri UTF-8 Turkce (Zamanlanmış Görevler, Gönder, …)
- Gorev karti metinleri `agent/ui_helpers` ile uretiliyor (Tk bagimsiz test)

### Yapilandirma / UX
- `config.json` `scheduler_in_ui: true` (yerel sapma giderildi)
- Gorev planlama mesaji: GUI zamanlayici aciksa otomatik calisma ipucu
- `status.py` `allowed_roots` durum satiri
- README: paket `pc-agent` / depo `Pars-tabela` cift kimlik notu

### Kalite
- `tests/test_ui_helpers.py` eklendi

## [1.1.9] — 2026-07-28

### Arayuz
- Zamanlanmis gorev panelinde Aktif/Pasif ve Sil kontrolleri; `next_run_at` gosterimi
- Gorev listesi 15 sn'de bir otomatik yenilenir

### Muhendislik
- `scheduler_in_ui` varsayilani `true` (ARCHITECTURE ile uyumlu)
- Orchestrator: schedule CRUD / NL enable-disable-cancel ve silent onay testleri

## [1.1.8] — 2026-07-28

### Guvenlik / Stabilite
- Analiz/rapor modunda `web_search` / `web_fetch` / `web_research` engelleniyor
- Yerel path tespit edilince otomatik recursive `list_dir` envanteri LLM baglamina ekleniyor

## [1.1.7] — 2026-07-28

### Duzeltmeler
- Fallback: recursive ipucu path'e karismiyordu; "listele pas recursive" artik `E:\\PAS` + `recursive=true`

## [1.1.6] — 2026-07-28

### Duzeltmeler
- Fallback: "recursive/rekursif/alt klasorler dahil" ipucu gelince `list_dir` icin `recursive: true` kullaniliyor

### Kalite
- Recursive ayrıştırma testleri eklendi

## [1.1.5] — 2026-07-28

### Duzeltmeler
- Generate-fallback tool JSON parser artik ic ice `args` nestini destekliyor

### Kalite
- Coverage esigi %70 → %80
- Brain ve subprocess_win test kapsami genisletildi
- README'ye GitHub depo baglantisi eklendi

## [1.1.4] — 2026-07-28

### Muhendislik
- Git deposu baslatildi (`.gitignore` ile)
- Kullanilmayan `file_watch_rules` semadan cikarildi
- `actions` / `coding` / `voice` test kapsami genisletildi (STT mock yollari dahil)

## [1.1.3] — 2026-07-28

### Guvenlik
- Analiz/rapor modunda yazma, silme, shell ve zamanlayici araclari engelleniyor (`analysis_readonly`)
- `run_cmd` artik `shell=False` ile `cmd /d /s /c` uzerinden calisir

### Muhendislik
- `requirements.txt` yalnizca runtime bagimliliklari icerir
- CI: mypy `continue-on-error` kaldirildi; tip hatalari giderildi

## [1.1.2] — 2026-07-28

### Duzeltmeler
- `compute_next_run` daily/weekly artik `after` referans gununu kullanir (`_today_at` + `datetime.now` bugi)
- LLM path gurultusu temizligi: `ADIM-1:` onekleri ve `E:\Agent bu...` kirpik yollar
- `list_dir` icin `recursive` parametresi
- `schema.sql` `auto_confirm` varsayilani 0; `file_watch_rules` rezerve olarak isaretlendi

### Kalite
- `.gitignore` eklendi
- Surum `1.1.2` ile senkronlandi

## [1.1.1] — 2026-07-08

### Guvenlik
- Zamanlanmis gorevlerde onay bypass kapatildi; `scheduled_auto_confirm` varsayilani `false`
- Zamanlanmis calismada onay gereken adimlar etkilesimsiz modda engelleniyor (`confirm_required`)
- `path_guard` `open_app.target` icin de `allowed_roots` denetimi yapiyor (path benzeri hedeflerde)
- Web iceriginin talimat olmadigi sistem promptuna acikca eklendi

### Duzeltmeler
- `fallback` copy/move parser: ayiricisiz iki-serbest-arguman fallback kaldirildi
- Bosluklu yol adlari icin tirnakli parse destegi eklendi
- `Database` baglantilari context manager ile her islemin sonunda kapatiliyor
- `TOOL_PROMPT` artik `TOOL_MAP` + orchestrator araclariyla dinamik senkron
- `Learner` duzeltme baglantisi serbest hata metni yerine `error_code/path` ile guclendirildi
- `CodeMode.generate_code` LLM yoksa net hata veren fallback uretiyor

### Kalite
- `ruff` tum uyarilar temizlendi
- Testler guncellendi: scheduler onay davranisi, quoted path parse, structured learner error, path guard
- Test sonucu: 150 passed

## [1.1.0] — 2026-07-07

### Guvenlik
- Pydantic ile tool arguman dogrulama (`tool_schemas.py`)
- Shell allowlist (salt okunur komutlar otomatik gecer)
- `open_app` / `run_cmd` meta-karakter filtresi
- Opsiyonel `allowed_roots` path kisitlamasi
- Kod calistirma onay katmani

### Duzeltmeler
- `web_search` / `web_research` tip coercion (LLM string/None args)
- Path alias tum arac yollarinda (`resolve_path`)
- PowerShell UTF-8 encoding
- GUI onay diyalogu X-kapatma deadlock
- Basari tespiti `_tool_errors` ile (string sezgisi kaldirildi)

### Ozellikler
- Offline STT (Vosk) + `stt_engine` config
- UI acilisinda TaskScheduler (`scheduler_in_ui`)
- `pc-agent` CLI entry point (`pyproject.toml`)

### Muhendislik
- 142 pytest, %70+ coverage
- pre-commit (ruff + pytest)
- GitHub Actions CI
- ARCHITECTURE.md

## [1.0.0] — Ilk surum

- Ollama + fallback dogal dil
- SQLite hafiza, zamanlayici, ogrenme
- GUI (CustomTkinter)
