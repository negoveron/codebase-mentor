import os
import requests
import chromadb
from dotenv import load_dotenv
from typing import List, Dict, Any

load_dotenv()

OLLAMA_URL  = os.getenv("OLLAMA_URL",  "http://rag-ollama:11434")
CHROMA_HOST = os.getenv("CHROMA_HOST", "rag-chroma")
CHROMA_PORT = int(os.getenv("CHROMA_PORT", "8000"))
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")
COLLECTION  = os.getenv("COLLECTION_NAME", "codebase")


def get_embedding(text: str) -> List[float]:
    r = requests.post(
        f"{OLLAMA_URL}/api/embeddings",
        json={"model": EMBED_MODEL, "prompt": text[:4000]},
        timeout=60,
    )
    r.raise_for_status()
    return r.json()["embedding"]


def index_chunks(chunks: List[Dict[str, Any]]) -> Dict:
    """Embeds y carga todos los chunks en ChromaDB, procesando por batches."""
    client = chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT)
    # reindex limpio: descartamos la colección previa para no acumular
    # chunks stale (los IDs cambian cuando cambia symbol_name o el orden).
    try:
        client.delete_collection(COLLECTION)
    except Exception:
        pass
    col = client.create_collection(
        name=COLLECTION,
        metadata={"hnsw:space": "cosine"}
    )

    BATCH = 50
    total = len(chunks)

    for batch_start in range(0, total, BATCH):
        batch = chunks[batch_start:batch_start + BATCH]
        ids, embeddings, docs, metas = [], [], [], []

        for i, chunk in enumerate(batch):
            global_i = batch_start + i
            chunk_id = (
                f"{chunk['metadata']['file_path']}"
                f"::{chunk['metadata']['symbol_name']}"
                f"::{global_i}"
            )
            print(f"  [{global_i+1}/{total}] {chunk['metadata']['symbol_name']}", flush=True)

            ids.append(chunk_id)
            embeddings.append(get_embedding(chunk['content']))
            docs.append(chunk['content'])
            metas.append(chunk['metadata'])

        col.add(
            ids=ids,
            embeddings=embeddings,
            documents=docs,
            metadatas=metas,
        )

    return {"indexed": total, "collection": COLLECTION}


if __name__ == "__main__":
    import sys
    from indexer.chunker import chunk_repo

    repo = sys.argv[1] if len(sys.argv) > 1 else "/repos/rag-local"
    print(f"Indexando {repo}...")
    chunks = chunk_repo(repo)
    print(f"✓ {len(chunks)} chunks extraídos, embeddings en proceso...")
    result = index_chunks(chunks)
    print("✓ Listo:", result)