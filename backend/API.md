# PaperMind API reference

This API uploads a research paper, processes it into searchable chunks, stores
document metadata and chunks in MongoDB, keeps uploaded and derived files on
disk, and stores embeddings in a document-specific ChromaDB index.

## Start the API

Run from the main `PaperMind/` folder:

```bash
source .venv-rag/bin/activate
python backend/run.py
```

The API base URL is `http://127.0.0.1:8000`. Interactive Swagger documentation
is available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

The cross-paper citation network is an optional Neo4j feature. Configure
`NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`, and optionally
`NEO4J_DATABASE` in `backend/.env`. Without these settings,
document processing still works and the Paper network view explains that graph
storage is disabled. The network is private to each signed-in user. DOI and
arXiv IDs are used to match references to uploaded papers; other references
remain visible as unresolved reference nodes.

For generated answers, set `GROQ_API_KEY` in the environment or
`backend/.env`. Without it, the answer endpoint returns the best matching
passage extractively.

For signup and login, set `MONGO_URI`, `MONGO_DB_NAME`, and `JWT_SECRET` in
`backend/.env`. Replace the `JWT_SECRET` placeholder with a
long, random secret before using authentication outside local development.
`JWT_ALGORITHM` and `JWT_EXPIRE_MINUTES` are also configurable there.
For logout/token revocation, set `REDIS_HOST` and `REDIS_PASSWORD`; the Redis
port defaults to `14426` (`REDIS_PORT`) and username defaults to `default`
(`REDIS_USERNAME`). Revocation records contain token hashes and expire with
their corresponding JWTs. Redis must be available for authenticated requests.

## Processing flow

1. Upload a PDF, optionally with compatible MinerU structured JSON.
2. The API parses, normalizes, and chunks the extracted pages.
3. The backend's local pipeline in `backend/pipeline/` creates the within-paper
   citation graph, computes embeddings, and writes a persistent
   ChromaDB index for that document. Document metadata/status, normalized
   elements, chunks, and citation graph nodes/edges are stored in MongoDB.
   When Neo4j is configured, it also writes cross-paper `CITES` edges. A Neo4j
   outage does not fail document processing; status reports the graph state
   separately.
4. Poll the document status until it is `ready`.
5. Send questions to that document's question endpoint.

PDFs and derived pipeline files are stored under
`data/{document_id}/`. MongoDB stores each document under its uploader's
user ID, its status/summary, normalized elements, processed chunks, citation
graph, and question/answer history. ChromaDB remains the vector-search index.
Documents already present on disk from before MongoDB ownership was added are
not imported automatically because they have no verified owner. Re-upload them
while logged in, or migrate them with an explicit owner assignment.

## Authentication and ownership

Call `POST /signup` and then `POST /login`. Send the returned access token with
each document request:

```http
Authorization: Bearer YOUR_ACCESS_TOKEN
```

Documents are private to the account that uploaded them. Requests for another
user's document return `404 Not Found`. Question requests are also saved to
MongoDB with their answer, retrieval settings, and returned source references.

## Endpoints

### `GET /conversations`

List the signed-in user's uploaded-paper chats, newest activity first. Each item
includes the document title, processing status, filename, and most recent
question when one exists. `limit` defaults to `100` and accepts values from
`1` to `100`. In the current UI, one uploaded paper corresponds to one saved
conversation.

### `GET /documents/{document_id}/citation-network`

Return only the selected document's outgoing citation network as `nodes` and
directed `CITES` edges. The document must belong to the signed-in user and be
ready. Other documents' bibliography edges are not included. Returns
`{"status":"disabled","nodes":[],"edges":[]}` when Neo4j is not configured.

### `POST /documents/{document_id}/citation-network/rebuild`

Rebuild citation links from this document's normalized references. Use this
after enabling Neo4j or when you want to refresh this paper's graph. The
document must belong to the signed-in user and be ready.

### `GET /health`

Check that the API process is responding.

**Success response — `200 OK`**

```json
{
  "status": "ok"
}
```

### `POST /signup`

Create a user account. The email is stored in lowercase, and the password is
stored as an Argon2 hash.

```bash
curl -X POST http://127.0.0.1:8000/signup \
  -H 'Content-Type: application/json' \
  -d '{
    "full_name": "Test User",
    "email": "test.user@example.com",
    "password": "TestPass123!"
  }'
```

### `POST /login`

Verify an account and return a JWT access token. Send the token as a bearer
token to the document endpoints.

```bash
curl -X POST http://127.0.0.1:8000/login \
  -H 'Content-Type: application/json' \
  -d '{
    "email": "test.user@example.com",
    "password": "TestPass123!"
  }'
```

