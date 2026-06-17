from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import numpy as np

from contactus.config import Settings
from contactus.kb.ingest import RawChunk, chunk_id
from contactus.ollama_client import OllamaClient


class KBStore:
    """Local SQLite + numpy vector store (Chroma-compatible interface for v1)."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.db_path = settings.data_dir / "kb" / "vectors.sqlite"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.ollama = OllamaClient(settings)
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chunks (
                    id TEXT PRIMARY KEY,
                    text TEXT NOT NULL,
                    source TEXT NOT NULL,
                    section TEXT,
                    embedding BLOB NOT NULL
                )
                """
            )

    def upsert_chunks(self, chunks: list[RawChunk]) -> int:
        if not chunks:
            return 0
        embeddings = self.ollama.embed([c.text for c in chunks])
        with sqlite3.connect(self.db_path) as conn:
            for chunk, vector in zip(chunks, embeddings, strict=True):
                cid = chunk_id(chunk.source, chunk.text)
                conn.execute(
                    "INSERT OR REPLACE INTO chunks (id, text, source, section, embedding) VALUES (?, ?, ?, ?, ?)",
                    (
                        cid,
                        chunk.text,
                        chunk.source,
                        chunk.section,
                        json.dumps(vector).encode(),
                    ),
                )
        return len(chunks)

    def ingest_sources(self, urls: list[str], pdf_paths: list[Path]) -> dict[str, int]:
        from contactus.kb.ingest import fetch_website, load_pdf

        counts: dict[str, int] = {}
        for url in urls:
            chunks = fetch_website(url)
            counts[url] = self.upsert_chunks(chunks)
        for pdf in pdf_paths:
            chunks = load_pdf(pdf)
            counts[str(pdf)] = self.upsert_chunks(chunks)
        return counts

    def count(self) -> int:
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()
            return int(row[0]) if row else 0

    def query(self, query_embedding: list[float], n_results: int = 4) -> dict:
        query = np.array(query_embedding, dtype=np.float32)
        query_norm = np.linalg.norm(query) or 1.0
        rows: list[tuple] = []
        with sqlite3.connect(self.db_path) as conn:
            for row in conn.execute("SELECT text, source, section, embedding FROM chunks"):
                text, source, section, blob = row
                vec = np.array(json.loads(blob.decode()), dtype=np.float32)
                denom = (np.linalg.norm(vec) * query_norm) or 1.0
                score = float(np.dot(query, vec) / denom)
                distance = 1.0 - score
                rows.append((distance, text, source, section))

        rows.sort(key=lambda item: item[0])
        top = rows[:n_results]
        return {
            "distances": [[item[0] for item in top]],
            "documents": [[item[1] for item in top]],
            "metadatas": [[{"source": item[2], "section": item[3] or ""} for item in top]],
        }
