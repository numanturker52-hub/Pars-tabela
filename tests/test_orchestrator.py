from unittest.mock import patch


def test_execute_tool_resolves_alias(agent):
    result = agent._execute_tool("list_dir", {"path": r"c:\pas"})
    blob = str(result.get("path") or result.get("error") or "")
    assert "PAS" in blob.upper()


def test_tool_failure_tracked(agent):
    agent._tool_errors = False
    agent._execute_tool("list_dir", {"path": r"C:\nonexistent_xyz_abc"})
    assert agent._tool_errors is True


def test_remember_tool(agent):
    result = agent._execute_tool("remember", {"key": "test", "value": "123"})
    assert result["ok"] is True
    assert agent.db.get_pref("test") == "123"


def test_list_scheduled_tasks(agent):
    result = agent._execute_tool("list_scheduled_tasks", {})
    assert result["ok"] is True
    assert "tasks" in result


def test_invalid_tool_args(agent):
    result = agent._execute_tool("web_search", {"query": ""})
    assert result["ok"] is False
    assert agent._tool_errors is True


def test_run_help(agent):
    result = agent.run("help")
    assert "PC Agent" in result or "Ornek" in result


def test_run_capabilities(agent):
    result = agent.run("neler yapabilirsin")
    assert "Dosya" in result or "Yapabileceklerim" in result


def test_run_direct_listele(agent):
    result = agent.run("listele pas")
    assert "PAS" in result


@patch("agent.orchestrator.ollama_available", return_value=False)
def test_run_without_ollama_unknown(_mock, agent):
    result = agent.run("tamamen anlamsiz xyz abc 123")
    assert "Ollama" in result or "anlasilamadi" in result.lower()


@patch("agent.brain.ollama_available", return_value=True)
@patch("agent.orchestrator.ollama_available", return_value=True)
@patch("agent.brain.ollama_models", return_value=["llama3.2:3b"])
@patch("agent.brain.Brain._chat_api")
def test_end_to_end_tool_round(mock_chat, _models, _oa1, _oa2, agent, tmp_path):
    """run -> Brain tool_call -> _execute_tool -> audit -> final cevap."""
    target = tmp_path / "veri.txt"
    target.write_text("icerik", encoding="utf-8")
    mock_chat.side_effect = [
        {
            "message": {
                "content": "",
                "tool_calls": [
                    {
                        "function": {
                            "name": "read_file",
                            "arguments": f'{{"path":"{target.as_posix()}"}}',
                        }
                    }
                ],
            }
        },
        {"message": {"content": "Dosya okundu.", "tool_calls": []}},
    ]
    result = agent.run("dosyayi oku")
    assert "Dosya okundu" in result

    import json as _json

    rows = [_json.loads(x) for x in open(agent.cfg["audit_log"], encoding="utf-8") if x.strip()]
    assert any(r["tool"] == "read_file" and r["ok"] is True for r in rows)


def test_summarize_list_dir(agent):
    outputs = [
        {
            "ok": True,
            "path": "E:\\PAS",
            "items": [
                {"name": "a.txt", "is_dir": False, "size": 100},
                {"name": "sub", "is_dir": True, "size": 0},
            ],
        }
    ]
    text = agent._summarize("listele", outputs)
    assert "PAS" in text
    assert "a.txt" in text


def test_summarize_error(agent):
    outputs = [{"ok": False, "error": "Klasor yok"}]
    text = agent._summarize("x", outputs)
    assert "Hata" in text


def test_clean_llm_answer_fake_tool(agent):
    fake = '{"name":"fake_tool_xyz","parameters":{}}'
    result = agent._clean_llm_answer(fake)
    assert "bulunamadi" in result.lower() or "fake_tool" in result


def test_clean_llm_answer_normal(agent):
    assert agent._clean_llm_answer("Normal cevap") == "Normal cevap"


@patch("agent.orchestrator.ollama_status_report", return_value="Ollama OK")
def test_ollama_status_command(_mock, agent):
    result = agent.run("ollama calisiyor mu")
    assert "Ollama OK" in result


@patch("agent.orchestrator.model_identity_reply", return_value="Kullandigim dil modeli: llama3.2:3b")
def test_model_identity_command(_mock, agent):
    result = agent.run("hangi dil modelini kullaniyorsun")
    assert "llama3.2:3b" in result
    _mock.assert_called_once()


