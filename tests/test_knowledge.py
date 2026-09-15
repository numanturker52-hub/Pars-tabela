from agent.db.database import Database
from agent.knowledge import Indexer, chunk_text, cosine_similarity


def test_chunk_text_basic():
    text = " ".join(str(i) for i in range(1000))
    chunks = chunk_text(text, size_words=400, overlap=40)
    assert len(chunks) >= 2
    assert all(chunks)


def test_chunk_text_empty():
    assert chunk_text("") == []
    assert chunk_text("   ") == []


def test_chunk_text_short():
    assert chunk_text("kisa metin") == ["kisa metin"]


def test_cosine_similarity():
    assert cosine_similarity([1, 0, 0], [1, 0, 0]) == 1.0
    assert cosine_similarity([1, 0], [0, 1]) == 0.0
    assert abs(cosine_similarity([1, 1], [1, 1]) - 1.0) < 1e-9
    assert cosine_similarity([], [1]) == 0.0
    assert cosine_similarity([0, 0], [1, 1]) == 0.0


class _FakeEmbedIndexer(Indexer):
    """embed'i deterministik kelime-frekans vektoru ile degistirir (ollama'siz)."""

    _VOCAB = ["kedi", "kopek", "elma", "araba", "python", "deniz"]

    def embed(self, text):
        low = text.lower()
        return [float(low.count(w)) for w in self._VOCAB]


def _mk_indexer(cfg):
    db = Database(cfg["database"])
    return db, _FakeEmbedIndexer(db, "http://x", "fake-embed")


def test_index_and_search(cfg, tmp_path):
    (tmp_path / "a.txt").write_text("kedi kedi kedi python", encoding="utf-8")
    (tmp_path / "b.txt").write_text("araba deniz deniz", encoding="utf-8")
    (tmp_path / "skip.png").write_bytes(b"\x00")  # metin degil, atlanir

    db, idx = _mk_indexer(cfg)
    res = idx.index_path(str(tmp_path))
    assert res["ok"] is True
    assert res["indexed_files"] == 2

    found = idx.search("kedi", top_k=2)
    assert found["ok"] is True
    assert found["results"][0]["path"].endswith("a.txt")


def test_index_incremental_skip(cfg, tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("python araba", encoding="utf-8")
    db, idx = _mk_indexer(cfg)
    r1 = idx.index_path(str(tmp_path))
    assert r1["indexed_files"] == 1
    r2 = idx.index_path(str(tmp_path))  # degismedi -> skip
    assert r2["indexed_files"] == 0
    assert r2["skipped"] >= 1


def test_index_no_text_files(cfg, tmp_path):
    (tmp_path / "x.png").write_bytes(b"\x00")
    db, idx = _mk_indexer(cfg)
    res = idx.index_path(str(tmp_path))
    assert res["ok"] is False


def test_search_empty_index(cfg):
    db, idx = _mk_indexer(cfg)
    res = idx.search("herhangi")
    assert res["ok"] is True
    assert res["count"] == 0


def test_clear_and_status(cfg, tmp_path):
    (tmp_path / "a.txt").write_text("kedi python", encoding="utf-8")
    db, idx = _mk_indexer(cfg)
    idx.index_path(str(tmp_path))
    st = idx.status()
    assert st["files"] == 1 and st["chunks"] >= 1
    cleared = idx.clear()
    assert cleared["deleted_chunks"] >= 1
    assert idx.status()["chunks"] == 0


def test_embed_failure_returns_error(cfg, tmp_path):
    (tmp_path / "a.txt").write_text("kedi python", encoding="utf-8")
    db = Database(cfg["database"])

    class _NoEmbed(Indexer):
        def embed(self, text):
            return None

    idx = _NoEmbed(db, "http://x", "fake")
    res = idx.index_path(str(tmp_path))
    assert res["ok"] is False
    assert "embedding" in res["error"].lower()

    res2 = idx.search("x")
    assert res2["ok"] is False
