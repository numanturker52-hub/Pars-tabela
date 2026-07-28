# PC Agent — Mimari

## Genel Bakis

PC Agent, Windows uzerinde calisan yerel bir otomasyon ajanidir. Kullanici talimatini alir, guvenlik katmanindan gecirir, uygun araci calistirir ve sonucu loglar / ogrenir.

```
┌─────────────┐     ┌─────────────┐
│  agent.py   │     │  ui_app.py  │
│  (CLI)      │     │  (GUI)      │
└──────┬──────┘     └──────┬──────┘
       │                   │
       └─────────┬─────────┘
                 ▼
       ┌─────────────────────┐
       │  AgentOrchestrator  │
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
       ┌─────────────────────┐
       │  tools/actions.py   │
       │  tools/web.py       │
       └─────────────────────┘
```

## Talimat Akisi

1. **Giris** — CLI (`agent/cli.py`), GUI (`ui_app.py`) veya zamanlayici (`TaskScheduler`) talimat iletir.
2. **Oncelik** — `Learner.before_run()` ozel komutlari (ne ogrendin, duzeltme) yakalar.
3. **Kisa yollar** — `CodeMode.try_handle()`, `parse_schedule_instruction()`, `parse_direct()` (Ollama yokken).
4. **LLM yolu** — Ollama aciksa `Brain.chat_with_tools()` arac dongusu calistirir.
5. **Arac calistirma** — `_execute_tool()` tum yollarda ortak noktadir.
6. **Sonuc** — Gecmis SQL'e yazilir; `Learner.after_run()` kullanim/alias ogrenir.

## Katmanlar

### AgentOrchestrator (`agent/orchestrator.py`)

Merkezi koordinator. `_tool_errors` ile gercek basari/hata takibi yapar; string sezgisi kullanmaz.

### Brain (`agent/brain.py`)

Ollama `/api/chat` (tool calling) ve gerekirse `/api/generate` fallback. Ollama yoksa `fallback.parse_direct()` devreye girer.

### Guvenlik (`agent/safety.py`)

- **Pydantic** (`tool_schemas.py`) — LLM arguman tip/aralik dogrulama
- **Allowlist shell** — `Get-*`, `dir` vb. salt okunur; diger shell komutlari onay ister
- **Blocklist** — `format`, `rm -rf`, `diskpart` vb. tehlikeli kalıplar
- **Onay** — `confirm_action()` CLI input veya GUI dialog (`set_confirm_hook`)

### Path cozumleme (`agent/paths.py`)

Statik + ogrenilmis alias'lar (`pas` → `E:\PAS`). `sanitize_path_input` LLM onek/gurultusunu temizler; `actions._expand()` her path isleminde `resolve_path()` cagirir. `list_dir` opsiyonel `recursive=true` ile alt klasorleri tarar.

### Path guard (`agent/path_guard.py`)

Opsiyonel `allowed_roots` config ile yol sinirlamasi.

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
| `allowed_roots` | Opsiyonel path kisitlamasi (`status.py` bos ise ipucu gosterir) |

## Test Stratejisi

- `pytest` + `tmp_path` — gecici DB, proje dizinine yazilmaz
- `unittest.mock` — Ollama, subprocess, ag cagrilari mock'lanir
- `test_regression.py` — agent.log'dan turetilen bug testleri

## CI

GitHub Actions: `ruff check`, `ruff format --check`, `mypy agent`, `pytest --cov=agent`.

## Paketleme

```bash
pip install -e ".[dev]"
pc-agent "help"
```

Entry point: `agent.cli:main` — versiyon `agent.__version__`.