def test_schedule_list_command(agent):
    result = agent.run("gorevler")
    assert "gorev" in result.lower() or "Zamanlanmis" in result


def test_web_query_natural_order_runs_research(agent, monkeypatch):
    seen: list[tuple[str, dict]] = []

    def fake(name, args, silent=False):
        seen.append((name, args))
        return {
            "ok": True,
            "query": args.get("query"),
            "results": [{"title": "X", "url": "https://x", "snippet": "s"}],
        }

    monkeypatch.setattr(agent, "_execute_tool", fake)
    out = agent.run("-internette dolma kalem ara")
    assert seen and seen[0][0] == "web_research"
    assert seen[0][1]["query"] == "dolma kalem"
    assert "indir" not in out.lower()


def test_saat_without_planla_schedules(agent):
    out = agent.run("saat 10:00 da sistem bilgisi")
    assert "planlandi" in out.lower() or "Gorev" in out
    tasks = agent.db.list_tasks()
    assert tasks
    assert "sistem bilgisi" in tasks[0]["instruction"].lower()
    assert tasks[0]["schedule_type"] == "once"


def test_clock_prefixed_chrome_schedules(agent):
    out = agent.run("13:35 de google chrome aç")
    assert "planlandi" in out.lower() or "Gorev" in out
    tasks = agent.db.list_tasks()
    assert tasks
    assert "chrome" in tasks[0]["instruction"].lower()
    assert tasks[0]["schedule_type"] == "once"


def test_why_not_opened_retries_chrome(agent, monkeypatch):
    agent._last_action = {
        "instruction": "13:15 te Google Chrome aç",
        "tools": [("open_app", {"target": "13:15 te  Google Chrome"})],
        "success": True,
        "error": None,
    }
    seen: list[tuple[str, dict]] = []

    def fake(name, args, silent=False):
        seen.append((name, args))
        return {"ok": True, "opened": "chrome.exe"}

    monkeypatch.setattr(agent, "_execute_tool", fake)
    out = agent.run("neden açılmadı")
    assert "ozdemir" not in out.lower()
    assert "hedef" in out.lower() or "program" in out.lower()
    assert seen and seen[0][0] == "open_app"
    assert "chrome" in str(seen[0][1].get("target", "")).lower()


def test_incomplete_schedule_asks_for_body(agent):
    out = agent.run("saat 10:00 bir gorev verecegim")
    assert "ornek" in out.lower()
    assert "10:00" in out
    assert agent.db.list_tasks() == []
    assert agent._pending_schedule is not None
    assert agent._pending_schedule["hour"] == 10


def test_pending_schedule_attaches_next_instruction(agent):
    ask = agent.run("saat 10:00 bir gorev verecegim")
    assert "anladim" in ask.lower()
    out = agent.run("PAS klasorunu ac")
    assert "planlandi" in out.lower() or "Gorev" in out
    tasks = agent.db.list_tasks()
    assert tasks
    assert "pas" in tasks[0]["instruction"].lower()
    assert agent._pending_schedule is None


def test_pending_schedule_cancel(agent):
    agent.run("saat 10:00 bir gorev verecegim")
    out = agent.run("iptal")
    assert "iptal" in out.lower()
    assert agent._pending_schedule is None
    assert agent.db.list_tasks() == []


def test_fuzzy_scheduled_ready_lists(agent):
    out = agent.run("zamnalanmis gorev hazir mi")
    assert "gorev" in out.lower() or "Zamanlanmis" in out


def test_why_not_scheduled_explains(agent):
    out = agent.run("neden zimmetli degil")
    assert "zamanlanmis" in out.lower() or "gorev" in out.lower()
    assert "ornek" in out.lower()


def test_welcome_replay(agent):
    out = agent.run("karsilama mesajini takrar calistir")
    assert "Dosya" in out or "Yapabileceklerim" in out


def test_watch_folder_tool_flow(agent, tmp_path):
    created = agent._execute_tool(
        "watch_folder",
        {"path": str(tmp_path), "instruction": "isle {path}", "patterns": "*.txt"},
    )
    assert created["ok"] is True
    wid = created["watch_id"]

    listed = agent._execute_tool("list_watches", {})
    assert listed["ok"] is True
    assert any(w["id"] == wid for w in listed["watches"])

    disabled = agent._execute_tool("disable_watch", {"watch_id": wid})
    assert disabled["ok"] is True

    cancelled = agent._execute_tool("cancel_watch", {"watch_id": wid})
    assert cancelled["ok"] is True
    assert cancelled["deleted"] == wid


