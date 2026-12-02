import pytest

from app.infrastructure.rag import llamaindex_ingest as li


class FakeStore:
    def __init__(self, done=()):
        self.done, self.resets = set(done), 0

    def ingested_files(self):
        return self.done

    def reset_store(self):
        self.resets += 1
        self.done = set()


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "a.pdf").write_bytes(b"x")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.pdf").write_bytes(b"x")
    return tmp_path


def _patch(monkeypatch, fake, pages):
    indexed = []
    monkeypatch.setattr(li, "store", fake)
    monkeypatch.setattr(li, "extract_pages", lambda path: pages.get(path.name, []))
    monkeypatch.setattr(li, "_index", lambda name, p: indexed.append((name, p)) or len(p))
    return indexed


def test_ingests_every_pdf_found_in_subfolders(monkeypatch, folder):
    indexed = _patch(monkeypatch, FakeStore(), {"a.pdf": [(1, "t1")], "b.pdf": [(1, "t"), (2, "u")]})

    assert li.ingest_folder(folder, log=lambda m: None) == 3
    assert [name for name, _ in indexed] == ["a.pdf", "b.pdf"]


def test_already_ingested_files_are_skipped_unless_reset(monkeypatch, folder):
    fake = FakeStore(done={"a.pdf"})
    indexed = _patch(monkeypatch, fake, {"a.pdf": [(1, "t")], "b.pdf": [(1, "t")]})

    li.ingest_folder(folder, log=lambda m: None)
    assert [name for name, _ in indexed] == ["b.pdf"] and fake.resets == 0

    indexed.clear()
    li.ingest_folder(folder, reset=True, log=lambda m: None)
    assert [name for name, _ in indexed] == ["a.pdf", "b.pdf"] and fake.resets == 1


def test_pdf_without_text_is_reported_not_indexed(monkeypatch, folder):
    logs = []
    indexed = _patch(monkeypatch, FakeStore(), {"b.pdf": [(1, "t")]})

    assert li.ingest_folder(folder, log=logs.append) == 1
    assert [name for name, _ in indexed] == ["b.pdf"]
    assert any("a.pdf" in line and "aucun texte" in line for line in logs)


def test_empty_folder_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        li.ingest_folder(tmp_path)


def test_documents_keep_file_and_page_out_of_the_embedded_text():
    pytest.importorskip("llama_index.core")
    docs = li.build_documents("mhm.pdf", [(1, "Menstrual hygiene"), (3, "Waste disposal")])

    assert [d.metadata for d in docs] == [
        {"file_name": "mhm.pdf", "page": 1}, {"file_name": "mhm.pdf", "page": 3}]
    assert all(set(d.excluded_embed_metadata_keys) == {"file_name", "page"} for d in docs)


def test_splitter_chunks_inherit_file_and_page():
    pytest.importorskip("llama_index.core")
    docs = li.build_documents("mhm.pdf", [(2, " ".join(f"Phrase numéro {i}." for i in range(400)))])
    nodes = li.make_splitter().get_nodes_from_documents(docs)  # sans NLTK : aucun téléchargement

    assert len(nodes) > 1
    assert all(n.metadata == {"file_name": "mhm.pdf", "page": 2} for n in nodes)


def test_sentence_split_keeps_the_text_intact():
    text = "First sentence. Second one!\nThird? Fourth, no stop"

    parts = li.split_sentences(text)

    assert "".join(parts) == text
    assert [p.strip() for p in parts] == ["First sentence.", "Second one!", "Third?", "Fourth, no stop"]
    assert li.split_sentences("") == []
