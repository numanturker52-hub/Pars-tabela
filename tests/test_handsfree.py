from agent.handsfree import (
    extract_command,
    parse_confirm_speech,
    parse_handsfree_cmd,
    parse_ui_window_cmd,
    wake_words,
)


def test_wake_words_default():
    words = wake_words({})
    assert "ajan" in words
    assert wake_words({"wake_word": "ajan, agent"}) == ["ajan", "agent"]
    assert wake_words({"wake_word": ""}) == []


def test_parse_handsfree_start_stop():
    assert parse_handsfree_cmd("eller serbest") == "start"
    assert parse_handsfree_cmd("dinlemeyi baslat") == "start"
    assert parse_handsfree_cmd("ajan dinlemeyi durdur") == "stop"
    assert parse_handsfree_cmd("dinlemeyi durdur") == "stop"
    assert parse_handsfree_cmd("eller serbest kapat") == "stop"
    assert parse_handsfree_cmd("chrome ac") is None


def test_extract_command_requires_wake():
    words = ["ajan"]
    assert extract_command("pencereleri kucult", words) is None
    assert extract_command("ajan", words) == ""
    assert extract_command("ajan pencereleri kucult", words) == "pencereleri kucult"
    assert extract_command("hey ajan chrome ac", words) == "chrome ac"
    assert extract_command("pencereleri kucult", words, primed=True) == "pencereleri kucult"
    assert extract_command("chrome ac", []) == "chrome ac"
    assert extract_command("acan chrome ac", wake_words({})) == "chrome ac"


def test_parse_confirm_speech():
    assert parse_confirm_speech("evet") is True
    assert parse_confirm_speech("tamam") is True
    assert parse_confirm_speech("hayir") is False
    assert parse_confirm_speech("iptal") is False
    assert parse_confirm_speech("") is None
    assert parse_confirm_speech("belki") is None


def test_parse_dictation_cmd():
    from agent.handsfree import parse_dictation_cmd

    assert parse_dictation_cmd("dikte") == "start"
    assert parse_dictation_cmd("ajan dikte") == "start"
    assert parse_dictation_cmd("dikteyi bitir") == "stop"
    assert parse_dictation_cmd("yazmaya basla") == "start"
    assert parse_dictation_cmd("chrome ac") is None


def test_parse_pause_cmd():
    from agent.handsfree import parse_pause_cmd

    assert parse_pause_cmd("bekle") == "pause"
    assert parse_pause_cmd("ajan bekle") == "pause"
    assert parse_pause_cmd("dinlemeyi duraklat") == "pause"
    assert parse_pause_cmd("devam et") == "resume"
    assert parse_pause_cmd("ajan devam et") == "resume"
    assert parse_pause_cmd("dinlemeye devam") == "resume"
    assert parse_pause_cmd("chrome ac") is None
    assert parse_pause_cmd("dinlemeyi durdur") is None


def test_parse_ui_window_cmd():
    assert parse_ui_window_cmd("beni gizle") == "hide"
    assert parse_ui_window_cmd("ajan beni gizle") == "hide"
    assert parse_ui_window_cmd("tepsiye at") == "hide"
    assert parse_ui_window_cmd("tepsiye gizle") == "hide"
    assert parse_ui_window_cmd("sistem tepsisine") == "hide"
    assert parse_ui_window_cmd("beni goster") == "show"
    assert parse_ui_window_cmd("chrome ac") is None