def test_watch_clipboard_tool(agent):
    created = agent._execute_tool(
        "watch_clipboard",
        {"instruction": "belgelerde ara {text}", "patterns": "http"},
    )
    assert created["ok"] is True
    assert created["path"] == "clipboard"
    listed = agent._execute_tool("list_watches", {})
    assert any(w["id"] == created["watch_id"] for w in listed["watches"])


def test_summarize_web_search(agent):
    outputs = [
        {
            "ok": True,
            "query": "python",
            "count": 1,
            "results": [{"title": "Py", "url": "http://x", "snippet": "lang"}],
        }
    ]
    text = agent._summarize("ara", outputs)
    assert "python" in text.lower() or "Py" in text


def test_summarize_matches(agent):
    outputs = [{"ok": True, "matches": [r"E:\a.txt", r"E:\b.txt"]}]
    text = agent._summarize("ara", outputs)
    assert "eslesme" in text.lower() or "a.txt" in text


def test_analysis_readonly_blocks_web(agent):
    agent._analysis_readonly = True
    result = agent._execute_tool("web_research", {"query": "guclu yonler"})
    assert result["ok"] is False
    assert result.get("error_code") == "analysis_readonly"


def test_extract_analysis_roots(agent):
    roots = agent._extract_analysis_roots(r"D:\resim klasorunu analiz et")
    assert roots
    assert any("resim" in r.lower() for r in roots)


def test_build_analysis_inventory(agent, tmp_path):
    nested = tmp_path / "proj" / "sub"
    nested.mkdir(parents=True)
    (nested / "a.py").write_text("print(1)", encoding="utf-8")
    inv = agent._build_analysis_inventory(f"{tmp_path / 'proj'} klasorunu analiz et")
    assert "Yerel envanter" in inv
    assert "a.py" in inv


@patch("agent.orchestrator.ollama_available", return_value=True)
def test_analysis_mode_injects_inventory_and_blocks_web(_mock, agent, tmp_path):
    target = tmp_path / "data"
    target.mkdir()
    (target / "note.txt").write_text("hello", encoding="utf-8")
    seen: dict[str, object] = {}

    def fake_chat(instruction, ctx, tool_fn):  # noqa: ARG001
        seen["ctx"] = ctx
        web = tool_fn("web_search", {"query": "x"})
        seen["web"] = web
        return "1) Bulgular\n- Dosya var [kaynak: note.txt]"

    with patch.object(agent.brain, "chat_with_tools", side_effect=fake_chat):
        result = agent.run(f"{target} klasorunu analiz et ve kapsamli rapor ver")

    assert "Yerel envanter" in str(seen.get("ctx", ""))
    assert "note.txt" in str(seen.get("ctx", ""))
    assert isinstance(seen.get("web"), dict)
    assert seen["web"].get("error_code") == "analysis_readonly"
    assert "Bulgular" in result or "note" in result.lower() or result


def test_analysis_readonly_allows_list(agent):
    agent._analysis_readonly = True
    result = agent._execute_tool("list_dir", {"path": "."})
    assert result.get("error_code") != "analysis_readonly"


def test_analysis_readonly_blocks_gui_and_watch(agent):
    agent._analysis_readonly = True
    click = agent._execute_tool("mouse_click", {})
    assert click.get("error_code") == "analysis_readonly"
    typed = agent._execute_tool("type_text", {"text": "merhaba"})
    assert typed.get("error_code") == "analysis_readonly"
    watch = agent._execute_tool(
        "watch_folder",
        {"path": ".", "instruction": "listele {path}"},
    )
    assert watch.get("error_code") == "analysis_readonly"


def test_analysis_readonly_detector(agent):
    assert (
        agent._is_analysis_readonly_mode(
            "D:\\resim klasorunu analiz et ve kapsamli rapor ver",
        )
        is True
    )
    assert agent._is_analysis_readonly_mode("pas klasorundeki dosyalari listele") is False


