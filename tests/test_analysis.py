from agent.analysis import (
    analysis_tool_allowed,
    extract_analysis_roots,
    is_analysis_readonly_mode,
    is_strict_analysis_mode,
    sanitize_strict_analysis_output,
)


def test_readonly_detects_analiz():
    assert is_analysis_readonly_mode("pas klasorunu analiz et")
    assert is_analysis_readonly_mode("kapsamli rapor hazirla")
    assert is_analysis_readonly_mode("listele pas") is False


def test_analysis_allowlist_is_read_only():
    for name in (
        "list_dir",
        "read_file",
        "screen_describe",
        "screen_read_text",
        "find_on_screen",
        "search_documents",
        "disk_usage",
    ):
        assert analysis_tool_allowed(name)
    for name in (
        "mouse_click",
        "type_text",
        "press_keys",
        "click_text",
        "watch_folder",
        "wifi_control",
        "write_file",
        "web_search",
        "notify",
        "new_tool",
    ):
        assert analysis_tool_allowed(name) is False


def test_extract_alias_root():
    roots = extract_analysis_roots("analiz pas")
    assert roots
    assert "PAS" in roots[0].upper()


def test_strict_mode_json_sections():
    text = "sadece json envanter; 3 bolum: bulgular, riskler, oncelik aksiyon; kaynak"
    assert is_strict_analysis_mode(text)


def test_sanitize_keeps_cited_bullets():
    raw = (
        "1) Bulgular\n"
        "- Dosya var [kaynak: E:\\PAS\\a.txt]\n"
        "2) Riskler\n"
        "yok\n"
        "3) Oncelik Aksiyonlari\n"
        "- Yok [kaynak: N/A]\n"
    )
    cleaned = sanitize_strict_analysis_output(raw)
    assert "1) Bulgular" in cleaned
    assert "kaynak: E:\\PAS\\a.txt" in cleaned
    assert "2) Riskler" in cleaned
