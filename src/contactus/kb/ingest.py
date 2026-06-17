from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader

CHUNK_SIZE = 400
CHUNK_OVERLAP = 60


@dataclass
class RawChunk:
    text: str
    source: str
    section: str | None


def _split_text(text: str, source: str, section: str | None = None) -> list[RawChunk]:
    words = re.split(r"\s+", text.strip())
    if not words:
        return []
    chunks: list[RawChunk] = []
    start = 0
    while start < len(words):
        end = min(len(words), start + CHUNK_SIZE)
        chunk_words = words[start:end]
        chunks.append(
            RawChunk(
                text=" ".join(chunk_words),
                source=source,
                section=section,
            )
        )
        if end >= len(words):
            break
        start = max(0, end - CHUNK_OVERLAP)
    return chunks


def fetch_website(url: str, *, max_pages: int = 12) -> list[RawChunk]:
    visited: set[str] = set()
    queue = [url]
    chunks: list[RawChunk] = []
    base_host = urlparse(url).netloc

    with httpx.Client(timeout=30.0, follow_redirects=True) as client:
        while queue and len(visited) < max_pages:
            current = queue.pop(0)
            if current in visited:
                continue
            visited.add(current)
            try:
                response = client.get(current)
                response.raise_for_status()
            except httpx.HTTPError:
                continue
            if "text/html" not in response.headers.get("content-type", "text/html"):
                continue
            soup = BeautifulSoup(response.text, "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "header"]):
                tag.decompose()
            title = (soup.title.string or current).strip() if soup.title else current
            for heading in soup.find_all(["h1", "h2", "h3"]):
                section = heading.get_text(" ", strip=True)
                sibling_text: list[str] = []
                for sibling in heading.find_all_next():
                    if sibling.name in {"h1", "h2", "h3"}:
                        break
                    if sibling.name in {"p", "li"}:
                        sibling_text.append(sibling.get_text(" ", strip=True))
                body = " ".join(sibling_text).strip()
                if body:
                    chunks.extend(_split_text(body, current, section or title))
            if not chunks:
                page_text = soup.get_text(" ", strip=True)
                chunks.extend(_split_text(page_text, current, title))
            for link in soup.find_all("a", href=True):
                href = urljoin(current, link["href"])
                parsed = urlparse(href)
                if parsed.netloc == base_host and href not in visited:
                    queue.append(href.split("#")[0])
    return chunks


def load_pdf(path: Path) -> list[RawChunk]:
    reader = PdfReader(str(path))
    chunks: list[RawChunk] = []
    for index, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if text.strip():
            chunks.extend(_split_text(text, str(path), f"page-{index}"))
    return chunks


def chunk_id(source: str, text: str) -> str:
    digest = hashlib.sha256(f"{source}:{text[:120]}".encode()).hexdigest()
    return digest[:16]