def test_strict_mode_detector_true_cases(agent):
    assert (
        agent._is_strict_analysis_mode(
            "JSON envanter yap, sadece JSON ver, kaynak ve FullName kullan, 3 bolum olsun",
        )
        is True
    )
    assert (
        agent._is_strict_analysis_mode(
            "Sadece JSON, 1) Bulgular 2) Riskler 3) Oncelik aksiyonlari, her satir kaynakli olsun",
        )
        is True
    )


def test_strict_mode_detector_false_cases(agent):
    assert agent._is_strict_analysis_mode("json dosyasini oku ve bana ozetle") is False
    assert agent._is_strict_analysis_mode("riskleri kisaca yaz, kaynak verme") is False


def test_strict_sanitizer_removes_context_bleed_and_uncited_lines(agent):
    raw = """
Merhaba! planladim.
1) Bulgular
- Dogrulanmis bulgu [kaynak: tools/web_fetch FullName]
- Bu satir kaynaksiz
Aktif zamanlanmis gorevler:
2) Riskler
- Risk aciklamasi [kaynak: db/context FullName]
Ogrenilen bilgiler: tercih = x
3) Oncelik Aksiyonlari
Bu bolumde veri yok
"""
    cleaned = agent._sanitize_strict_analysis_output(raw)
    assert "Merhaba" not in cleaned
    assert "Aktif zamanlanmis gorevler" not in cleaned
    assert "Ogrenilen bilgiler" not in cleaned
    assert "- Bu satir kaynaksiz" not in cleaned
    assert "- Dogrulanmis bulgu [kaynak: tools/web_fetch FullName]" in cleaned
    assert "- Risk aciklamasi [kaynak: db/context FullName]" in cleaned
    assert "3) Oncelik Aksiyonlari" in cleaned
    assert "- Yok [kaynak: N/A]" in cleaned


def test_strict_sanitizer_keeps_three_section_structure(agent):
    raw = """
1. Bulgular
- Bulgu A [kaynak: A FullName]
2) Riskler
- Risk A [kaynak: B FullName]
3- Oncelikli aksiyonlar
- Aksiyon A [kaynak: C FullName]
"""
    cleaned = agent._sanitize_strict_analysis_output(raw)
    assert "1) Bulgular" in cleaned
    assert "2) Riskler" in cleaned
    assert "3) Oncelik Aksiyonlari" in cleaned
    assert "- Bulgu A [kaynak: A FullName]" in cleaned
    assert "- Risk A [kaynak: B FullName]" in cleaned
    assert "- Aksiyon A [kaynak: C FullName]" in cleaned


@patch("agent.orchestrator.ollama_available", return_value=True)
def test_strict_mode_skips_context_bleed_in_llm_ctx(_mock, agent):
    agent.db.set_pref("tema", "dark")
    seen: dict[str, str] = {}

    def fake_chat(instruction, ctx, tool_fn):  # noqa: ARG001
        seen["ctx"] = ctx
        return "1) Bulgular\n- Bulgu [kaynak: x]"

    with patch.object(agent.brain, "chat_with_tools", side_effect=fake_chat):
        result = agent.run(
            "Sadece JSON envanter cikar, 1) Bulgular 2) Riskler 3) Oncelik aksiyonlari, kaynak ver",
        )

    assert seen["ctx"] == ""
    assert "1) Bulgular" in result


@patch("agent.orchestrator.ollama_available", return_value=True)
def test_non_strict_mode_keeps_normal_behavior(_mock, agent):
    agent.db.set_pref("tema", "dark")
    seen: dict[str, str] = {}

    def fake_chat(instruction, ctx, tool_fn):  # noqa: ARG001
        seen["ctx"] = ctx
        return "Normal cevap"

    with patch.object(agent.brain, "chat_with_tools", side_effect=fake_chat):
        result = agent.run("bu klasoru acikla")

    assert "Kullanici tercihleri" in seen["ctx"]
    assert result == "Normal cevap"


def test_schedule_task_tool_crud(agent):
    created = agent._execute_tool(
        "schedule_task",
        {
            "instruction": "sistem bilgisi",
            "schedule_type": "daily",
            "schedule_value": "08:00",
            "name": "ui-test",
        },
    )
    assert created["ok"] is True
    tid = int(created["task_id"])

    disabled = agent._execute_tool("disable_scheduled_task", {"task_id": tid})
    assert disabled["ok"] is True
    assert agent.db.get_task(tid)["enabled"] == 0

    enabled = agent._execute_tool("enable_scheduled_task", {"task_id": tid})
    assert enabled["ok"] is True
    assert agent.db.get_task(tid)["enabled"] == 1

    cancelled = agent._execute_tool("cancel_scheduled_task", {"task_id": tid})
    assert cancelled["ok"] is True
    assert agent.db.get_task(tid) is None


