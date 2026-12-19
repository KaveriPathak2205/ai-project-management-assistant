"""Search index: splits documents into chunks, embeds them and stores them in ChromaDB."""
import re
from functools import lru_cache

from app import config
from app.models import Activity

# nomic-embed-text works best when texts say whether they are documents or queries.
# If you change EMBED_MODEL to a model without this convention, set both to "".
DOC_PREFIX = "search_document: "
QUERY_PREFIX = "search_query: "


class OllamaEmbedder:
    """Turns text into vectors with a local Ollama embedding model."""
    def __init__(self, model: str | None = None, base_url: str | None = None):
        from langchain_ollama import OllamaEmbeddings
        self._emb = OllamaEmbeddings(model=model or config.EMBED_MODEL,
                                     base_url=base_url or config.OLLAMA_BASE_URL)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._emb.embed_documents([DOC_PREFIX + t for t in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._emb.embed_query(QUERY_PREFIX + text)


@lru_cache(maxsize=8)
def _client(path: str):
    import chromadb
    from chromadb.config import Settings
    # Telemetry is switched off so that nothing about your documents leaves the laptop.
    return chromadb.PersistentClient(path=path, settings=Settings(anonymized_telemetry=False))


def get_collection():
    return _client(config.CHROMA_DIR).get_or_create_collection(
        name="project_docs", metadata={"hnsw:space": "cosine"})


# ---------- chunking ----------
def chunk_text(text: str, size: int | None = None, overlap: int | None = None) -> list[str]:
    """Splits text at sentence ends into chunks of about `size` characters.
    The last sentences of a chunk are repeated at the start of the next (overlap)."""
    size = size or config.CHUNK_CHARS
    overlap = config.CHUNK_OVERLAP if overlap is None else overlap
    text = " ".join(text.split())
    if not text:
        return []
    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks, current, length = [], [], 0
    for s in sentences:
        if current and length + len(s) + 1 > size:
            chunks.append(" ".join(current))
            carry, carried = [], 0
            for prev in reversed(current):
                if carried + len(prev) > overlap:
                    break
                carry.insert(0, prev)
                carried += len(prev) + 1
            current, length = carry, carried
        current.append(s)
        length += len(s) + 1
    if current:
        chunks.append(" ".join(current))
    return chunks


def activity_text(a: Activity) -> str:
    """One schedule row written as a sentence-like chunk, with its column names."""
    def val(x, unit=""):
        return "not stated" if x is None else f"{x}{unit}"
    return (f"Activity: {a.name}. Owner: {val(a.owner)}. Milestone: {'yes' if a.is_milestone else 'no'}. "
            f"Planned finish: {val(a.planned_finish)}. Forecast finish: {val(a.forecast_finish)}. "
            f"Actual finish: {val(a.actual_finish)}. Progress: {val(a.percent_complete, '%')}. "
            f"Blocker: {val(a.blocker)}.")


# ---------- writing to the index ----------
def index_schedule(embedder, project_id: int, document_id: int, activities: list[Activity]) -> int:
    """Indexes one chunk per schedule row. Replaces the project's earlier schedule rows."""
    if not activities:
        return 0
    texts = [activity_text(a) for a in activities]
    vectors = embedder.embed_documents(texts)           # may fail; nothing is changed yet
    metas = [{"project_id": project_id, "document_id": document_id, "kind": "excel_row",
              "file": a.source.file, "sheet": a.source.sheet or "",
              "row": a.source.row or 0, "page": 0} for a in activities]
    ids = [f"d{document_id}-row{a.source.row}-{i}" for i, a in enumerate(activities)]
    col = get_collection()
    col.delete(where={"$and": [{"project_id": project_id}, {"kind": "excel_row"}]})
    col.upsert(ids=ids, documents=texts, embeddings=vectors, metadatas=metas)
    return len(texts)


def index_pdf(embedder, project_id: int, document_id: int, file_name: str, pages: list[dict]) -> int:
    """Indexes PDF text chunks with their page numbers. Replaces an older copy of the same file name."""
    texts, metas, ids = [], [], []
    for p in pages:
        for n, chunk in enumerate(chunk_text(p["text"])):
            texts.append(chunk)
            metas.append({"project_id": project_id, "document_id": document_id, "kind": "pdf",
                          "file": file_name, "sheet": "", "row": 0, "page": p["page"]})
            ids.append(f"d{document_id}-p{p['page']}-c{n}")
    if not texts:
        return 0
    vectors = embedder.embed_documents(texts)
    col = get_collection()
    col.delete(where={"$and": [{"project_id": project_id}, {"file": file_name}]})
    col.upsert(ids=ids, documents=texts, embeddings=vectors, metadatas=metas)
    return len(texts)


# ---------- reading from the index ----------
def search(embedder, project_id: int, query: str, k: int) -> list[dict]:
    """Returns up to k chunks of this project, best match first."""
    col = get_collection()
    if col.count() == 0:
        return []
    res = col.query(query_embeddings=[embedder.embed_query(query)],
                    n_results=min(k, col.count()),
                    where={"project_id": project_id},
                    include=["documents", "metadatas", "distances"])
    return [{"text": d, "meta": m, "distance": dist}
            for d, m, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0])]
