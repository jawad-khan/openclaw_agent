---
name: contactus-kb
description: "Knowledge base for contact-us answers — ingest website/PDFs, vector search with similarity floor."
metadata:
  openclaw:
    emoji: "📚"
---

# Contact-us knowledge base

Grounded answers only. Sources: company website URLs + PDFs.

## Ingest

Edit `kb/sources.json` then:

```bash
contactus kb ingest --sources kb/sources.json
```

Chunks are ~400 tokens with overlap, tagged by source URL/PDF and section.

## Search

```bash
contactus kb search "What industries do you serve?"
```

Retrieval uses a local SQLite vector store + Ollama embeddings (`OLLAMA_EMBED_MODEL`, default `nomic-embed-text`).

## Quality bar

- Answers cite retrieved chunks
- Below `KB_SIMILARITY_FLOOR` (default 0.55) → escalate, do not answer
- Re-ingest when website/PDFs change

## Ollama models

Pull before first use:

```bash
ollama pull llama3.2
ollama pull nomic-embed-text
```