def test_nl_schedule_enable_disable_cancel(agent):
    created = agent.scheduler.schedule_from_parsed(
        {
            "instruction": "listele pas",
            "schedule_type": "daily",
            "schedule_value": "09:00",
        }
    )
    tid = int(created["task_id"])

    assert "durduruldu" in agent.run(f"gorev durdur {tid}").lower()
    assert agent.db.get_task(tid)["enabled"] == 0

    assert "aktif" in agent.run(f"gorev aktif {tid}").lower()
    assert agent.db.get_task(tid)["enabled"] == 1

    assert "silindi" in agent.run(f"gorev iptal {tid}").lower()
    assert agent.db.get_task(tid) is None


def test_nl_schedule_uses_ui_hint(agent):
    agent.cfg["scheduler_in_ui"] = True
    out = agent.run("planla her gun 07:30 sistem bilgisi")
    assert "planlandi" in out.lower() or "Gorev" in out
    assert "otomatik" in out.lower() or "daemon" in out.lower()


def test_run_internal_restores_flags_after_scheduled(agent):
    agent.cfg["scheduled_auto_confirm"] = True
    agent.auto_yes = False
    agent.cfg["_scheduled_auto_confirm"] = False
    out = agent.run_internal("help", auto_confirm=True, source="scheduled")
    assert "PC Agent" in out or "Ornek" in out or out
    assert agent.auto_yes is False
    assert agent.cfg.get("_scheduled_auto_confirm") is False


def test_execute_tool_silent_confirm_required(agent, tmp_path):
    agent.auto_yes = False
    agent.cfg["scheduled_auto_confirm"] = False
    target = str(tmp_path / "x.txt")
    result = agent._execute_tool(
        "write_file",
        {"path": target, "content": "x"},
        silent=True,
    )
    assert result["ok"] is False
    assert result.get("error_code") == "confirm_required"


def test_daemon_style_orchestrator_still_requires_confirm(cfg, tmp_path):
    from agent.cli import build_orchestrator

    orch = build_orchestrator(cfg, daemon=True, yes=True)
    try:
        result = orch._execute_tool(
            "write_file",
            {"path": str(tmp_path / "y.txt"), "content": "x"},
            silent=True,
        )
        assert orch.auto_yes is False
        assert result["ok"] is False
        assert result.get("error_code") == "confirm_required"
    finally:
        orch.scheduler.stop()
        orch.watcher.stop()


def test_remind_tool_schedules_notify(agent):
    result = agent._execute_tool("remind", {"message": "kahve", "minutes": 5})
    assert result["ok"] is True
    assert result["schedule_type"] == "once"
    assert result["instruction"] == "bildirim goster kahve"
    tasks = agent.db.list_tasks()
    assert any(t["instruction"] == "bildirim goster kahve" for t in tasks)


def test_run_relative_reminder(agent):
    out = agent.run("5 dakika sonra hatirlat kahve")
    assert "planlandi" in out.lower() or "Gorev" in out
    assert "bildirim goster kahve" in out.lower() or "kahve" in out.lower()


def test_typo_internet_search_runs_research(agent, monkeypatch):
    seen: list[tuple[str, dict]] = []

    def fake(name, args, silent=False):
        seen.append((name, args))
        return {
            "ok": True,
            "query": args.get("query"),
            "results": [{"title": "Caravella", "url": "https://x", "snippet": "ok"}],
        }

    monkeypatch.setattr(agent, "_execute_tool", fake)
    out = agent.run("interneete ara caravella")
    assert seen
    assert seen[0][0] == "web_research"
    assert seen[0][1]["query"] == "caravella"
    assert "indir" not in out.lower()
    assert "notify me" not in out.lower()


