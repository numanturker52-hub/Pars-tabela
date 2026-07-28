from __future__ import annotations

import re
from pathlib import Path

from agent.paths import resolve_path
from agent.safety import confirm_action, scan_python_code
from agent.subprocess_win import run_hidden

PREF_PROJECT = "code_project_path"
PREF_LAST_FILE = "code_last_file"

TEMPLATE_PY = '''#!/usr/bin/env python3
"""{desc}"""


def main():
    {body}


if __name__ == "__main__":
    main()
'''

TEMPLATE_SCRIPT = """#!/usr/bin/env python3
{body}
"""


def _extract_code(text: str) -> str:
    """LLM cevabindan saf kod cikar."""
    text = text.strip()
    m = re.search(r"```(?:python|py)?\s*\n(.*?)```", text, re.S | re.I)
    if m:
        return m.group(1).strip()
    if "def " in text or "import " in text or "print(" in text:
        lines = []
        for line in text.splitlines():
            if line.strip().startswith(("```", "# Kod", "# kod")):
                continue
            lines.append(line)
        return "\n".join(lines).strip()
    return text


class CodeMode:
    def __init__(self, db, cfg: dict, brain=None):
        self.db = db
        self.cfg = cfg
        self.brain = brain
        self.auto_run = bool(cfg.get("code_auto_run", True))
        self.max_fix = int(cfg.get("code_max_fix_rounds", 3))

    def project_dir(self) -> Path:
        raw = self.db.get_pref(PREF_PROJECT, str(self.cfg.get("code_project", "")))
        if not raw:
            raw = str(Path(self.cfg.get("database", "agent.db")).parent / "code")
        p = Path(resolve_path(raw))
        p.mkdir(parents=True, exist_ok=True)
        return p

    def set_project(self, path: str) -> dict:
        p = Path(resolve_path(path))
        p.mkdir(parents=True, exist_ok=True)
        self.db.set_pref(PREF_PROJECT, str(p))
        self.db.upsert_learned("preference", "kod_proje", str(p), bump=2)
        return {"ok": True, "project": str(p)}

    def resolve_file(self, filename: str) -> Path:
        name = filename.strip().replace("\\", "/")
        if "/" in name or ":" in name:
            return Path(resolve_path(name))
        return self.project_dir() / name

    def write_code(self, filename: str, content: str) -> dict:
        fp = self.resolve_file(filename)
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(content, encoding="utf-8")
        self.db.set_pref(PREF_LAST_FILE, str(fp))
        return {"ok": True, "path": str(fp), "bytes": len(content.encode("utf-8"))}

    def _confirm_run(self, fp: Path) -> bool:
        auto = self.cfg.get("auto_confirm_exec", False) or self.cfg.get(
            "_scheduled_auto_confirm", False
        )
        try:
            code = fp.read_text(encoding="utf-8", errors="replace")
        except OSError:
            code = ""
        desc = f"Python calistir: {fp}"
        warnings = scan_python_code(code)
        if warnings:
            desc += f" — uyarilar: {', '.join(warnings[:4])}"
        return confirm_action(desc, auto_yes=auto)

    def run_python(
        self,
        filepath: str | Path,
        timeout: int = 60,
        *,
        skip_confirm: bool = False,
    ) -> dict:
        fp = Path(filepath)
        if not fp.exists():
            return {"ok": False, "error": f"Dosya yok: {fp}"}
        if not skip_confirm and not self._confirm_run(fp):
            return {"ok": False, "error": "Kullanici iptal etti"}
        proc = run_hidden(
            ["python", str(fp)],
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
            cwd=str(fp.parent),
        )
        return {
            "ok": proc.returncode == 0,
            "exit_code": proc.returncode,
            "stdout": proc.stdout[-6000:],
            "stderr": proc.stderr[-4000:],
            "path": str(fp),
        }

    def generate_code(self, description: str, filename: str = "script.py") -> str:
        prompt = (
            f"Asagidaki istek icin calisir Python 3 kodu yaz.\n"
            f"Dosya adi: {filename}\n"
            f"Istek: {description}\n\n"
            f"KURALLAR:\n"
            f"- Sadece Python kodu ver\n"
            f"- Markdown veya aciklama ekleme\n"
            f"- if __name__ == '__main__' blogu kullan\n"
        )
        try:
            from agent.brain import ollama_available

            if self.brain and ollama_available(self.cfg["ollama_url"]):
                model = self.brain._resolve_model()
                raw = self.brain._generate_api(prompt, model)
                code = _extract_code(raw)
                if code:
                    return code
        except Exception:
            pass
        return (
            "# Kod uretmek icin Ollama gerekli.\n"
            "# Cozum: ollama serve && ollama pull llama3.2:3b\n"
            f'raise RuntimeError("LLM gerekli: {description}")'
        )

    def fix_code(self, source: str, error: str, filename: str) -> str:
        prompt = (
            f"Bu Python dosyasi hata verdi. Sadece duzeltilmis tam kodu yaz.\n"
            f"Dosya: {filename}\n\n"
            f"HATA:\n{error[:2000]}\n\n"
            f"MEVCUT KOD:\n{source[:8000]}\n"
        )
        try:
            if self.brain:
                model = self.brain._resolve_model()
                raw = self.brain._generate_api(prompt, model)
                return _extract_code(raw)
        except Exception:
            pass
        return source

    def write_and_run(
        self,
        filename: str,
        content_or_desc: str,
        *,
        is_description: bool = False,
        auto_fix: bool | None = None,
    ) -> str:
        auto_fix = self.auto_run if auto_fix is None else auto_fix
        is_short_desc = len(content_or_desc.splitlines()) <= 1
        if is_description or (is_short_desc and "def " not in content_or_desc):
            code = self.generate_code(content_or_desc, filename)
        else:
            code = content_or_desc

        wr = self.write_code(filename, code)
        if not wr.get("ok"):
            return f"Yazma hatasi: {wr.get('error')}"

        fp = wr["path"]
        lines = [
            f"Kod yazildi: {fp}",
            "--- Kaynak ---",
            code[:1500] + ("..." if len(code) > 1500 else ""),
            "",
        ]

        if not self.auto_run and not auto_fix:
            lines.append("(Otomatik calistirma kapali — kod calistir dosya.py)")
            return "\n".join(lines)

        fix_rounds = 0
        current_code = code
        while True:
            run = self.run_python(fp)
            if run.get("ok"):
                lines.append("Calistirma: BASARILI")
                if run.get("stdout", "").strip():
                    lines.append(f"Cikti:\n{run['stdout'].strip()}")
                break

            err = (run.get("stderr") or run.get("error") or "Bilinmeyen hata").strip()
            lines.append(f"Calistirma: HATA (cikis {run.get('exit_code')})")
            lines.append(err[:800])

            if fix_rounds >= self.max_fix:
                lines.append(f"\n{self.max_fix} duzeltme denemesi bitti.")
                break

            fix_rounds += 1
            lines.append(f"\nDuzeltme denemesi {fix_rounds}/{self.max_fix}...")
            fixed = self.fix_code(current_code, err, filename)
            if fixed.strip() == current_code.strip():
                lines.append("Kod degismedi, durduruldu.")
                break
            current_code = fixed
            self.write_code(filename, current_code)
            lines.append("Kod guncellendi, tekrar calistiriliyor...")

        return "\n".join(lines)

    def try_handle(self, instruction: str) -> str | None:
        """Kod modu talimatlarini isler. None = normal akis."""
        t = instruction.strip()
        low = t.lower()

        # proje ayarla
        m = re.match(r"(?i)(?:kod\s+)?proje\s+(.+)", t)
        if m:
            r = self.set_project(m.group(1).strip())
            return f"Kod projesi: {r['project']}"

        if re.match(r"(?i)(?:kod\s+)?proje\s*$", t):
            return f"Kod projesi: {self.project_dir()}"

        # kod calistir
        m = re.match(r"(?i)kod\s+calistir\s+(.+\.py)", t)
        if m:
            run = self.run_python(self.resolve_file(m.group(1).strip()))
            if run.get("ok"):
                out = run.get("stdout", "").strip()
                return f"Basarili: {run['path']}\n{out}" if out else f"Basarili: {run['path']}"
            return f"Hata:\n{(run.get('stderr') or '')[:1000]}"

        # kod yaz dosya.py: icerik
        m = re.match(r"(?i)kod\s+yaz\s+([\w./\\-]+\.py)\s*:\s*(.+)", t, re.S)
        if m:
            return self.write_and_run(m.group(1).strip(), m.group(2).strip(), is_description=False)

        # dosya.py yaz ... ve calistir
        m = re.search(
            r"(?i)([\w./\\-]+\.py)\s+(?:yaz|olustur|oluştur)\s+(.+?)"
            r"(?:\s+ve\s+cal[iı]s[tş]t[iı]r|\s+calistir)?\s*$",
            t,
            re.S,
        )
        if m:
            desc = m.group(2).strip()
            do_run = "calistir" in low or "çalıştır" in low or self.auto_run
            return self.write_and_run(
                m.group(1).strip(),
                desc,
                is_description=True,
                auto_fix=do_run,
            )

        # kod modu ozet
        if low in ("kod modu", "kod modu bilgi", "kod yardim", "kod yardım"):
            return self.help_text()

        return None

    def help_text(self) -> str:
        return f"""Kod Modu

Proje klasoru: {self.project_dir()}
Otomatik calistir: {"acik" if self.auto_run else "kapali"}
Hata duzeltme: en fazla {self.max_fix} deneme

Ornekler:
  proje E:\\Agent\\code
  kod proje E:\\PAS
  hello.py yaz ekrana merhaba yazdir ve calistir
  kod yaz test.py: print("test")
  kod calistir hello.py
  kod modu
"""


def parse_coding(instruction: str) -> str | None:
    """Orchestrator icin kisa yol."""
    return None  # CodeMode.try_handle kullanilir