### `POST /logout`

Revoke the bearer token used for the request. The token is immediately rejected
by protected endpoints and its hash is stored in Redis until the JWT expires.

```bash
curl -X POST http://127.0.0.1:8000/logout \
  -H "Authorization: Bearer <access_token>"
```

**Success response — `200 OK`**

```json
{
  "message": "Logged out successfully."
}
```

### `POST /documents`

Upload a PDF and begin processing. This endpoint consumes
`multipart/form-data`.

| Form field | Type | Required | Description |
|---|---|---:|---|
| `file` | PDF file | Yes | PDF file; the filename must end in `.pdf` and the content must start with a PDF header. |
| `structured_content` | JSON file | No | MinerU JSON in the expected `pages`/`blocks` format. If omitted, the server must have a compatible `MINERU_COMMAND` configured. |

The upload limit defaults to **50 MB** and can be changed with
`PAPERMIND_MAX_UPLOAD_MB`.

**Success response — `202 Accepted`**

```json
{
  "document_id": "32-character-hex-id",
  "status": "processing",
  "status_url": "/documents/32-character-hex-id"
}
```

The returned ID is generated by the server. Use it for status, chunks, and
question requests.

**Example using the sample PDF and its existing MinerU output**

Run this command from the main `PaperMind/` folder:

```bash
curl -X POST http://127.0.0.1:8000/documents \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  -F "file=@/path/to/your-paper.pdf" \
  -F "structured_content=@/path/to/structured_content.json"
```

**Common errors**

- `401 Unauthorized` — a valid bearer token is required.
- `413 Payload Too Large` — one of the uploaded files exceeds the configured
  upload limit.
- `415 Unsupported Media Type` — the file is not named as a PDF, has no valid
  PDF header, or the structured JSON is not a JSON object.
- `422 Unprocessable Entity` — required multipart data is missing or invalid.

### `GET /documents/{document_id}`

Get processing status and, when ready, document summary information.

**Path parameter**

| Name | Description |
|---|---|
| `document_id` | ID returned by `POST /documents`. |

**Example**

```bash
curl http://127.0.0.1:8000/documents/YOUR_DOCUMENT_ID \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN"
```

During processing, the response has status `uploaded` or `processing`.
Successful processing returns a response similar to:

```json
{
  "document_id": "32-character-hex-id",
  "filename": "attention_is_all_you_need.pdf",
  "status": "ready",
  "has_structured_content": true,
  "error": null,
  "title": "Attention Is All You Need",
  "page_count": 15,
  "element_count": 161,
  "chunk_count": 89,
  "chunk_types": {
    "text": 30,
    "reference": 40
  },
  "citation_graph_stats": {
    "cites": 54,
    "refers_to_section": 3,
    "mentions": 12,
    "unresolved_citations": 0
  }
}
```

The `chunk_types` and `citation_graph_stats` counts depend on the document.
If processing fails, the response has `"status": "failed"` and an `error`
message describing the failure.

**Common errors**

- `404 Not Found` — the ID is malformed or the document is unknown.
- `401 Unauthorized` — a valid bearer token is required.
- `404 Not Found` — the document is unknown or belongs to another user.
- `503 Service Unavailable` — MongoDB document storage is unavailable.

### `POST /documents/{document_id}/questions`

Retrieve passages from a ready document and generate an answer. Send JSON with
`Content-Type: application/json`.

**Request body**

| Field | Type | Default | Constraints / description |
|---|---|---|---|
| `question` | string | Required | 1–4,000 characters. |
| `k` | integer | `5` | Number of source passages to return; 1–20. |
| `mode` | string | `"hybrid"` | One of `"dense"`, `"bm25"`, or `"hybrid"`. |
| `include_references` | boolean | `false` | Include bibliography/reference chunks in retrieval. |

**Example**

```bash
curl -X POST \
  http://127.0.0.1:8000/documents/YOUR_DOCUMENT_ID/questions \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{
    "question": "What is multi-head attention?",
    "k": 5,
    "mode": "hybrid",
    "include_references": false
  }'
```

**Success response — `200 OK`**

```json
{
  "document_id": "32-character-hex-id",
  "question": "What is multi-head attention?",
  "answer": "The answer based on retrieved passages...",
  "answer_mode": "llm: openai/gpt-oss-120b",
  "sources": [
    {
      "rank": 1,
      "chunk_id": "chunk_00014",
      "type": "text",
      "page": 4,
      "section": "3 Model Architecture",
      "content": "Source passage text...",
      "score": 0.0325,
      "dense_score": 0.783,
      "bm25_score": 7.91
    }
  ]
}
```

