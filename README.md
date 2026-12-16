<!-- # PaperMind

PaperMind is a web app for exploring research papers. Sign in, upload a PDF, wait for it to be indexed, then ask questions grounded in the paper. The workspace can display extracted paper content, answers with source passages, figures, and citation relationships.

## How it works

### 1. Sign in and upload

The React frontend provides signup/login and the paper workspace. It sends authenticated requests to the FastAPI backend using a JWT bearer token. Each uploaded paper is associated with the account that uploaded it.

A PDF upload is accepted by the backend, saved under a generated document ID, recorded in MongoDB, and queued as a background task. You may also provide a compatible MinerU `structured_content.json` file with the PDF. Without that file, the backend runs the configured MinerU command to extract structured pages and assets from the PDF.

### 2. Extract and index the paper

The document pipeline in `backend/pipeline/` performs these steps:

1. Load MinerU's structured page and block data.
2. Normalize it into paper elements such as headings, paragraphs, figures, tables, and references.
3. Split the elements into structure-aware, searchable chunks.
4. Build a within-paper citation graph and save normalized content, chunks, graph data, and a Markdown chunk export under the document's data directory.
5. Create a persistent, document-specific ChromaDB vector index from chunk embeddings.
6. Update the document status to `ready` (or record an error and mark it `failed`).

The frontend polls document status while processing is underway. Paper files and generated artifacts live in `backend/data/{document_id}/` by default. Set `PAPERMIND_DATA_DIR` to move this storage location.

### 3. Ask questions

When a question is submitted, the backend embeds it and retrieves relevant chunks from that paper's ChromaDB index. The answer generator uses the retrieved passages as context and returns source references. If `GROQ_API_KEY` is configured, it generates an answer with Groq; retrieved local figure assets can be included for vision-enabled questions. Without the key, the backend can return an extractive answer based on the retrieved passages.

Question history and document metadata/content are stored in MongoDB. Each account can access only its own documents.

### 4. Explore citations

The pipeline builds a paper-local citation graph from the processed chunks. When Neo4j is configured, PaperMind can also maintain cross-paper citation links and show the paper network. Neo4j is optional; core upload, indexing, and question answering can work without it.

## Project structure

```text
PaperMind/
├── backend/
│   ├── main.py                 # FastAPI app, shared setup, frontend serving
│   ├── run.py                  # Local API entry point
│   ├── config.py               # Environment-backed configuration
│   ├── routers/                # Auth, documents, RAG, citations, system endpoints
│   ├── services/               # Document processing and citation orchestration
│   ├── pipeline/
│   │   ├── parser/             # MinerU parsing and normalization
│   │   ├── chunking/           # Structure-aware chunk creation
│   │   ├── rag/                # Embeddings, vector search, answer generation
│   │   ├── graph/              # Paper-local citation graph
│   │   └── utils/              # File and table helpers
│   ├── tests/                  # Backend tests and fixtures
│   ├── docs/                   # Schema and migration notes
│   ├── API.md                  # Endpoint reference and processing details
│   └── requirements.txt        # Python dependencies
└── frontend/
    ├── src/
    │   ├── pages/              # Login and workspace screens
    │   └── components/         # Chat, paper, citation, graph, math UI
    ├── package.json            # React/Vite scripts and dependencies
    └── vite.config.js          # Frontend dev server configuration
```

## Services and data

- **MongoDB** stores accounts, document metadata, normalized elements, chunks, citation graph data, and question history.
- **ChromaDB** stores each paper's local vector index on disk alongside its processed files.
- **MinerU** extracts structured content and images from PDFs unless compatible structured JSON is uploaded directly.
- **Groq** optionally generates answers; without `GROQ_API_KEY`, responses use retrieved passages extractively.
- **Neo4j** optionally stores cross-paper citation relationships.
- **Redis** optionally supports JWT revocation on logout. Configure it when using token revocation.

## Requirements

- Python version compatible with the dependencies in `backend/requirements.txt`.
- Node.js and npm.
- MongoDB for accounts, document records, and chat history.
- MinerU and its model/runtime dependencies for PDF extraction, unless structured MinerU JSON is supplied with each PDF.
- Optional: Groq API key for generated answers, Neo4j for cross-paper citation networks, and Redis for logout token revocation.

