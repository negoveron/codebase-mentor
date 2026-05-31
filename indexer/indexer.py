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
    """Embeds y carga todos los chunks en ChromaDB."""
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

    ids, embeddings, docs, metas = [], [], [], []

    for i, chunk in enumerate(chunks):
        chunk_id = (
            f"{chunk['metadata']['file_path']}"
            f"::{chunk['metadata']['symbol_name']}"
            f"::{i}"
        )
        print(f"  [{i+1}/{len(chunks)}] {chunk['metadata']['symbol_name']}", flush=True)

        ids.append(chunk_id)
        embeddings.append(get_embedding(chunk['content']))
        docs.append(chunk['content'])
        metas.append(chunk['metadata'])

    # cargar en batches de 50
    BATCH = 50
    for i in range(0, len(ids), BATCH):
        col.add(
            ids=ids[i:i+BATCH],
            embeddings=embeddings[i:i+BATCH],
            documents=docs[i:i+BATCH],
            metadatas=metas[i:i+BATCH],
        )

    return {"indexed": len(ids), "collection": COLLECTION}


if __name__ == "__main__":
    import sys
    from indexer.chunker import chunk_repo

    repo = sys.argv[1] if len(sys.argv) > 1 else "/repos/rag-local"
    print(f"Indexando {repo}...")
    chunks = chunk_repo(repo)
    print(f"✓ {len(chunks)} chunks extraídos, embeddings en proceso...")
    result = index_chunks(chunks)
    print("✓ Listo:", result)