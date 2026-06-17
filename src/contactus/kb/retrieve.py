from __future__ import annotations

from contactus.config import Settings
from contactus.kb.store import KBStore
from contactus.models import KBChunk
from contactus.ollama_client import OllamaClient


def search_kb(
    query: str,
    settings: Settings,
    *,
    top_k: int | None = None,
) -> tuple[list[KBChunk], float | None]:
    store = KBStore(settings)
    if store.count() == 0:
        return [], None

    k = top_k or settings.kb_top_k
    ollama = OllamaClient(settings)
    query_vec = ollama.embed([query])[0]
    results = store.query(query_embedding=query_vec, n_results=k)

    chunks: list[KBChunk] = []
    distances = results.get("distances", [[]])[0]
    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]

    for doc, meta, distance in zip(documents, metadatas, distances, strict=False):
        if not doc:
            continue
        score = max(0.0, 1.0 - float(distance))
        chunks.append(
            KBChunk(
                text=doc,
                source=str(meta.get("source", "unknown")),
                section=meta.get("section") or None,
                score=score,
            )
        )

    best = max((c.score for c in chunks), default=None)
    return chunks, best
