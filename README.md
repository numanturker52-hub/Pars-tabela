# PC Agent

Yerel Windows otomasyon ajanı: doğal dil talimatları, dosya işlemleri, web araması, kod modu ve SQL tabanlı zamanlayıcı.

## İsimlendirme

| Alan | Değer |
|------|--------|
| Python paketi / CLI | `pc-agent` (`pip install -e .` → `pc-agent`) |
| GitHub deposu | [Pars-tabela](https://github.com/numanturker52-hub/Pars-tabela) |

Paket adı `pc-agent`; depo adı tarihsel olarak `Pars-tabela` kaldı. Kurulum ve import için her zaman `pc-agent` / `agent` paketini kullanın.

Depo: https://github.com/numanturker52-hub/Pars-tabela

## Kurulum

```bash
pip install -e ".[dev]"
pre-commit install          # opsiyonel: commit oncesi ruff + pytest
```

Yalnızca çalışma zamanı bağımlılıkları: `pip install -r requirements.txt`.

Windows kısayolu için `KURULUM.bat` veya `pip install -e .` sonrası `pc-agent`.

## Kullanım

```bash
pc-agent "pas klasorundeki dosyalari listele"
pc-agent -i                    # interaktif mod
pc-agent --daemon              # zamanlayici servisi
pc-agent-ui                    # grafik arayuz
python ui_app.py               # ayni GUI (paket yonlendiricisi)
```

## Test

```bash
pytest tests/ -v --cov=agent
ruff check agent tests
mypy agent
```

Coverage eşiği: %80.

## Yapılandırma

`config.json` — Ollama URL, onay bayrakları, `stt_engine`, `allowed_roots`, `scheduler_in_ui`, `tray`, `hotkey`.

- `scheduler_in_ui: true` — GUI açılınca zamanlayıcı otomatik başlar (önerilen).
- `allowed_roots` — boşsa güvenli varsayılan kökler (proje, Desktop/Downloads/Documents, PAS). Tüm yollar için `["*"]`.
- `code_auto_run: false` — kod yazınca otomatik çalıştırma kapalı (güvenli varsayılan).
- `code_project` göreli ise proje köküne bağlanır (`code` → `<repo>/code`).
- `--daemon` tehlikeli işlemleri otomatik onaylamaz; bunun için `scheduled_auto_confirm: true` gerekir.
- `model` varsayılanı `llama3.2:3b` (hafif). Araç çağırma için `llama3.1:8b` veya native tools destekleyen daha büyük bir model önerilir.

## Dokumantasyon

- [ARCHITECTURE.md](ARCHITECTURE.md) — katmanlar ve veri akisi
- [CHANGELOG.md](CHANGELOG.md) — sürüm notları

```
pc-agent / pc-agent-ui → AgentOrchestrator
  ├── analysis + summarize
  ├── Database (SQLite)
  ├── Brain (Ollama + fallback)
  ├── CodeMode
  ├── TaskScheduler
  ├── Learner
  ├── safety + tool_schemas (Pydantic, tek kaynak)
  └── tools/ (actions, web)
```
