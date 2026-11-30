from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Callable
from logging.handlers import RotatingFileHandler

from agent.analysis import (
    analysis_tool_allowed,
    extract_analysis_roots,
    is_analysis_readonly_mode,
    is_strict_analysis_mode,
    sanitize_strict_analysis_output,
)
from agent.audit import AuditLog, safe_args
from agent.brain import Brain, model_identity_reply, ollama_available, ollama_status_report
from agent.language import is_model_question
from agent.coding import CodeMode
from agent.db.database import Database
from agent.fallback import (
    CAPABILITIES_TEXT,
    HELP_TEXT,
    instant_reply,
    is_followup_phrase,
    is_retry_instruction,
    is_why_last_failed,
    normalize_instruction,
    parse_direct,
    parse_followup,
    parse_intent,
    parse_web_query,
)
from agent.knowledge import Indexer
from agent.learner import Learner
from agent.notify import show_toast
from agent.path_guard import validate_paths_in_args
from agent.safety import check_tool, confirm_action
from agent.schedule_parser import (
    build_reminder,
    complete_pending_schedule,
    is_notify_instruction,
    parse_schedule_instruction,
)
from agent.scheduler import TaskScheduler
from agent.startup import disable_startup, enable_startup, startup_status
from agent.summarize import clean_llm_answer, summarize_tool_outputs
from agent.tool_schemas import validate_tool_args
from agent.tools.actions import clipboard_write, resolve_open_target
from agent.tools.registry import TOOL_MAP
from agent.tools.screen import screen_capture
from agent.ui_helpers import action_preamble, schedule_created_hint
from agent.voice import voice_status
from agent.watcher import WatchManager

_BENIGN_OPEN_RE = re.compile(
    r"(?i)(chrome|msedge|firefox|notepad|calc|spotify|"
    r"https?://|ms-settings:|outlookmail:|microsoft-edge:)"
)


def _benign_scheduled_open(target: str | None) -> bool:
    raw = str(target or "")
    if _BENIGN_OPEN_RE.search(raw):
        return True
    resolved = resolve_open_target(raw)
    return bool(resolved and _BENIGN_OPEN_RE.search(resolved))


