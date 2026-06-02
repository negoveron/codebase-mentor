from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
import chromadb, requests, os
from dotenv import load_dotenv
load_dotenv()

OLLAMA_URL   = os.getenv("OLLAMA_URL",   "http://rag-ollama:11434")
CHROMA_HOST  = os.getenv("CHROMA_HOST",  "rag-chroma")
CHROMA_PORT  = int(os.getenv("CHROMA_PORT", "8000"))
CODER_MODEL  = os.getenv("CODER_MODEL",  "qwen2.5-coder:7b")
EMBED_MODEL  = os.getenv("EMBED_MODEL",  "nomic-embed-text")
COLLECTION   = os.getenv("COLLECTION_NAME", "codebase")
DEFAULT_REPO = os.getenv("DEFAULT_REPO_PATH", "/repos/rag-local")

_chroma = None

def get_chroma():
    global _chroma
    if _chroma is None:
        _chroma = chromadb.HttpClient(
            host=CHROMA_HOST,
            port=CHROMA_PORT,
            settings=chromadb.Settings(anonymized_telemetry=False),
        )
    return _chroma

SYSTEM_PROMPT = """Eres un asistente experto en análisis de código.
Respondé en español. Citá archivos y funciones relevantes.
Si no encontrás la respuesta en el contexto, decilo claramente.
Para sugerencias de cambios, indicá exactamente qué modificar y dónde."""

app = FastAPI(title="Codebase Mentor")
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])

class IndexRequest(BaseModel):
    path: str = DEFAULT_REPO

class AskRequest(BaseModel):
    question: str
    n_results: int = 4

def embed(text: str):
    r = requests.post(f"{OLLAMA_URL}/api/embeddings",
                      json={"model": EMBED_MODEL, "prompt": text[:4000]},
                      timeout=60)
    r.raise_for_status()
    return r.json()["embedding"]

def assemble_context(docs, metas):
    by_file = {}
    for doc, meta in zip(docs, metas):
        by_file.setdefault(meta['file_path'], []).append(
            (meta['start_line'], meta['symbol_name'], doc))
    parts = []
    for fp, syms in by_file.items():
        block = f"## {fp}\n"
        for line, name, code in sorted(syms):
            block += f"\n### {name} (línea {line})\n{code}\n"
        parts.append(block)
    return "\n\n---\n\n".join(parts)

@app.get("/health")
async def health():
    return {"status": "ok", "model": CODER_MODEL}

@app.get("/stats")
async def stats():
    try:
        col   = await run_in_threadpool(lambda: get_chroma().get_collection(COLLECTION))
        count = await run_in_threadpool(col.count)
        return {"chunks": count, "collection": COLLECTION, "model": CODER_MODEL}
    except Exception as e:
        return {"chunks": 0, "collection": COLLECTION, "error": str(e)}

@app.post("/index-repo")
async def index_repo(req: IndexRequest):
    from indexer.chunker import chunk_repo
    from indexer.indexer import index_chunks
    chunks = await run_in_threadpool(chunk_repo, req.path)
    return await run_in_threadpool(index_chunks, chunks)

@app.post("/ask-code")
async def ask_code(req: AskRequest):
    col     = get_chroma().get_collection(COLLECTION)
    results = col.query(query_embeddings=[embed(req.question)],
                        n_results=req.n_results)
    docs    = results['documents'][0]
    metas   = results['metadatas'][0]
    context = assemble_context(docs, metas)
    prompt  = f"Contexto del código:\n\n{context}\n\nPregunta: {req.question}"
    r = requests.post(f"{OLLAMA_URL}/api/generate", json={
        "model": CODER_MODEL, "system": SYSTEM_PROMPT,
        "prompt": prompt, "stream": False,
        "options": {"num_ctx": 4096, "temperature": 0.1}
    }, timeout=600)
    return {
        "answer": r.json()["response"],
        "sources": [{"file": m['file_path'], "symbol": m['symbol_name'],
                     "line": m['start_line']} for m in metas]
    }

app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