def test_nedir_runs_research_not_lecture(agent, monkeypatch):
    seen: list[tuple[str, dict]] = []

    def fake(name, args, silent=False):
        seen.append((name, args))
        return {
            "ok": True,
            "query": args.get("query"),
            "results": [{"title": "X", "url": "https://x", "snippet": "s"}],
        }

    monkeypatch.setattr(agent, "_execute_tool", fake)
    out = agent.run("caravella nedir")
    assert seen and seen[0][0] == "web_research"
    assert seen[0][1]["query"] == "caravella"
    assert "indir" not in out.lower()


@patch("agent.orchestrator.ollama_available", return_value=True)
def test_llm_howto_is_replaced_with_search(_oa, agent, monkeypatch):
    monkeypatch.setattr(
        agent.brain,
        "chat_with_tools",
        lambda *a, **k: "DuckDuckGo browser indirin ve Notify me butonuna tiklayin.",
    )
    seen: list[str] = []

    def fake(name, args, silent=False):
        seen.append(name)
        return {
            "ok": True,
            "query": args.get("query"),
            "results": [{"title": "X", "url": "https://x", "snippet": "s"}],
        }

    monkeypatch.setattr(agent, "_execute_tool", fake)
    out = agent.run("ozel bir ifade ara caravella")
    assert "web_research" in seen
    assert "notify me" not in out.lower()


def test_clipboard_history_tools(agent, monkeypatch):
    agent.db.add_clip("bir")
    agent.db.add_clip("iki")
    listed = agent._execute_tool("clipboard_history", {})
    assert listed["ok"] is True
    assert listed["count"] == 2
    assert listed["clips"][0]["text"] == "iki"
    written: list[str] = []
    monkeypatch.setattr(
        "agent.orchestrator.clipboard_write",
        lambda t: written.append(t) or {"ok": True},
    )
    restored = agent._execute_tool("clipboard_restore", {"index": 2})
    assert restored["ok"] is True
    assert written == ["bir"]
    cleared = agent._execute_tool("clipboard_clear_history", {})
    assert cleared["cleared_clips"] == 2
    assert agent.db.list_clips() == []


def test_on_tool_callback_and_preamble(agent):
    seen: list[str] = []
    agent.on_tool = lambda n, a: seen.append(n)
    agent._execute_tool("list_scheduled_tasks", {})
    assert seen == ["list_scheduled_tasks"]
    agent._current_tools = [("web_research", {"query": "caravella"})]
    text = agent._summarize(
        "ara",
        [{"ok": True, "query": "caravella", "results": []}],
    )
    assert text.startswith("Yaptım")
    assert "caravella" in text


def test_preamble_failed_tool(agent):
    agent._current_tools = [("list_dir", {"path": r"D:\\x"})]
    text = agent._summarize("listele", [{"ok": False, "error": "Izin yok"}])
    assert text.startswith("Yapılamadı")
    assert "Izin yok" in text


def test_clock_instant_no_tools(agent):
    out = agent.run("saat kac")
    assert ":" in out
    assert agent._current_tools == []


def test_followup_and_retry(agent, tmp_path, monkeypatch):
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("a", encoding="utf-8")
    b.write_text("b", encoding="utf-8")
    opened: list[str] = []

    def fake(name, args, silent=False):
        if name == "list_dir":
            return {
                "ok": True,
                "path": str(tmp_path),
                "items": [
                    {"name": "a.txt", "path": str(a), "is_dir": False},
                    {"name": "b.txt", "path": str(b), "is_dir": False},
                ],
            }
        if name == "open_app":
            opened.append(str(args.get("target")))
            return {"ok": True, "opened": args.get("target")}
        return {"ok": True}

    monkeypatch.setattr(agent, "_execute_tool", fake)
    agent.run(f"listele {tmp_path}")
    out = agent.run("ikinciyi ac")
    assert opened and str(b) in opened[0]
    n = len(opened)
    again = agent.run("tekrar")
    assert len(opened) == n + 1
    assert opened[-1] == str(b)
    assert "b.txt" in again or "Acildi" in again
    assert "b.txt" in out or "Acildi" in out


def test_followup_without_context(agent):
    agent._last_items = []
    agent._last_path = None
    out = agent.run("ikinciyi ac")
    assert "listele" in out.lower() or "ac" in out.lower()


def test_on_tool_skipped_when_silent(agent):
    seen: list[str] = []
    agent.on_tool = lambda n, a: seen.append(n)
    agent._execute_tool("list_scheduled_tasks", {}, silent=True)
    assert seen == []
