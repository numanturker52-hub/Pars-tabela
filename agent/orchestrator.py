from __future__ import annotations

import json
import logging
import re
from typing import Any

from agent.brain import Brain, ollama_available, ollama_status_report
from agent.coding import CodeMode
from agent.db.database import Database
from agent.fallback import CAPABILITIES_TEXT, HELP_TEXT, parse_direct
from agent.learner import Learner
from agent.path_guard import validate_paths_in_args
from agent.paths import resolve_path
from agent.safety import check_tool, confirm_action
from agent.schedule_parser import parse_schedule_instruction
from agent.scheduler import TaskScheduler
from agent.tool_schemas import validate_tool_args
from agent.tools.registry import TOOL_MAP
from agent.ui_helpers import schedule_created_hint
from agent.voice import voice_status


class AgentOrchestrator:
    STRICT_JSON_HINTS = (
        "json envanter",
        "sadece json",
        "yalnizca json",
        "yalnızca json",
        "strict json",
        "json-only",
        "json only",
    )
    STRICT_SECTION_HINTS = (
        "3 bolum",
        "3 bölüm",
        "bulgular",
        "riskler",
        "oncelik aksiyon",
        "öncelik aksiyon",
    )
    STRICT_SOURCE_HINTS = (
        "kaynak",
        "fullname",
        "source citation",
    )

    _STRICT_SECTION_RULES = (
        (
            1,
            "1) Bulgular",
            re.compile(r"(?i)^\s*1[\)\.\-:]*\s*(bulgular|tespitler|findings)\b"),
        ),
        (
            2,
            "2) Riskler",
            re.compile(r"(?i)^\s*2[\)\.\-:]*\s*(riskler|riskler ve etkiler|risks)\b"),
        ),
        (
            3,
            "3) Oncelik Aksiyonlari",
            re.compile(
                r"(?i)^\s*3[\)\.\-:]*\s*"
                r"(oncelik aksiyonlari|öncelik aksiyonları|"
                r"oncelikli aksiyonlar|öncelikli aksiyonlar)\b",
            ),
        ),
    )
    _STRICT_CITED_BULLET_RE = re.compile(
        r"^\s*-\s+.+\[\s*kaynak\s*:\s*[^\[\]]+\]\s*$",
        re.IGNORECASE,
    )
    _STRICT_EMPTY_SECTION_RE = re.compile(
        r"(?i)\b(yok|bulunamadi|bulunamad[iı]|none|n/?a|veri yok|tespit yok|risk yok)\b",
    )
    _ANALYSIS_READONLY_RE = re.compile(
        r"(?i)\b("
        r"analiz|de[gğ]erlendir|kapsaml[iı]\s+rapor|dosya.?bazl[iı]|"
        r"json\s+envanter|kanitli\s+rapor|kanıtlı\s+rapor"
        r")\b",
    )
    _ANALYSIS_PATH_RE = re.compile(
        r"(?i)(?:\"([^\"]+)\"|'([^']+)'|"
        r"([A-Za-z]:\\[^\s\"'`]+)|"
        r"(\\\\[^\s\"'`]+)|"
        r"\b(pas|agent|indirilenler|downloads|masaustu|desktop|belgeler|documents)\b)",
    )
    _ANALYSIS_BLOCKED_TOOLS = frozenset(
        {
            "write_file",
            "copy_path",
            "move_path",
            "delete_path",
            "create_dir",
            "run_powershell",
            "run_cmd",
            "open_app",
            "kill_process",
            "clipboard_write",
            "remember",
            "schedule_task",
            "cancel_scheduled_task",
            "enable_scheduled_task",
            "disable_scheduled_task",
            "web_search",
            "web_fetch",
            "web_research",
        }
    )

    def __init__(self, cfg: dict, auto_yes: bool = False, enable_scheduler: bool = False):
        self.cfg = cfg
        self.auto_yes = auto_yes
        db_path = str(cfg.get("database") or cfg.get("memory_db") or "agent.db")
        self.db = Database(db_path)
        self.learner = Learner(self.db)
        self.coding = CodeMode(self.db, self.cfg, brain=None)
        self.brain = Brain(cfg)
        self.coding.brain = self.brain
        self.logger = self._setup_log(cfg["log_file"])
        self._tool_errors = False
        self._last_run_success = True
        self._last_tool_error: dict | None = None
        self._analysis_readonly = False
        self._current_tools: list[tuple[str, dict]] = []
        self.scheduler = TaskScheduler(
            self.db,
            runner=self.run_internal,
            poll_seconds=int(cfg.get("scheduler_poll_seconds", 15)),
            scheduled_auto_confirm=bool(cfg.get("scheduled_auto_confirm", False)),
        )
        if enable_scheduler:
            self.scheduler.start()

    def _setup_log(self, path: str) -> logging.Logger:
        logger = logging.getLogger("pc_agent")
        logger.setLevel(logging.INFO)
        if not logger.handlers:
            fh = logging.FileHandler(path, encoding="utf-8")
            fh.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
            logger.addHandler(fh)
        return logger

    def _execute_tool(self, name: str, args: dict, silent: bool = False) -> dict:
        validated, verr = validate_tool_args(name, args)
        if verr:
            self._tool_errors = True
            return {"ok": False, "error": verr}
        args = validated or {}

        if self._analysis_readonly and name in self._ANALYSIS_BLOCKED_TOOLS:
            self._tool_errors = True
            return {
                "ok": False,
                "error": (f"Analiz/rapor modunda yazma, silme veya calistirma engellendi ({name})"),
                "error_code": "analysis_readonly",
            }

        path_err = validate_paths_in_args(name, args, self.cfg)
        if path_err:
            self._tool_errors = True
            return {"ok": False, "error": path_err}

        if name == "remember":
            key = args.get("key", "")
            val = args.get("value", "")
            self.db.set_pref(key, val)
            self.db.upsert_learned("preference", key.lower(), val, bump=2)
            self.learner.refresh_path_aliases()
            return {"ok": True, "saved": args}

        if name == "schedule_task":
            parsed = {
                "instruction": args["instruction"],
                "schedule_type": args["schedule_type"],
                "schedule_value": args["schedule_value"],
            }
            return self.scheduler.schedule_from_parsed(parsed, name=args.get("name", ""))

        if name == "list_scheduled_tasks":
            tasks = self.db.list_tasks()
            return {"ok": True, "tasks": tasks, "count": len(tasks)}

        if name == "cancel_scheduled_task":
            ok = self.db.delete_task(int(args["task_id"]))
            return {"ok": ok, "deleted": int(args["task_id"])}

        if name == "enable_scheduled_task":
            ok = self.db.set_task_enabled(int(args["task_id"]), True)
            return {"ok": ok}

        if name == "disable_scheduled_task":
            ok = self.db.set_task_enabled(int(args["task_id"]), False)
            return {"ok": ok}

        fn = TOOL_MAP.get(name)
        if not fn:
            return {"ok": False, "error": f"Bilinmeyen arac: {name}"}

        decision = check_tool(name, args, self.cfg)
        if not decision.allowed:
            return {"ok": False, "error": decision.reason}

        if decision.needs_confirm:
            auto_ok = self.auto_yes or self.cfg.get("_scheduled_auto_confirm")
            if auto_ok:
                pass
            elif silent:
                self._tool_errors = True
                return {
                    "ok": False,
                    "error": (
                        "Zamanlanmis gorev onay gerektiriyor "
                        "(scheduled_auto_confirm kapali veya etkilesim yok)"
                    ),
                    "error_code": "confirm_required",
                }
            else:
                desc = f"{name}({json.dumps(args, ensure_ascii=False)}) — {decision.reason}"
                if not confirm_action(desc, auto_yes=False):
                    self._tool_errors = True
                    return {
                        "ok": False,
                        "error": "Kullanici iptal etti",
                        "error_code": "user_cancelled",
                    }

        try:
            result = fn(**args)
            self.logger.info("TOOL %s %s => %s", name, args, str(result)[:500])
            if hasattr(self, "_current_tools"):
                self._current_tools.append((name, dict(args)))
            if isinstance(result, dict) and result.get("ok") is False:
                self._tool_errors = True
                self._last_tool_error = result
            return result
        except TypeError as e:
            return {"ok": False, "error": f"Parametre hatasi: {e}"}
        except Exception as e:
            self.logger.exception("Tool hatasi %s", name)
            return {"ok": False, "error": str(e)}

    def run_internal(
        self,
        instruction: str,
        auto_confirm: bool = False,
        source: str = "manual",
    ) -> str:
        prev_sched = self.cfg.get("_scheduled_auto_confirm", False)
        prev_auto_yes = self.auto_yes
        allow_auto = auto_confirm and bool(self.cfg.get("scheduled_auto_confirm", False))
        if allow_auto:
            self.cfg["_scheduled_auto_confirm"] = True
            self.auto_yes = True
        try:
            is_scheduled = source.startswith("scheduled") or source.startswith("task#")
            return self._run_core(instruction, source=source, silent=is_scheduled)
        finally:
            self.cfg["_scheduled_auto_confirm"] = prev_sched
            self.auto_yes = prev_auto_yes

    def run(self, instruction: str) -> str:
        return self.run_internal(instruction, auto_confirm=self.auto_yes, source="manual")

    def _run_core(self, instruction: str, source: str = "manual", silent: bool = False) -> str:
        instruction = instruction.strip()
        strict_mode = self._is_strict_analysis_mode(instruction)
        self._analysis_readonly = strict_mode or self._is_analysis_readonly_mode(instruction)
        self._current_tools = []
        self._tool_errors = False
        self._last_run_success = True
        self._last_tool_error = None
        result = ""

        try:
            if not instruction:
                return "Bos talimat."

            meta = self.learner.before_run(instruction)
            if meta is not None:
                result = meta
                self.db.add_history(instruction, result, source=source)
                return result

            if instruction.lower() in ("help", "yardim", "?"):
                return HELP_TEXT.strip()

            if re.search(
                r"(?i)(neler yapabil|ne yapabil|yetenek|ozellik|özellik|"
                r"bana anlat|neler yaparsin|neler yaparsın|nasil kullan|nasıl kullan)",
                instruction,
            ):
                result = CAPABILITIES_TEXT.strip()
                self.db.add_history(instruction, result, source=source)
                return result

            if re.search(
                r"(?i)ollama\s*(calis|cali[sş]|çal[iı][sş]|durum|status|hazir|hazır|var\s*m[iı])",
                instruction,
            ):
                result = ollama_status_report(self.cfg["ollama_url"], self.cfg["model"])
                self.db.add_history(instruction, result, source=source)
                return result

            if re.search(r"(?i)ses\s*(durum|status|ayar)", instruction):
                result = voice_status(self.cfg)
                self.db.add_history(instruction, result, source=source)
                return result

            code_out = self.coding.try_handle(instruction)
            if code_out is not None:
                self.db.add_history(instruction, code_out, source=source)
                result = code_out
                low_out = code_out.lower()
                if any(
                    x in low_out[:500]
                    for x in ("hata:", "iptal", "yazma hatasi", "calistirma: hata")
                ):
                    self._tool_errors = True
                return result

            self.logger.info("INSTRUCTION [%s]: %s", source, instruction)

            sched = parse_schedule_instruction(instruction)
            if sched:
                if sched.get("action") == "list_tasks":
                    tasks = self.db.list_tasks()
                    if not tasks:
                        return "Zamanlanmis gorev yok."
                    lines = ["Zamanlanmis gorevler:"]
                    for t in tasks:
                        st = "AKTIF" if t["enabled"] else "PASIF"
                        lines.append(
                            f"  #{t['id']} [{st}] {t['schedule_type']} {t['schedule_value']} "
                            f"-> {t['instruction'][:80]} | sonraki: {t['next_run_at']}"
                        )
                    result = "\n".join(lines)
                    self.db.add_history(instruction, result, source=source)
                    return result

                if sched.get("action") == "cancel_task":
                    ok = self.db.delete_task(sched["task_id"])
                    result = f"Gorev #{sched['task_id']} silindi." if ok else "Gorev bulunamadi."
                    self.db.add_history(instruction, result, source=source)
                    return result

                if sched.get("action") == "disable_task":
                    ok = self.db.set_task_enabled(sched["task_id"], False)
                    result = f"Gorev #{sched['task_id']} durduruldu." if ok else "Gorev bulunamadi."
                    self.db.add_history(instruction, result, source=source)
                    return result

                if sched.get("action") == "enable_task":
                    ok = self.db.set_task_enabled(sched["task_id"], True)
                    result = f"Gorev #{sched['task_id']} aktif." if ok else "Gorev bulunamadi."
                    self.db.add_history(instruction, result, source=source)
                    return result

                if "instruction" in sched:
                    res = self.scheduler.schedule_from_parsed(sched)
                    if res.get("ok"):
                        result = (
                            f"Gorev planlandi #{res['task_id']}: {res['instruction']}\n"
                            f"  Tip: {res['schedule_type']} | Deger: {res['schedule_value']}\n"
                            f"  Ilk calisma: {res['next_run_at']}\n"
                            f"{schedule_created_hint(self.cfg)}"
                        )
                    else:
                        result = f"Planlama hatasi: {res.get('error')}"
                    self.db.add_history(instruction, result, source=source)
                    return result

            if self._analysis_readonly:
                inv = self._build_analysis_inventory(instruction, silent=silent)
                if strict_mode:
                    ctx = inv
                else:
                    ctx = self.db.context_block()
                    learn_ctx = self.learner.context_block()
                    if learn_ctx:
                        ctx = ctx + "\n\n" + learn_ctx
                    if inv:
                        ctx = (ctx + "\n\n" + inv).strip() if ctx else inv
            elif strict_mode:
                ctx = ""
            else:
                ctx = self.db.context_block()
                learn_ctx = self.learner.context_block()
                if learn_ctx:
                    ctx = ctx + "\n\n" + learn_ctx

            def tool_fn(name: str, args: dict) -> dict:
                return self._execute_tool(name, args, silent=silent)

            direct = parse_direct(instruction)
            if direct is not None:
                outputs = [self._execute_tool(n, a, silent=silent) for n, a in direct]
                result = self._summarize(instruction, outputs)
                self.db.add_history(instruction, result, source=source)
                return result

            if ollama_available(self.cfg["ollama_url"]):
                try:
                    answer = self.brain.chat_with_tools(instruction, ctx, tool_fn)
                    result = self._clean_llm_answer(answer)
                    if strict_mode:
                        result = self._sanitize_strict_analysis_output(result)
                    self.db.add_history(instruction, result, source=source)
                    return result
                except RuntimeError as e:
                    result = str(e)
                    self.db.add_history(instruction, result, source=source)
                    return result
                except Exception as e:
                    result = (
                        f"Ollama hatasi: {e}\n\n"
                        f"{ollama_status_report(self.cfg['ollama_url'], self.cfg['model'])}"
                    )
                    self.db.add_history(instruction, result[:8000], source=source)
                    return result

            result = (
                "Talimat anlasilamadi ve Ollama calismiyor.\n"
                "Cozum:\n"
                "  1) Ollama kur: https://ollama.com\n"
                "  2) Model indir: ollama pull llama3.2:3b\n"
                "  3) Acik komut veya planlama kullan\n\n" + HELP_TEXT.strip()
            )
            self.db.add_history(instruction, result[:500], source=source)
            return result

        finally:
            self._analysis_readonly = False
            if result:
                self._last_run_success = not self._tool_errors
                self.learner.after_run(
                    instruction,
                    result,
                    self._current_tools,
                    self._last_run_success,
                    last_error=self._last_tool_error,
                )

    def _summarize(self, instruction: str, outputs: list[dict]) -> str:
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
                        import json as _json

                        data = _json.loads(raw)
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
            elif "matches" in o:
                lines.append(f"{len(o['matches'])} eslesme:")
                for m in o["matches"][:15]:
                    lines.append(f"  {m}")
            elif "results" in o and isinstance(o["results"], list):
                count = o.get("count", len(o["results"]))
                lines.append(f"Internet aramasi: {o.get('query', '')} ({count} sonuc)\n")
                for i, r in enumerate(o["results"][:8], 1):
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
            elif "path" in o:
                lines.append(f"Tamam: {o.get('path') or o.get('destination') or o.get('opened')}")
            else:
                lines.append(json.dumps(o, ensure_ascii=False)[:300])

        if not lines:
            return f"Islem tamam ({ok} basarili, {fail} hata)."
        return "\n".join(lines)

    def _clean_llm_answer(self, answer: str) -> str:
        """Sahte/hatali JSON arac cevaplarini temizler."""
        text = answer.strip()
        if text.startswith("{") and "name" in text and "parameters" in text:
            try:
                data = json.loads(text)
                name = data.get("name") or data.get("tool")
                if name and name not in TOOL_MAP:
                    return (
                        f"Bu islem icin arac bulunamadi ({name}).\n"
                        "Lutfen daha acik yazin, ornek:\n"
                        "  pas klasorundeki dosyalari sirala\n"
                        "  listele E:\\PAS"
                    )
            except json.JSONDecodeError:
                pass
        return answer

    @classmethod
    def _is_analysis_readonly_mode(cls, instruction: str) -> bool:
        """Analiz/rapor talimatlarinda yan etki (silme/yazma/shell) engellenir."""
        return bool(cls._ANALYSIS_READONLY_RE.search(instruction or ""))

    @classmethod
    def _extract_analysis_roots(cls, instruction: str) -> list[str]:
        """Analiz talimatindan yerel kok yollari cikarir."""
        roots: list[str] = []
        seen: set[str] = set()
        for m in cls._ANALYSIS_PATH_RE.finditer(instruction or ""):
            raw = next((g for g in m.groups() if g), "")
            if not raw:
                continue
            path = resolve_path(raw.strip().rstrip(".,;:"))
            key = path.lower()
            if key in seen:
                continue
            seen.add(key)
            roots.append(path)
            if len(roots) >= 2:
                break
        return roots

    def _build_analysis_inventory(self, instruction: str, *, silent: bool = False) -> str:
        """Analiz icin recursive list_dir envanteri olusturur (kanit baglami)."""
        roots = self._extract_analysis_roots(instruction)
        if not roots:
            return ""
        blocks: list[str] = ["Yerel envanter (kanit — uydurma yasak):"]
        for root in roots:
            out = self._execute_tool(
                "list_dir",
                {"path": root, "pattern": "*", "recursive": True},
                silent=silent,
            )
            if not out.get("ok"):
                blocks.append(f"- {root}: HATA {out.get('error', '?')}")
                continue
            items = out.get("items") or []
            blocks.append(f"- {out.get('path', root)}: {len(items)} oge")
            for item in items[:80]:
                kind = "dir" if item.get("is_dir") else "file"
                size = item.get("size", 0)
                blocks.append(f"  [{kind}] {item.get('path')} | {size}")
            if len(items) > 80:
                blocks.append(f"  ... ve {len(items) - 80} oge daha")
        return "\n".join(blocks)

    @classmethod
    def _is_strict_analysis_mode(cls, instruction: str) -> bool:
        text = instruction.lower()
        has_strict_json_hint = any(k in text for k in cls.STRICT_JSON_HINTS)
        has_section_hint = any(k in text for k in cls.STRICT_SECTION_HINTS)
        has_source_hint = any(k in text for k in cls.STRICT_SOURCE_HINTS)
        if has_strict_json_hint and (has_section_hint or has_source_hint):
            return True
        has_json = "json" in text
        has_sources = "kaynak" in text or "source" in text or "fullname" in text
        has_three_sections = bool(
            re.search(
                r"(?i)(3\s*(bolum|bölüm)|1[\)\.]?.*bulgular.*2[\)\.]?.*riskler.*3[\)\.]?)",
                text,
            ),
        )
        return has_json and has_sources and has_three_sections

    @classmethod
    def _match_strict_section_header(cls, line: str) -> tuple[int, str] | None:
        for section_id, canonical_header, pattern in cls._STRICT_SECTION_RULES:
            if pattern.match(line):
                return section_id, canonical_header
        return None

    @classmethod
    def _sanitize_strict_analysis_output(cls, text: str) -> str:
        lines = text.splitlines()
        sections: dict[int, dict[str, Any]] = {
            section_id: {
                "header": canonical,
                "items": [],
                "has_no_data": False,
                "seen": False,
            }
            for section_id, canonical, _ in cls._STRICT_SECTION_RULES
        }
        current_section: int | None = None

        for raw_line in lines:
            line = raw_line.strip()
            if not line:
                continue

            header = cls._match_strict_section_header(line)
            if header:
                section_id, header_text = header
                sections[section_id]["header"] = header_text
                sections[section_id]["seen"] = True
                current_section = section_id
                continue

            if current_section is None:
                continue

            if cls._STRICT_CITED_BULLET_RE.match(line):
                items = sections[current_section]["items"]
                assert isinstance(items, list)
                items.append(line)
                continue

            if cls._STRICT_EMPTY_SECTION_RE.search(line):
                sections[current_section]["has_no_data"] = True

        out_lines: list[str] = []
        for section_id, _, _ in cls._STRICT_SECTION_RULES:
            sec = sections[section_id]
            if not sec["seen"]:
                continue

            out_lines.append(str(sec["header"]))
            items = sec["items"]
            assert isinstance(items, list)
            if items:
                out_lines.extend(str(x) for x in items)
            elif sec["has_no_data"]:
                out_lines.append("- Yok [kaynak: N/A]")

        return "\n".join(out_lines).strip()