class AgentOrchestrator:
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
        self.audit = AuditLog(cfg.get("audit_log") or None)
        self._tool_errors = False
        self._last_run_success = True
        self._last_tool_error: dict | None = None
        self._last_items: list[dict] = []
        self._last_path: str | None = None
        self._last_user_instruction = ""
        self._last_action: dict | None = None
        self._analysis_readonly = False
        self._current_tools: list[tuple[str, dict]] = []
        self._current_source = "manual"
        self._pending_schedule: dict | None = None
        self.on_tool: Callable[[str, dict], None] | None = None
        self.scheduler = TaskScheduler(
            self.db,
            runner=self.run_internal,
            poll_seconds=int(cfg.get("scheduler_poll_seconds", 15)),
            scheduled_auto_confirm=bool(cfg.get("scheduled_auto_confirm", False)),
            on_complete=self._notify_task_done,
            wake_pc=bool(cfg.get("wake_pc_for_tasks", True)),
        )
        self.watcher = WatchManager(self.db, self.run_internal, on_fire=self._notify_watch_fired)
        self.indexer = Indexer(
            self.db, cfg["ollama_url"], cfg.get("embed_model", "nomic-embed-text")
        )
        if enable_scheduler:
            self.scheduler.start()
            self.watcher.start()
            self.watcher.ensure_clipboard()

    def _setup_log(self, path: str) -> logging.Logger:
        logger = logging.getLogger("pc_agent")
        logger.setLevel(logging.INFO)
        if not logger.handlers:
            fh = RotatingFileHandler(path, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
            fh.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
            logger.addHandler(fh)
        return logger

    def _notify_task_done(self, task: dict, status: str, result: str) -> None:
        if not self.cfg.get("notifications", True):
            return
        if status == "ok" and is_notify_instruction(str(task.get("instruction") or "")):
            return
        try:
            title = f"Gorev #{task.get('id', '?')} {status}"
            show_toast(title, str(result or "")[:180])
        except Exception:
            self.logger.exception("Gorev bildirimi hatasi")

    def _notify_watch_fired(self, watch: dict, src_path: str, instruction: str) -> None:
        if not self.cfg.get("notifications", True):
            return
        try:
            title = f"Izleyici #{watch.get('id', '?')}"
            show_toast(title, f"{src_path[:80]} -> {instruction[:80]}")
        except Exception:
            self.logger.exception("Izleyici bildirimi hatasi")

    def _execute_tool(self, name: str, args: dict, silent: bool = False) -> dict:
        if callable(self.on_tool) and not silent:
            try:
                self.on_tool(name, args if isinstance(args, dict) else {})
            except Exception:
                self.logger.exception("on_tool hatasi")
        start = time.perf_counter()
        result = self._execute_tool_inner(name, args, silent=silent)
        duration_ms = int((time.perf_counter() - start) * 1000)
        if hasattr(self, "_current_tools"):
            self._current_tools.append((name, dict(args) if isinstance(args, dict) else {}))
        self.audit.record(
            tool=name,
            args=safe_args(args if isinstance(args, dict) else {}),
            ok=result.get("ok") if isinstance(result, dict) else None,
            error_code=result.get("error_code") if isinstance(result, dict) else None,
            duration_ms=duration_ms,
            source=getattr(self, "_current_source", "manual"),
            silent=silent,
        )
        return result

    def _execute_tool_inner(self, name: str, args: dict, silent: bool = False) -> dict:
        validated, verr = validate_tool_args(name, args)
        if verr:
            self._tool_errors = True
            return {"ok": False, "error": verr}
        args = validated or {}

        if self._analysis_readonly and not analysis_tool_allowed(name):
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
            tid = int(args["task_id"])
            ok = self.db.delete_task(tid)
            if ok:
                self.scheduler.sync_windows_wake(tid, deleted=True)
            return {"ok": ok, "deleted": tid}

        if name == "enable_scheduled_task":
            tid = int(args["task_id"])
            ok = self.db.set_task_enabled(tid, True)
            if ok:
                self.scheduler.sync_windows_wake(tid)
            return {"ok": ok}

        if name == "disable_scheduled_task":
            tid = int(args["task_id"])
            ok = self.db.set_task_enabled(tid, False)
            if ok:
                self.scheduler.sync_windows_wake(tid)
            return {"ok": ok}

        if name == "watch_folder":
            watch_id = self.db.add_watch(
                path=args["path"],
                instruction=args["instruction"],
                events=args.get("events", "created,modified"),
                patterns=args.get("patterns", "*"),
                name=args.get("name", ""),
                recursive=bool(args.get("recursive", False)),
                debounce_secs=int(args.get("debounce_secs", 5)),
            )
            self.watcher.reload()
            return {
                "ok": True,
                "watch_id": watch_id,
                "path": args["path"],
                "events": args.get("events", "created,modified"),
                "patterns": args.get("patterns", "*"),
            }

        if name == "watch_clipboard":
            watch_id = self.db.add_watch(
                path="clipboard",
                instruction=args["instruction"],
                events="modified",
                patterns=args.get("patterns", "*"),
                name=args.get("name", "") or "pano",
                debounce_secs=int(args.get("debounce_secs", 5)),
            )
            self.watcher.reload()
            return {"ok": True, "watch_id": watch_id, "path": "clipboard"}

        if name == "list_watches":
            watches = self.db.list_watches()
            return {"ok": True, "watches": watches, "count": len(watches)}

        if name == "cancel_watch":
            ok = self.db.delete_watch(int(args["watch_id"]))
            self.watcher.reload()
            return {"ok": ok, "deleted": int(args["watch_id"])}

        if name == "enable_watch":
            ok = self.db.set_watch_enabled(int(args["watch_id"]), True)
            self.watcher.reload()
            return {"ok": ok}

        if name == "disable_watch":
            ok = self.db.set_watch_enabled(int(args["watch_id"]), False)
            self.watcher.reload()
            return {"ok": ok}

        if name == "index_documents":
            return self.indexer.index_path(
                path=args["path"],
                patterns=args.get("patterns", "*"),
                recursive=bool(args.get("recursive", True)),
            )

        if name == "search_documents":
            return self.indexer.search(args["query"], top_k=int(args.get("top_k", 5)))

        if name == "clear_index":
            return self.indexer.clear(args.get("path", ""))

        if name == "index_status":
            return self.indexer.status()

        if name == "clipboard_history":
            clips = self.db.list_clips(limit=int(args.get("limit") or 20))
            return {"ok": True, "clips": clips, "count": len(clips)}

        if name == "clipboard_restore":
            row = self.db.get_clip_by_index(int(args.get("index") or 0))
            if not row:
                return {"ok": False, "error": "Pano gecmisi bu sirada yok"}
            written = clipboard_write(str(row.get("text") or ""))
            if not written.get("ok"):
                return written
            preview = str(row.get("text") or "").replace("\n", " ")[:120]
            return {
                "ok": True,
                "restored": True,
                "index": row["index"],
                "text": preview,
            }

        if name == "clipboard_clear_history":
            n = self.db.clear_clips()
            return {"ok": True, "cleared_clips": n}

        if name == "notify":
            return show_toast(args.get("title") or "PC Agent", args.get("message") or "")

        if name == "remind":
            built = build_reminder(
                message=args.get("message") or "",
                minutes=int(args.get("minutes") or 0),
                hours=int(args.get("hours") or 0),
                at=str(args.get("at") or ""),
            )
            if not built.get("ok"):
                return built
            return self.scheduler.schedule_from_parsed(
                built, name=str(built.get("name") or "hatirlatma")
            )

        if name == "startup_status":
            return startup_status()

        if name in ("enable_startup", "disable_startup"):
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
            if name == "enable_startup":
                return enable_startup(args.get("mode") or "ui")
            return disable_startup()

        if name == "screen_describe":
            cap = screen_capture(region=args.get("region") or None)
            if not cap.get("ok"):
                return cap
            res = self.brain.describe_image(cap["path"], args.get("prompt", ""))
            if isinstance(res, dict):
                res.setdefault("path", cap["path"])
            return res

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
            elif silent and name == "open_app" and _benign_scheduled_open(args.get("target")):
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
            if isinstance(result, dict) and result.get("ok") is False:
                self._tool_errors = True
                self._last_tool_error = result
            if name == "clipboard_write" and isinstance(result, dict) and result.get("ok"):
                try:
                    self.db.add_clip(str(args.get("text") or ""))
                except Exception:
                    self.logger.exception("Pano gecmisi yazilamadi")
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
            is_scheduled = source.startswith(("scheduled", "task#", "watch"))
            return self._run_core(instruction, source=source, silent=is_scheduled)
        finally:
            self.cfg["_scheduled_auto_confirm"] = prev_sched
            self.auto_yes = prev_auto_yes

    def run(self, instruction: str) -> str:
        return self.run_internal(instruction, auto_confirm=self.auto_yes, source="manual")

    def _run_core(self, instruction: str, source: str = "manual", silent: bool = False) -> str:
        instruction = normalize_instruction(instruction)
        strict_mode = self._is_strict_analysis_mode(instruction)
        self._analysis_readonly = strict_mode or self._is_analysis_readonly_mode(instruction)
        self._current_tools = []
        self._current_source = source
        self._tool_errors = False
        self._last_run_success = True
        self._last_tool_error = None
        result = ""
        retrying = False
        original = instruction

        try:
            if not instruction:
                return "Bos talimat."

            retrying = is_retry_instruction(instruction)
            if retrying:
                if not self._last_user_instruction:
                    result = "Tekrarlanacak onceki talimat yok."
                    self.db.add_history(original, result, source=source)
                    return result
                instruction = self._last_user_instruction

            meta = self.learner.before_run(instruction)
            if meta is not None:
                result = meta
                self.db.add_history(instruction, result, source=source)
                return result

            if instruction.lower() in ("help", "yardim", "?"):
                return HELP_TEXT.strip()

            if re.search(
                r"(?i)kar[sş][iı]lama.{0,24}(tekrar|takrar|yeniden|[cç]al[iı][sş]t[iı]r)",
                instruction,
            ):
                result = CAPABILITIES_TEXT.strip()
                self.db.add_history(instruction, result, source=source)
                return result

            clock = instant_reply(instruction)
            if clock is not None:
                self.db.add_history(instruction, clock, source=source)
                return clock

            if re.search(
                r"(?i)(neler yapabil|ne yapabil|yetenek|ozellik|özellik|"
                r"bana anlat|neler yaparsin|neler yaparsın|nasil kullan|nasıl kullan)",
                instruction,
            ):
                result = CAPABILITIES_TEXT.strip()
                self.db.add_history(instruction, result, source=source)
                return result

            if is_model_question(instruction):
                result = model_identity_reply(
                    self.cfg["ollama_url"],
                    self.cfg["model"],
                    str(self.cfg.get("vision_model") or ""),
                )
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

            interactive = source == "manual" and not silent
            if interactive and self._pending_schedule:
                if re.match(
                    r"(?i)^(iptal|vazge[cç]|bosver|boşver)\s*\.?$",
                    instruction,
                ):
                    self._pending_schedule = None
                    result = "Zamanlama iptal edildi."
                    self.db.add_history(instruction, result, source=source)
                    return result

            sched = parse_schedule_instruction(instruction)
            if (
                interactive
                and self._pending_schedule
                and not (sched and (sched.get("action") or sched.get("instruction")))
            ):
                attached = complete_pending_schedule(self._pending_schedule, instruction)
                if attached:
                    sched = attached
                    self._pending_schedule = None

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
                    if ok:
                        self.scheduler.sync_windows_wake(sched["task_id"], deleted=True)
                    result = f"Gorev #{sched['task_id']} silindi." if ok else "Gorev bulunamadi."
                    self.db.add_history(instruction, result, source=source)
                    return result

                if sched.get("action") == "disable_task":
                    ok = self.db.set_task_enabled(sched["task_id"], False)
                    if ok:
                        self.scheduler.sync_windows_wake(sched["task_id"])
                    result = f"Gorev #{sched['task_id']} durduruldu." if ok else "Gorev bulunamadi."
                    self.db.add_history(instruction, result, source=source)
                    return result

                if sched.get("action") == "enable_task":
                    ok = self.db.set_task_enabled(sched["task_id"], True)
                    if ok:
                        self.scheduler.sync_windows_wake(sched["task_id"])
                    result = f"Gorev #{sched['task_id']} aktif." if ok else "Gorev bulunamadi."
                    self.db.add_history(instruction, result, source=source)
                    return result

                if sched.get("action") == "ask_schedule_body":
                    hour = sched.get("hour")
                    if hour is not None:
                        pending = {
                            "hour": int(hour),
                            "minute": int(sched.get("minute") or 0),
                            "repeat": sched.get("repeat") or "once",
                        }
                        self._pending_schedule = pending
                        kind = "her gun " if pending["repeat"] == "daily" else ""
                        result = (
                            f"Saati anladim ({kind}{pending['hour']:02d}:{pending['minute']:02d}). "
                            "Gorevin ne olsun?\n"
                            "Ornek: PAS klasorunu ac"
                        )
                    else:
                        result = (
                            "Saati anladim. Gorevin ne olsun?\n"
                            "Ornek: saat 10:00 da PAS klasorunu ac"
                        )
                    self.db.add_history(instruction, result, source=source)
                    return result

                if sched.get("action") == "explain_schedule":
                    tasks = self.db.list_tasks()
                    if not tasks:
                        result = (
                            "Zamanlanmis gorev yok. "
                            "'saat 10:00 bir gorev verecegim' tek basina yetmez.\n"
                            "Ornek: saat 10:00 da PAS klasorunu ac"
                        )
                    else:
                        lines = ["Zamanlanmis gorevler:"]
                        for t in tasks:
                            st = "AKTIF" if t["enabled"] else "PASIF"
                            lines.append(
                                f"  #{t['id']} [{st}] {t['schedule_type']} "
                                f"{t['schedule_value']} -> {t['instruction'][:80]}"
                            )
                        result = "\n".join(lines)
                    self.db.add_history(instruction, result, source=source)
                    return result

                if "instruction" in sched:
                    if interactive:
                        self._pending_schedule = None
                    res = self.scheduler.schedule_from_parsed(
                        sched, name=str(sched.get("name") or "")
                    )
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

            if is_why_last_failed(instruction):
                result = self._explain_or_retry_last()
                self.db.add_history(instruction, result, source=source)
                return result

            follow = parse_followup(instruction, self._last_items, self._last_path)
            if follow is not None:
                outputs = [self._execute_tool(n, a, silent=silent) for n, a in follow]
                self._capture_context(outputs)
                result = self._summarize(instruction, outputs)
                self.db.add_history(instruction, result, source=source)
                return result
            if is_followup_phrase(instruction):
                result = (
                    "Once bir klasor listele veya dosya ac, sonra 'ikinciyi ac' / 'bunu ac' de."
                )
                self.db.add_history(instruction, result, source=source)
                return result

            direct = parse_direct(instruction)
            if direct is not None:
                outputs = [self._execute_tool(n, a, silent=silent) for n, a in direct]
                self._capture_context(outputs)
                result = self._summarize(instruction, outputs)
                self.db.add_history(instruction, result, source=source)
                return result

            if ollama_available(self.cfg["ollama_url"]):
                try:
                    answer = self.brain.chat_with_tools(instruction, ctx, tool_fn)
                    if not self._current_tools:
                        forced = self._force_action_instead_of_advice(
                            instruction, answer, silent=silent
                        )
                        if forced is not None:
                            result = forced
                            self.db.add_history(instruction, result, source=source)
                            return result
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
            if result and not retrying and original:
                self._last_user_instruction = original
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
            if self._current_tools:
                self._last_action = {
                    "instruction": original,
                    "tools": list(self._current_tools),
                    "success": not self._tool_errors,
                    "error": self._last_tool_error,
                }

    def _capture_context(self, outputs: list[dict]) -> None:
        for o in outputs:
            if not isinstance(o, dict) or not o.get("ok"):
                continue
            if o.get("items") is not None and o.get("path"):
                self._last_items = list(o.get("items") or [])
                self._last_path = str(o["path"])
            elif o.get("opened"):
                self._last_path = str(o["opened"])
            elif o.get("destination"):
                self._last_path = str(o["destination"])
            elif o.get("path"):
                self._last_path = str(o["path"])

    def _explain_or_retry_last(self) -> str:
        """'neden acilmadi' — modele gitmeden son acma/islemi acikla, gerekirse tekrar dene."""
        prev = self._last_action or {}
        tools = prev.get("tools") or []
        if not tools:
            return "Onceki islem kaydi yok. Chrome icin: chrome ac"
        name, args = tools[-1]
        args = args if isinstance(args, dict) else {}
        if name == "open_app":
            target = str(args.get("target") or "")
            resolved = resolve_open_target(target)
            wrong = bool(resolved) and resolved.lower() != target.strip().lower()
            if wrong or not prev.get("success"):
                out = self._execute_tool("open_app", {"target": resolved or target})
                self._capture_context([out])
                why = (
                    f"Onceki hedef program adi degildi: '{target}'. "
                    "Saat metni karistigi icin Chrome acilmadi."
                )
                return f"{why}\n{self._summarize('ac', [out])}"
            shown = target or "bilinmiyor"
            return (
                f"Son acma komutu '{shown}' icin basarili gorundu. "
                "Pencere yoksa Baslat menusunden adi kontrol et."
            )
        err = prev.get("error") if isinstance(prev.get("error"), dict) else {}
        if not prev.get("success"):
            msg = (err or {}).get("error") or name
            return f"Son islem basarisiz: {msg}"
        return (
            f"Son islem ({name}) kayitlarda basarili. "
            "Ne yapmami istedigini tek cumleyle yaz."
        )

    def _summarize(self, instruction: str, outputs: list[dict]) -> str:
        body = summarize_tool_outputs(instruction, outputs)
        head = action_preamble(getattr(self, "_current_tools", None), outputs)
        if head:
            return f"{head}\n{body}"
        return body

    def _force_action_instead_of_advice(
        self, instruction: str, answer: str, silent: bool = False
    ) -> str | None:
        """Model tarif ederse (arac cagirmadan) talimati kendimiz uygula."""
        tools = parse_direct(instruction) or parse_intent(instruction)
        if tools:
            outputs = [self._execute_tool(n, a, silent=silent) for n, a in tools]
            self._capture_context(outputs)
            return self._summarize(instruction, outputs)
        query = parse_web_query(instruction)
        lecture = bool(
            re.search(
                r"(?i)(indir(?:in|iniz)|tiklayarak|notify me|browser|"
                r"yapabilirsiniz|kurman[iı]z|ad[iı]m ad[iı]m|tiklayin|tıklayın)",
                answer or "",
            )
        )
        if not query and lecture:
            m = re.search(r"(?i)\b(?:ara|arastir|araştır)\s+(.+)$", instruction)
            if m:
                query = m.group(1).strip().strip("\"'`")
        if not query:
            return None
        outputs = [self._execute_tool("web_research", {"query": query}, silent=silent)]
        return self._summarize(instruction, outputs)

    def _clean_llm_answer(self, answer: str) -> str:
        return clean_llm_answer(answer)

    @classmethod
    def _is_analysis_readonly_mode(cls, instruction: str) -> bool:
        return is_analysis_readonly_mode(instruction)

    @classmethod
    def _extract_analysis_roots(cls, instruction: str) -> list[str]:
        return extract_analysis_roots(instruction)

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
        return is_strict_analysis_mode(instruction)

    @classmethod
    def _sanitize_strict_analysis_output(cls, text: str) -> str:
        return sanitize_strict_analysis_output(text)
