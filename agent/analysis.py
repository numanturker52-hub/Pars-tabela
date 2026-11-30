from __future__ import annotations

import re
from typing import Any

from agent.paths import resolve_path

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

STRICT_SECTION_RULES = (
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
STRICT_CITED_BULLET_RE = re.compile(
    r"^\s*-\s+.+\[\s*kaynak\s*:\s*[^\[\]]+\]\s*$",
    re.IGNORECASE,
)
STRICT_EMPTY_SECTION_RE = re.compile(
    r"(?i)\b(yok|bulunamadi|bulunamad[iı]|none|n/?a|veri yok|tespit yok|risk yok)\b",
)
ANALYSIS_READONLY_RE = re.compile(
    r"(?i)\b("
    r"analiz|de[gğ]erlendir|kapsaml[iı]\s+rapor|dosya.?bazl[iı]|"
    r"json\s+envanter|kanitli\s+rapor|kanıtlı\s+rapor"
    r")\b",
)
ANALYSIS_PATH_RE = re.compile(
    r"(?i)(?:\"([^\"]+)\"|'([^']+)'|"
    r"([A-Za-z]:\\[^\s\"'`]+)|"
    r"(\\\\[^\s\"'`]+)|"
    r"\b(pas|agent|indirilenler|downloads|masaustu|desktop|belgeler|documents)\b)",
)
# Analiz modu allowlist. Listede olmayan her arac (yeni GUI/izleyici dahil) engellenir.
ANALYSIS_READONLY_TOOLS = frozenset(
    {
        "list_dir",
        "read_file",
        "search_files",
        "system_info",
        "get_processes",
        "clipboard_read",
        "read_selection",
        "clipboard_history",
        "screen_capture",
        "screen_read_text",
        "screen_describe",
        "find_on_screen",
        "get_screen_size",
        "get_mouse_position",
        "list_windows",
        "list_watches",
        "list_scheduled_tasks",
        "search_documents",
        "index_status",
        "startup_status",
        "battery_status",
        "wifi_status",
        "file_info",
        "disk_usage",
    }
)


def analysis_tool_allowed(tool_name: str) -> bool:
    """Analiz/rapor modunda yalnizca okuma ve ekran anlatimi."""
    return tool_name in ANALYSIS_READONLY_TOOLS


def is_analysis_readonly_mode(instruction: str) -> bool:
    """Analiz/rapor talimatlarinda yan etki (silme/yazma/shell) engellenir."""
    return bool(ANALYSIS_READONLY_RE.search(instruction or ""))


def extract_analysis_roots(instruction: str) -> list[str]:
    """Analiz talimatindan yerel kok yollari cikarir."""
    roots: list[str] = []
    seen: set[str] = set()
    for m in ANALYSIS_PATH_RE.finditer(instruction or ""):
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


def is_strict_analysis_mode(instruction: str) -> bool:
    text = instruction.lower()
    has_strict_json_hint = any(k in text for k in STRICT_JSON_HINTS)
    has_section_hint = any(k in text for k in STRICT_SECTION_HINTS)
    has_source_hint = any(k in text for k in STRICT_SOURCE_HINTS)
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


def match_strict_section_header(line: str) -> tuple[int, str] | None:
    for section_id, canonical_header, pattern in STRICT_SECTION_RULES:
        if pattern.match(line):
            return section_id, canonical_header
    return None


def sanitize_strict_analysis_output(text: str) -> str:
    lines = text.splitlines()
    sections: dict[int, dict[str, Any]] = {
        section_id: {
            "header": canonical,
            "items": [],
            "has_no_data": False,
            "seen": False,
        }
        for section_id, canonical, _ in STRICT_SECTION_RULES
    }
    current_section: int | None = None

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue

        header = match_strict_section_header(line)
        if header:
            section_id, header_text = header
            sections[section_id]["header"] = header_text
            sections[section_id]["seen"] = True
            current_section = section_id
            continue

        if current_section is None:
            continue

        if STRICT_CITED_BULLET_RE.match(line):
            items = sections[current_section]["items"]
            assert isinstance(items, list)
            items.append(line)
            continue

        if STRICT_EMPTY_SECTION_RE.search(line):
            sections[current_section]["has_no_data"] = True

    out_lines: list[str] = []
    for section_id, _, _ in STRICT_SECTION_RULES:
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
