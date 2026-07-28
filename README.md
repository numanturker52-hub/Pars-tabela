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
python ui_app.py               # grafik arayuz
```

## Test

```bash
pytest tests/ -v --cov=agent
ruff check agent tests
mypy agent
```

Coverage eşiği: %80.

## Yapılandırma

`config.json` — Ollama URL, onay bayrakları, `stt_engine`, `allowed_roots`, `scheduler_in_ui`.

- `scheduler_in_ui: true` — GUI açılınca zamanlayıcı otomatik başlar (önerilen).
- `allowed_roots: []` — boşsa tüm yollar serbest; doluysa yalnızca listelenen kökler.

## Dokumantasyon

- [ARCHITECTURE.md](ARCHITECTURE.md) — katmanlar ve veri akisi
- [CHANGELOG.md](CHANGELOG.md) — sürüm notları

```
agent.py / ui_app.py → AgentOrchestrator
  ├── Database (SQLite)
  ├── Brain (Ollama + fallback)
  ├── CodeMode
  ├── TaskScheduler
  ├── Learner
  ├── safety + tool_schemas (Pydantic)
  └── tools/ (actions, web)
```
