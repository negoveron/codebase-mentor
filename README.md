# Codebase Mentor

**Codebase Mentor** es un servicio RAG (Retrieval‑Augmented Generation) auto‑alojado que permite responder preguntas en lenguaje natural sobre un repositorio de código. Indexa fuentes Python en una base de vectores y genera respuestas usando un modelo de código local. Todas las inferencias se realizan de forma local, delegando únicamente en contenedores externos de **Ollama** (embeddings + generación) y **ChromaDB** (almacenamiento vectorial).

> **Nota:** Las respuestas del modelo están en **español** (ver `SYSTEM_PROMPT` en `api/main.py`).

---

## Tabla de contenidos

1. [Características](#características)
2. [Arquitectura](#arquitectura)
3. [Requisitos previos](#requisitos-previos)
4. [Instalación y puesta en marcha](#instalación-y-puesta-en-marcha)
5. [Uso de la API](#uso-de-la-api)
6. [Indexado desde la CLI](#indexado-desde-la-cli)
7. [Variables de entorno](#variables-de-entorno)
8. [Desarrollo y pruebas locales](#desarrollo-y-pruebas-locales)
9. [Contribuir](#contribuir)
10. [Licencia](#licencia)

---

## Características

- **RAG especializado en Python**: solo los archivos `.py` son procesados mediante tree‑sitter, extrayendo funciones y clases como “chunks”.
- **Embeddings locales**: usa el modelo `nomic-embed-text` en Ollama.
- **Generación de código en español**: modelo `qwen2.5-coder:7b`.
- **Docker‑Compose listo para desarrollo** con hot‑reload del código.
- **API HTTP sencilla** (Swagger disponible).
- **Frontend placeholder** (`frontend/index.html`) para pruebas rápidas.

---

## Arquitectura

El flujo de datos se compone de tres etapas clave:

| Etapa | Archivo | Función |
|------|----------|---------|
| **Chunking** | `indexer/chunker.py` | Parseo con **tree‑sitter‑python** → extrae nodos `function_definition` y `class_definition`. Cada chunk lleva metadata: `file_path`, `symbol_name`, `type`, `start_line`, `end_line`, `language`. |
| **Indexado** | `indexer/indexer.py` | Embedding de cada chunk (texto truncado a 4000 c) mediante Ollama → upsert en **ChromaDB** (cosine similarity) en lotes de 50. IDs: `{file_path}::{symbol_name}::{i}`. |
| **Recuperación + Generación** | `api/main.py` | `/ask-code` recupera los `n_results` mejores chunks, los agrupa por archivo (`assemble_context`) y los pasa al modelo generador. Devuelve respuesta + lista de fuentes. |

> **Importante:** La metadata generada en la fase 1 se consume literalmente en las fases 2 y 3. Cambiar nombres de claves requiere actualizar los tres módulos.
> `embed()` está duplicado en `api/main.py` y `indexer/indexer.py`; mantenga la longitud de truncado y modelo sincronizados.

---

## Requisitos previos

1. **Docker** y **docker‑compose** instalados.
2. **Red Docker externa** llamada `rag-local_default` (usada por los contenedores Ollama y Chroma). Verifica con:

   ```bash
   docker network ls | grep rag
   ```

3. **Contenedores externos** en esa red:
   - `rag-ollama` (exponiendo `http://rag-ollama:11434`) con los modelos `nomic-embed-text` y `qwen2.5-coder:7b`.
   - `rag-chroma` (puerto 8000) ejecutando ChromaDB.

   Si aún no los tienes, lanza los proyectos correspondientes o usa la configuración que provee el repositorio *rag‑local*.

---

## Instalación y puesta en marcha

```bash
# 1. Clona el repositorio
git clone <url-del-repositorio>
cd codebase-mentor

# 2. Copia el archivo de ejemplo de variables de entorno
cp .env.example .env   # Edita .env si necesitas cambiar valores

# 3. Asegúrate de que la red Docker exista
docker network ls | grep rag-local_default || \
  docker network create rag-local_default

# 4. Levanta el stack
docker compose up --build
```

- El API se expone en **http://localhost:8090** con hot‑reload (cualquier cambio en los archivos locales se refleja al instante).
- Los repositorios a indexar se montan en `/repos` (solo lectura). Por defecto `DEFAULT_REPO_PATH=/repos/rag-local`.

---

## Uso de la API

| Método | Ruta | Descripción |
|--------|------|-------------|
| `GET` | `/health` | Estado de liveness + modelo activo. |
| `GET` | `/stats` | Cantidad de chunks almacenados en la colección. |
| `POST` | `/index-repo` | `{ "path": "/repos/…"}` – ejecuta chunking + indexing de un repo. |
| `POST` | `/ask-code` | `{ "question": "...", "n_results": 8 }` – consulta RAG. |
| `GET` | `/docs` | UI Swagger (documentación interactiva). |
| `GET` | `/` | Servir `frontend/index.html` (placeholder). |

Ejemplo de consulta RAG con `curl`:

```bash
curl -X POST http://localhost:8090/ask-code \
  -H "Content-Type: application/json" \
  -d '{"question":"¿Cómo funciona la fase de chunking?", "n_results":5}'
```

---

## Indexado desde la CLI

Para procesar y indexar repositorios sin iniciar el contenedor:

```bash
python -m indexer.indexer /repos/mi-repo
```

- El script **chunker** y **indexer** se ejecutan en la misma máquina, usando las mismas variables de entorno que el servicio Docker.

---

## Variables de entorno

| Variable | Valor por defecto | Descripción |
|----------|-------------------|-------------|
| `OLLAMA_URL` | `http://rag-ollama:11434` | URL del servidor Ollama (embeddings + generación). |
| `CHROMA_HOST` | `rag-chroma` | Host del contenedor ChromaDB. |
| `CHROMA_PORT` | `8000` | Puerto del contenedor ChromaDB. |
| `EMBED_MODEL` | `nomic-embed-text` | Modelo de embeddings usado por Ollama. |
| `CODER_MODEL` | `qwen2.5-coder:7b` | Modelo de generación de código. |
| `COLLECTION_NAME` | `codebase` | Nombre de la colección en Chroma. |
| `DEFAULT_REPO_PATH` | `/repos/rag-local` | Ruta de repositorio a indexar por defecto. |

Ajusta `.env` según tu entorno antes de levantar los contenedores.

---

## Desarrollo y pruebas locales

1. **Instala dependencias** (en tu host o dentro de un contenedor de desarrollo):

   ```bash
   pip install -r requirements.txt
   ```

2. **Ejecuta los módulos individualmente** para depuración:

   ```bash
   # FastAPI (API)
   uvicorn api.main:app --reload --port 8090

   # Indexador
   python -m indexer.indexer /repos/mi-repo
   ```

3. **Frontend**: el archivo `frontend/index.html` es estático; puedes abrirlo directamente en el navegador o servirlo a través de la API (`GET /`).

> **Limitaciones actuales**
>- Solo se soporta **Python**; añadir otro lenguaje requiere implementar su gramática en `chunker.py`.
>- No existen pruebas automatizadas, linter o CI.
>- El frontend es meramente ilustrativo.

---

## Contribuir

1. Haz un fork del repositorio.
2. Crea una rama descriptiva: `git checkout -b feature/mi-nueva-funcionalidad`.
3. Implementa cambios respetando el estilo existente (PEP‑8, comentarios claros, tipado opcional).
4. Asegúrate de que el flujo de chunking‑indexado‑retrieval sigue funcionando (`docker compose up` → `/index-repo` → `/ask-code`).
5. Abre un Pull Request describiendo la motivación y los cambios.

---

## Licencia

Este proyecto está licenciado bajo la **MIT License** – ver el archivo `LICENSE` para más detalles.