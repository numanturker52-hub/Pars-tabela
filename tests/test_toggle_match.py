from agent.toggle_match import ENERGY_RULES, RULE_GROUPS, Toggle, match_rules
from agent.tools.registry import SETTING_TOOLS, TOOL_MAP


def test_fold_treats_status_as_bare_value():
    rule = (Toggle("pilot", "demo_control", fold=True, bare="on", status=None),)
    assert match_rules("pilot", rule) == [("demo_control", {"action": "on"})]
    assert match_rules("pilot durumu", rule) == [("demo_control", {"action": "on"})]
    assert match_rules("pilot kapat", rule) == [("demo_control", {"action": "off"})]


def test_settings_page_phrase_is_not_a_toggle():
    assert match_rules("ucak modu ayarlari", ENERGY_RULES) is None


def test_rule_tools_are_registered_controls():
    tools = {rule.tool for group in RULE_GROUPS for rule in group}
    assert tools
    assert tools <= SETTING_TOOLS
    assert tools <= set(TOOL_MAP)


def test_read_status_stays_separate_from_bare_on():
    rule = (Toggle("lamba", "demo_control"),)
    assert match_rules("lamba", rule) == [("demo_control", {"action": "on"})]
    assert match_rules("lamba durumu", rule) == [("demo_control", {"action": "get"})]
