# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Codebase Mentor is a self-hosted RAG service that answers natural-language questions about a code repository. It indexes Python source into a vector store and answers queries by retrieving relevant code chunks and feeding them to a local LLM. All inference is local — it relies on **external** Ollama and ChromaDB containers, not bundled ones.

Responses from the LLM are in Spanish by design (see `SYSTEM_PROMPT` in [api/main.py](api/main.py)).

## Architecture

The flow is a three-stage pipeline. Understanding how the stages hand off data is the key to working here:

1. **Chunking** ([indexer/chunker.py](indexer/chunker.py)) — Uses tree-sitter to parse `.py` files into a real AST, then extracts `function_definition` and `class_definition` nodes as chunks. Chunks shorter than 30 or longer than 6000 chars are skipped, but the visitor still recurses into their children (so nested functions/methods inside an oversized class are still captured). Each chunk carries metadata: `file_path`, `symbol_name`, `type`, `start_line`, `end_line`, `language`.

2. **Indexing** ([indexer/indexer.py](indexer/indexer.py)) — Embeds each chunk's content via Ollama's `/api/embeddings` (text truncated to 4000 chars) and upserts into a ChromaDB collection using cosine distance, in batches of 50. Chunk IDs are `{file_path}::{symbol_name}::{i}`.

3. **Retrieval + generation** ([api/main.py](api/main.py)) — `/ask-code` embeds the question, queries ChromaDB for the top `n_results` chunks, groups them by file via `assemble_context` (markdown blocks sorted by line), and sends them as context to Ollama's `/api/generate` with the coder model. Returns the answer plus a `sources` list.

The metadata schema produced in stage 1 is consumed verbatim in stages 2 and 3 (`assemble_context` reads `file_path`/`start_line`/`symbol_name`). Changing chunk metadata keys requires updating all three files.

`embed()` is duplicated in both `api/main.py` and `indexer/indexer.py` — keep the truncation length and model in sync if you change either.

### External dependencies (not in this repo)

The service expects two containers already running on an external Docker network (`rag-local_default`):
- **rag-ollama** (`OLLAMA_URL`) — serves `nomic-embed-text` (embeddings) and `qwen2.5-coder:7b` (generation).
- **rag-chroma** (`CHROMA_HOST:CHROMA_PORT`) — the ChromaDB vector store.

All hostnames/models/ports are configured via env vars (see [.env.example](.env.example)); defaults live inline in each module.

## Running

```bash
docker compose up --build          # starts the API on :8090 with hot-reload
```

Repos to index are mounted read-only at `/repos` inside the container (the compose file maps `/data/desarrollo` → `/repos:ro`). `DEFAULT_REPO_PATH` defaults to `/repos/rag-local`.

The compose service depends on the external `rag-local_default` network — verify it exists with `docker network ls | grep rag` before starting.

### API endpoints

- `GET /health` — liveness + active model.
- `GET /stats` — chunk count in the collection.
- `POST /index-repo` `{"path": "/repos/..."}` — chunk and index a repo. Run this before asking questions.
- `POST /ask-code` `{"question": "...", "n_results": 8}` — RAG query.
- `GET /docs` — Swagger UI. `/` serves the placeholder frontend.

### Indexing from the CLI

The indexer is runnable standalone (chunks + embeds in one step):

```bash
python -m indexer.indexer /repos/some-repo
```

## Constraints to keep in mind

- **Python-only.** The chunker only handles `.py` files via `tree-sitter-python`. Adding another language means wiring up its tree-sitter grammar and node types in `extract_chunks`.
- **No tests, linter, or CI** exist in this repo yet.
- The frontend ([frontend/index.html](frontend/index.html)) is a placeholder; it's served as static files mounted at `/`.