## Configuration

Create `backend/.env` for local settings. The backend loads this file without overriding environment variables already set in the shell. Common settings include:

```env
# MongoDB
MONGO_URI=mongodb://localhost:27017
MONGO_DB_NAME=paper_mind

# Authentication: replace this value with a long random secret
JWT_SECRET=replace-with-a-long-random-secret
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=1440

# PDF extraction command; required when structured JSON is not uploaded
MINERU_COMMAND={python} -m backend.pipeline.mineru_extract --input {input} --output-dir {output_dir}
MINERU_TIMEOUT_SECONDS=900

# Optional answer generation
GROQ_API_KEY=
GROQ_VISION_MODEL=qwen/qwen3.8-27b

# Optional cross-paper citation graph
NEO4J_URI=
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=
NEO4J_DATABASE=neo4j

# Optional Redis token revocation
REDIS_HOST=
REDIS_PORT=14426
REDIS_USERNAME=default
REDIS_PASSWORD=

# Optional storage/upload overrides
# PAPERMIND_DATA_DIR=backend/data
# PAPERMIND_MAX_UPLOAD_MB=50
```

Keep credentials out of source control. `.env`, local data, Python virtual environments, frontend dependencies, and frontend build output are ignored by Git.

## Run locally

From the project root, install the Python and frontend dependencies:

```bash
python -m venv .venv-rag
# Windows PowerShell:
.venv-rag\Scripts\Activate.ps1
# macOS/Linux:
# source .venv-rag/bin/activate
python -m pip install -r backend/requirements.txt

cd frontend
npm install
npm run build
cd ..
```

Start the API from the project root:

```bash
python backend/run.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The interactive API reference is at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

For frontend development, run the backend and use a second terminal:

```bash
cd frontend
npm run dev
```

Vite serves the development UI at [http://localhost:5173](http://localhost:5173) and proxies API requests to the backend. The API serves `frontend/dist/` when it exists, so rebuild the frontend with `npm run build` to update the production UI served by FastAPI.

## Main API flow

1. Create an account with `POST /signup`, then log in with `POST /login`.
2. Send the returned access token as `Authorization: Bearer <token>`.
3. Upload a PDF to `POST /documents` and optionally include the structured content file.
4. Poll `GET /documents/{document_id}` until processing finishes.
5. Ask questions with `POST /documents/{document_id}/questions`; retrieve history from the matching questions endpoint.

See [`backend/API.md`](backend/API.md) for endpoint details and [`backend/README.md`](backend/README.md) for backend-specific setup notes.

## Tests

Backend tests are in `backend/tests/`. From the project root, run them with:

```bash
python -m pytest backend/tests
``` -->
# MinerUPipeline

Extract one local PDF at a time with MinerU 4.4.6. This folder can be moved
independently. It uses the existing MinerU environment and cache without
PaperMind, database services, or a web server. No weights are bundled.

From PowerShell in this folder, inspect the cache without inference.

```powershell
.\run.cmd --check
```

The launcher uses C:\Projects\PaperMind-Environments\mineru\Scripts\python.exe.
To select another installed interpreter, set $env:MINERU_PYTHON to its full path.
The check uses MinerU's local manifests and file sizes. It does not rehash weights.

## Extraction after Phase 5D approval

Check available memory first. Start with a single page on this 8 GB machine.

```powershell
.\run.cmd --input "C:\Papers\example.pdf" --pages 1 --output-dir ".\output\example-page1"
```

Replace the example path with a real PDF. Omit --pages for all pages, or use
--pages "1-3,5". Paths are relative to the calling directory. Choose a new
output folder for each run. Failed writes can leave partial output.

The standard tier uses ONNX and llama.cpp on CPU with one-page processing
windows. Full-document results can still consume additional RAM. Settings
apply to the launched process only. Missing cache entries stop the run.

Successful runs produce structured_content.json, middle_json.json, markdown.md
and any extracted assets. Keep the assets beside the exports. The launcher
reports page count and elapsed extraction time. Exit code zero indicates success.

## Offline tests

Run the following from this folder. Tests substitute a simulated parser.

```powershell
& 'C:\Projects\PaperMind-Environments\mineru\Scripts\python.exe' -B -m unittest -v test_pipeline
```
