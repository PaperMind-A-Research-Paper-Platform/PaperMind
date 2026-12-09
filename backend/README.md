# PaperMind backend

The full-stack project has a top-level `frontend/` React application and this
`backend/` FastAPI application. The backend contains the document processing
pipeline, RAG services, API routers, and per-document storage.

## Run the project

Run commands from the main `PaperMind/` folder:

```bash
source .venv-rag/bin/activate
python -m pip install -r backend/requirements.txt
cd frontend
npm install
npm run build
cd ..
python backend/run.py
```

The API is at `http://127.0.0.1:8000`; its interactive documentation is at
`http://127.0.0.1:8000/docs`. The built React UI is served at
`http://127.0.0.1:8000/`.

For frontend development, run the backend in one terminal, then in a second:

```bash
cd frontend
npm run dev
```

Vite serves the development UI at `http://localhost:5173` and proxies API
requests to the backend.

## Project folders

- `routers/` groups authentication, document, RAG question, citation, and health endpoints.
- `services/` processes documents and syncs citation data.
- `pipeline/` contains MinerU parsing, normalization, chunking, embeddings,
  retrieval, generation, and local citation graph code.
- `data/` stores uploaded PDFs, processed JSON, images, and per-document ChromaDB indexes.
- `frontend/` is a sibling folder at the project root, not inside this directory.

MongoDB stores users, document metadata, chunks, elements, and chat history.
Neo4j stores the paper-level citation network. ChromaDB stores the local vector
index for each document.

## Configuration

Set service credentials in `backend/.env`. The backend reads this file at
startup. Common settings include MongoDB, Redis, Neo4j, and `GROQ_API_KEY`.

PDF-only processing uses this MinerU command template:

```env
MINERU_COMMAND={python} -m backend.pipeline.mineru_extract --input {input} --output-dir {output_dir}
```

MinerU writes structured JSON and image files beneath
`backend/data/{document_id}/mineru/`. The first extraction may download model
weights. Restart the backend after changing `.env`.

The RAG generator uses `openai/gpt-oss-120b` for text questions and defaults to
`qwen/qwen3.8-27b` when retrieved passages include figures or other image assets.
Set `GROQ_VISION_MODEL` in `backend/.env` to choose a different compatible
vision model.

## API groups

- Authentication: signup, login, logout.
- Documents: upload, status, conversations, chunks, elements, and assets.
- RAG questions: ask questions and restore question history.
- Citations: retrieve or rebuild the document's citation network and chunk graph.
- System: health check.

All route handlers are in `backend/routers/`; `backend/main.py` creates the
FastAPI app and includes the routers.