`answer` is Markdown text; the web interface renders its headings, lists,
emphasis, code, links, block quotes, and tables. `answer_mode` identifies
whether generation used the configured LLM or the extractive fallback. Each
source includes the retrieved chunk and its retrieval scores. When retrieved
chunks reference available local images, the configured vision model receives
those images together with their numbered passages. Up to three images are
attached per request; other retrieved assets remain available through the
asset endpoint.

**Common errors**

- `401 Unauthorized` — a valid bearer token is required.
- `404 Not Found` — the document is unknown or belongs to another user.
- `409 Conflict` — the document is still processing or processing failed; check
  its status first.
- `422 Unprocessable Entity` — invalid request values or no relevant chunks
  were found.
- `503 Service Unavailable` — MongoDB question-history storage is unavailable.

### `GET /documents/{document_id}/questions`

Return the most recent question-and-answer turns for the document in
chronological order. `limit` defaults to `50` and accepts values from `1` to
`100`. Each turn includes its retrieved sources, allowing a client to restore
the chat after a page refresh. Figure and table sources include an `asset_path`
when an extracted visual is available; request it from the document asset
endpoint to display the image.

### `GET /documents/{document_id}/chunks`

Return processed chunks for inspection. Only available when the document is
`ready`. Results are paginated in document order.

**Query parameter**

| Name | Type | Default | Constraints |
|---|---|---:|---|
| `offset` | integer | `0` | Zero or greater. |
| `limit` | integer | `100` | 1–500 chunks. |

**Example**

```bash
curl "http://127.0.0.1:8000/documents/YOUR_DOCUMENT_ID/chunks?offset=0&limit=20" \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN"
```

**Success response — `200 OK`**

```json
{
  "document_id": "32-character-hex-id",
  "total": 89,
  "chunks": [
    {
      "chunk_id": "chunk_00001",
      "document_id": "32-character-hex-id",
      "type": "text",
      "content": "Chunk text...",
      "embedding_text": "Document title > Section\\n\\nChunk text...",
      "metadata": {
        "page": 1,
        "section": "Abstract"
      }
    }
  ]
}
```

**Common errors**

- `401 Unauthorized` — a valid bearer token is required.
- `404 Not Found` — the document is unknown or belongs to another user.
- `409 Conflict` — the document is not ready yet.
- `422 Unprocessable Entity` — `offset` is negative or `limit` is outside 1–500.

### `GET /documents/{document_id}/elements`

Return normalized MinerU elements in document order. `offset` defaults to `0`;
`limit` defaults to `100` and can be from `1` to `500`. The response includes
the total element count.

### `GET /documents/{document_id}/citation-graph`

Return the complete citation graph with its nodes, edges, and graph statistics.
Both endpoints require authentication, enforce document ownership, and return
`409 Conflict` until processing is complete.

### `GET /documents/{document_id}/assets/{asset_path}`

Serve an extracted image or other generated asset referenced by a normalized
element or chunk. Use the document-relative `asset_path` returned by those
endpoints (for example, `mineru/images/page_2_image_body_0.jpg`). Access is
limited to the document owner and ready documents; paths resolving outside the
document's storage directory return `404 Not Found`.

## MinerU extraction format

The pipeline expects a JSON object with a `pages` list; each page contains a
`blocks` list. A typical shape is:

```json
{
  "pages": [
    {
      "page_idx": 0,
      "blocks": [
        {
          "type": "text",
          "content": "Extracted paragraph text"
        }
      ]
    }
  ]
}
```

When uploading only a PDF, configure `MINERU_COMMAND` before starting the
backend. Its command template must contain `{input}` and `{output_dir}` and
write a compatible `structured_content.json` somewhere inside the output
directory. The backend includes `backend.pipeline.mineru_extract` as the
default wrapper;
it runs MinerU's local `standard` parser and saves the structured JSON and image
assets into that directory. The first run may download model weights. If you
already extracted the JSON separately, submit it with the `structured_content`
form field instead.
For server-side extraction, generated structured JSON and images remain under
`data/{document_id}/mineru/`. The command should keep image assets
inside `{output_dir}`. The pipeline rewrites generated asset references to
document-relative paths (for example `mineru/images/figure.jpg`) in normalized
elements and chunks.

## Operational notes

- Each document gets its own persistent ChromaDB index and cannot retrieve
  chunks from another document.
- Processing uses FastAPI in-process background tasks. For production or
  long-running multi-worker deployments, use a durable task queue and shared
  storage.
- Configure the server for trusted clients before exposing it outside a
  development environment.
