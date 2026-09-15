"""Yerel dosya zekasi: belgeleri parcalayip Ollama embeddings ile indeksler,
anlamsal (semantic) arama sunar.

Embedding cagrisi Ollama'nin /api/embeddings ucuna yapilir. `embed` disinda
tum mantik (parcalama, kosinus benzerligi) kutuphaneden bagimsiz ve testlidir.
"""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path
from typing import Any

try:
    import requests
except ImportError:
    requests = None  # type: ignore

# Indekslenebilir metin uzantilari
TEXT_EXTENSIONS = frozenset(
    {
        ".txt",
        ".md",
        ".markdown",
        ".rst",
        ".log",
        ".csv",
        ".tsv",
        ".json",
        ".yaml",
        ".yml",
        ".toml",
        ".ini",
        ".cfg",
        ".conf",
        ".py",
        ".js",
        ".ts",
        ".java",
        ".c",
        ".cpp",
        ".h",
        ".cs",
        ".go",
        ".rb",
        ".php",
        ".sh",
        ".ps1",
        ".bat",
        ".sql",
        ".html",
        ".xml",
        ".css",
    }
)

_MAX_FILE_BYTES = 2_000_000


def chunk_text(text: str, size_words: int = 400, overlap: int = 40) -> list[str]:
    """Metni kelime bazli, ortusmeli parcalara boler."""
    words = text.split()
    if not words:
        return []
    size_words = max(1, size_words)
    overlap = max(0, min(overlap, size_words - 1))
    chunks: list[str] = []
    step = size_words - overlap
    for start in range(0, len(words), step):
        chunk = " ".join(words[start : start + size_words])
        if chunk.strip():
            chunks.append(chunk)
        if start + size_words >= len(words):
            break
    return chunks


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


class Indexer:
    def __init__(self, db: Any, ollama_url: str, embed_model: str = "nomic-embed-text"):
        self.db = db
        self.url = ollama_url.rstrip("/")
        self.embed_model = embed_model
        self.logger = logging.getLogger("pc_agent.knowledge")

    def embed(self, text: str) -> list[float] | None:
        """Metni embedding vektorune cevirir. Hata olursa None."""
        if requests is None:
            return None
        try:
            r = requests.post(
                f"{self.url}/api/embeddings",
                json={"model": self.embed_model, "prompt": text},
                timeout=120,
            )
            r.raise_for_status()
            vec = r.json().get("embedding")
            if isinstance(vec, list) and vec:
                return [float(x) for x in vec]
        except (requests.RequestException, ValueError, TypeError):
            return None
        return None

    def _iter_files(self, root: Path, patterns: list[str], recursive: bool) -> list[Path]:
        import fnmatch

        if root.is_file():
            return [root]
        globber = root.rglob("*") if recursive else root.glob("*")
        out: list[Path] = []
        for p in globber:
            if not p.is_file():
                continue
            if p.suffix.lower() not in TEXT_EXTENSIONS:
                continue
            if patterns and not any(fnmatch.fnmatch(p.name, pat) for pat in patterns):
                continue
            out.append(p)
        return out

    def index_path(
        self,
        path: str,
        patterns: str = "*",
        recursive: bool = True,
        max_files: int = 500,
    ) -> dict:
        root = Path(path)
        if not root.exists():
            return {"ok": False, "error": f"Yol bulunamadi: {path}"}
        pats = [p.strip() for p in patterns.replace(";", ",").split(",") if p.strip()]
        files = self._iter_files(root, pats, recursive)[:max_files]
        if not files:
            return {"ok": False, "error": "Indekslenecek metin dosyasi bulunamadi"}

        indexed_files = 0
        total_chunks = 0
        skipped = 0
        embed_failed = False
        for fp in files:
            try:
                mtime = fp.stat().st_mtime
                if fp.stat().st_size > _MAX_FILE_BYTES:
                    skipped += 1
                    continue
                existing = self.db.get_doc_mtime(str(fp))
                if existing is not None and abs(existing - mtime) < 1e-6:
                    skipped += 1
                    continue
                text = fp.read_text(encoding="utf-8", errors="replace")
            except OSError:
                skipped += 1
                continue
            chunks = chunk_text(text)
            if not chunks:
                continue
            self.db.clear_doc_chunks_for_path(str(fp))
            file_chunks = 0
            for i, chunk in enumerate(chunks):
                vec = self.embed(chunk)
                if vec is None:
                    embed_failed = True
                    break
                self.db.add_doc_chunk(str(fp), i, chunk, json.dumps(vec), mtime)
                file_chunks += 1
            if embed_failed:
                break
            if file_chunks:
                indexed_files += 1
                total_chunks += file_chunks

        if embed_failed and total_chunks == 0:
            return {
                "ok": False,
                "error": (
                    f"Embedding alinamadi. Model indir: ollama pull {self.embed_model} "
                    f"(config 'embed_model')"
                ),
            }
        return {
            "ok": True,
            "indexed_files": indexed_files,
            "chunks": total_chunks,
            "skipped": skipped,
        }

    def search(self, query: str, top_k: int = 5) -> dict:
        qvec = self.embed(query)
        if qvec is None:
            return {
                "ok": False,
                "error": f"Embedding alinamadi. Model indir: ollama pull {self.embed_model}",
            }
        rows = self.db.iter_doc_chunks()
        if not rows:
            return {"ok": True, "query": query, "count": 0, "results": []}
        scored: list[tuple[float, dict]] = []
        for row in rows:
            try:
                vec = json.loads(row["embedding"])
            except (ValueError, TypeError):
                continue
            score = cosine_similarity(qvec, vec)
            scored.append((score, row))
        scored.sort(key=lambda t: t[0], reverse=True)
        results = [
            {
                "path": row["path"],
                "chunk_index": row["chunk_index"],
                "score": round(score, 4),
                "snippet": row["content"][:400],
            }
            for score, row in scored[: max(1, top_k)]
        ]
        return {"ok": True, "query": query, "count": len(results), "results": results}

    def clear(self, path: str = "") -> dict:
        if path:
            n = self.db.clear_doc_chunks_for_path(path)
        else:
            n = self.db.clear_all_doc_chunks()
        return {"ok": True, "deleted_chunks": n}

    def status(self) -> dict:
        stats = self.db.count_doc_chunks()
        return {"ok": True, **stats, "embed_model": self.embed_model}
