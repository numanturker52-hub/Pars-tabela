from __future__ import annotations

import re

from agent.db.database import Database
from agent.paths import ALIASES, set_dynamic_aliases

# Kac kez kullanilinca otomatik ogrenilsin
AUTO_ALIAS_THRESHOLD = 3


class Learner:
    """Kullaniciyi zamanla ogrenen modul — tamamen yerel SQL."""

    CORRECTION_PATTERNS = [
        r"(?i)(.+?)\s+derken\s+(.+?)\s+kastettim",
        r"(?i)(?:hayir|hayır|yanlis|yanlış|dogru degil|doğru değil)"
        r".*?(?:aslinda|aslında|soyle|şöyle)\s*(.+)",
        r"(?i)dogrusu\s*(?:bu|:)?\s*(.+)",
        r"(?i)demek istedigim\s*(.+)",
        r"(?i)soyle olmali\s*(.+)",
        r"(?i)şöyle olmalı\s*(.+)",
    ]

    PATH_TOOLS = frozenset(
        {
            "list_dir",
            "read_file",
            "write_file",
            "copy_path",
            "move_path",
            "delete_path",
            "create_dir",
            "search_files",
        }
    )

    def __init__(self, db: Database):
        self.db = db
        self._last_instruction = ""
        self._last_result = ""
        self._last_success = True
        self._last_error_info: dict | None = None
        self.refresh_path_aliases()

    def refresh_path_aliases(self) -> None:
        set_dynamic_aliases(self.db.get_learned_aliases())

    # ── Talimat oncesi / sonrasi ────────────────────────────────

    def before_run(self, instruction: str) -> str | None:
        """Ozel ogrenme komutlari. None = normal akis."""
        low = instruction.strip().lower()
        if low in (
            "ne ogrendin",
            "ne öğrendin",
            "ogrendiklerim",
            "öğrendiklerim",
            "ogrenme ozeti",
            "öğrenme özeti",
        ):
            return self.summary_text()
        if self._try_correction(instruction):
            return self.summary_text(prefix="Anladim, duzelttim ve kaydettim.\n\n")
        return None

    def after_run(
        self,
        instruction: str,
        result: str,
        tools_used: list[tuple[str, dict]],
        success: bool,
        last_error: dict | None = None,
    ) -> None:
        self._last_instruction = instruction
        self._last_result = result
        self._last_success = success
        self._last_error_info = last_error

        for tool_name, args in tools_used:
            path = self._extract_path(args)
            self.db.log_usage(tool_name, path, instruction, success)
            if path and tool_name in self.PATH_TOOLS:
                self._maybe_learn_path_alias(instruction, path)

        self.refresh_path_aliases()

    # ── Baglam ──────────────────────────────────────────────────

    def context_block(self) -> str:
        facts = self.db.top_learned_facts(limit=12)
        if not facts:
            return ""
        lines = ["Ogrenilen bilgiler (otomatik + duzeltmeler):"]
        for f in facts:
            if f["fact_type"] == "path_alias":
                lines.append(f"  '{f['key']}' -> {f['value']} ({f['hit_count']}x)")
            elif f["fact_type"] == "correction":
                lines.append(f"  Duzeltme: '{f['key']}' -> {f['value']}")
            elif f["fact_type"] == "preference":
                lines.append(f"  Tercih: {f['key']} = {f['value']}")
        top_paths = self.db.top_used_paths(limit=5)
        if top_paths:
            lines.append("Sik kullanilan yollar:")
            for p in top_paths:
                lines.append(f"  {p['path_used']} ({p['cnt']}x)")
        return "\n".join(lines)

    def summary_text(self, prefix: str = "") -> str:
        facts = self.db.all_learned_facts()
        if not facts:
            return (
                prefix + "Henuz otomatik ogrenilen bir sey yok.\n"
                "Kullandikca yollar ve duzeltmeleriniz kaydedilecek."
            )
        lines = [prefix + f"Ogrenilen {len(facts)} kayit:\n"]
        for f in facts:
            tip = {"path_alias": "Yol", "correction": "Duzeltme", "preference": "Tercih"}.get(
                f["fact_type"], f["fact_type"]
            )
            lines.append(f"  [{tip}] {f['key']} -> {f['value']}  ({f['hit_count']}x)")
        lines.append("\nSilmek icin: ogrenmeyi sil <anahtar>")
        return "\n".join(lines)

    # ── Ic mantik ───────────────────────────────────────────────

    def _try_correction(self, instruction: str) -> bool:
        t = instruction.strip()

        # ogrenmeyi sil pas
        m = re.match(r"(?i)ogrenmeyi sil\s+(.+)", t)
        if m:
            key = m.group(1).strip().strip("\"'")
            self.db.delete_learned(key)
            self.refresh_path_aliases()
            return True

        for pat in self.CORRECTION_PATTERNS:
            m = re.search(pat, t)
            if not m:
                continue
            groups = [g.strip() for g in m.groups() if g and g.strip()]
            if len(groups) >= 2:
                wrong, right = groups[0], groups[1]
                self.db.upsert_learned("correction", wrong.lower(), right, bump=2)
                self._learn_alias_from_correction(wrong, right)
            elif len(groups) == 1:
                right = groups[0]
                wrong = self._guess_wrong_from_last()
                if wrong:
                    self.db.upsert_learned("correction", wrong.lower(), right, bump=2)
                    self._learn_alias_from_correction(wrong, right)
                else:
                    self.db.upsert_learned("preference", "duzeltme", right, bump=1)
            self.refresh_path_aliases()
            return True
        return False

    def _guess_wrong_from_last(self) -> str:
        if self._last_error_info:
            code = self._last_error_info.get("error_code")
            if code == "path_not_found":
                path = self._last_error_info.get("path")
                if path:
                    return str(path).strip()
        if not self._last_result or self._last_success:
            return ""
        m = re.search(r"Klasör yok:\s*(.+)", self._last_result)
        if m:
            return m.group(1).strip()
        m = re.search(r"Klasor yok:\s*(.+)", self._last_result)
        if m:
            return m.group(1).strip()
        return ""

    def _learn_alias_from_correction(self, wrong: str, right: str) -> None:
        w = wrong.lower().strip()
        if len(w) <= 30 and not w.startswith("\\\\"):
            self.db.upsert_learned("path_alias", w, right, bump=3)

    def _maybe_learn_path_alias(self, instruction: str, path: str) -> None:
        keywords = self._path_keywords(instruction)
        for kw in keywords:
            if len(kw) < 2 or kw.isdigit():
                continue
            if kw.lower() in ALIASES:
                continue
            count = self.db.count_path_keyword(kw, path)
            if count >= AUTO_ALIAS_THRESHOLD:
                self.db.upsert_learned("path_alias", kw.lower(), path, bump=0)

    def _path_keywords(self, instruction: str) -> list[str]:
        words: list[str] = []
        m = re.search(
            r"(?i)^(.+?)\s+klas(?:o|ö)r",
            instruction,
        )
        if m:
            words.append(m.group(1).strip())
        for w in re.findall(r"[a-zA-Z:\\\._-]+", instruction):
            if len(w) >= 2 and w.lower() not in (
                "klasor",
                "klasör",
                "klasorundeki",
                "dosyalari",
                "dosyaları",
                "listele",
                "sirala",
                "sırala",
                "goster",
                "göster",
                "the",
                "and",
            ):
                words.append(w)
        return words[:5]

    @staticmethod
    def _extract_path(args: dict) -> str | None:
        for key in ("path", "source", "root", "destination"):
            v = args.get(key)
            if v and isinstance(v, str) and (":" in v or v.startswith("\\\\")):
                return v
        return None
