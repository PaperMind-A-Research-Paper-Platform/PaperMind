import asyncio
import hashlib
import json
import logging
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

import jwt
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    UploadFile,
)
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING, DESCENDING
from pymongo.errors import PyMongoError
from pwdlib import PasswordHash
from pydantic import BaseModel, EmailStr, Field
import redis
from redis.exceptions import RedisError
from starlette.concurrency import run_in_threadpool

from backend.config import (
    DATA_DIR,
    JWT_ALGORITHM,
    JWT_EXPIRE_MINUTES,
    JWT_SECRET,
    MAX_UPLOAD_BYTES,
    MONGO_DB_NAME,
    MONGO_URI,
    REDIS_HOST,
    REDIS_PASSWORD,
    REDIS_PORT,
    REDIS_USERNAME,
)
from backend.services.documents import (
    _write_status,
    answer_question,
    process_document,
    read_status,
)
from backend.services.citation_network import (
    get_document_citation_network,
    sync_document_citations,
)

logger = logging.getLogger(__name__)
DOCUMENT_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")

password_hasher = PasswordHash.recommended()
mongo_client = AsyncIOMotorClient(MONGO_URI)
mongo_db = mongo_client[MONGO_DB_NAME]
users_collection = mongo_db["users"]
documents_collection = mongo_db["documents"]
chunks_collection = mongo_db["chunks"]
elements_collection = mongo_db["elements"]
citation_graph_collection = mongo_db["citation_graph"]
questions_collection = mongo_db["questions"]
redis_client = redis.Redis(
    host=REDIS_HOST,
    port=REDIS_PORT,
    decode_responses=True,
    username=REDIS_USERNAME,
    password=REDIS_PASSWORD or None,
)
bearer_scheme = HTTPBearer(auto_error=False)
_indexes_ready = False
_indexes_lock = asyncio.Lock()

app = FastAPI(
    title="PaperMind API",
    description="Upload research papers, index them, and ask questions.",
    version="1.0.0",
)
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
FRONTEND_DIST_DIR = FRONTEND_DIR / "dist"
FRONTEND_ASSETS_DIR = FRONTEND_DIST_DIR / "assets"
if FRONTEND_ASSETS_DIR.is_dir():
    app.mount(
        "/assets",
        StaticFiles(directory=FRONTEND_ASSETS_DIR),
        name="frontend-assets",
    )


@app.get("/", include_in_schema=False)
def frontend():
    built_index = FRONTEND_DIST_DIR / "index.html"
    if built_index.is_file():
        return FileResponse(built_index)
    return HTMLResponse(
        "<h1>PaperMind frontend is not built</h1>"
        "<p>From frontend, run <code>npm install</code> and "
        "<code>npm run build</code>, then restart the backend.</p>",
        status_code=503,
    )


class QuestionRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    k: int = Field(default=5, ge=1, le=20)
    mode: Literal["dense", "bm25", "hybrid"] = "hybrid"
    include_references: bool = False


class SignUpRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    id: str
    full_name: str
    email: str
    role: Literal["user", "admin"] = "user"
    is_active: bool = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


def _hash_password(password: str) -> str:
    return password_hasher.hash(password)


def _verify_password(password: str, hashed_password: str) -> bool:
    return password_hasher.verify(password, hashed_password)


def _revoked_token_key(token: str) -> str:
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    return f"papermind:revoked-token:{token_hash}"


def _create_access_token(user_id: str) -> str:
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=JWT_EXPIRE_MINUTES)
    return jwt.encode(
        {"sub": user_id, "exp": expires_at},
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )


def _serialize_user(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(user["_id"]),
        "full_name": user["full_name"],
        "email": user["email"],
        "role": user.get("role", "user"),
        "is_active": user.get("is_active", True),
    }


async def _ensure_indexes() -> None:
    global _indexes_ready
    if _indexes_ready:
        return
    async with _indexes_lock:
        if _indexes_ready:
            return
        await users_collection.create_index("email", unique=True)
        await documents_collection.create_index(
            [("owner_id", ASCENDING), ("created_at", DESCENDING)]
        )
        await chunks_collection.create_index(
            [("document_id", ASCENDING), ("ordinal", ASCENDING)]
        )
        await chunks_collection.create_index(
            [("document_id", ASCENDING), ("chunk_id", ASCENDING)],
            unique=True,
        )
        await elements_collection.create_index(
            [("document_id", ASCENDING), ("ordinal", ASCENDING)]
        )
        await citation_graph_collection.create_index(
            [
                ("document_id", ASCENDING),
                ("record_type", ASCENDING),
                ("ordinal", ASCENDING),
            ]
        )
        await questions_collection.create_index(
            [("owner_id", ASCENDING), ("created_at", DESCENDING)]
        )
        await questions_collection.create_index(
            [("document_id", ASCENDING), ("created_at", DESCENDING)]
        )
        _indexes_ready = True


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Bearer token required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = jwt.decode(
            credentials.credentials,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
        )
        subject = payload.get("sub")
        if not isinstance(subject, str) or not subject:
            raise jwt.InvalidTokenError("Token subject is missing.")
    except jwt.InvalidTokenError as error:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error

    try:
        is_revoked = await run_in_threadpool(
            redis_client.exists,
            _revoked_token_key(credentials.credentials),
        )
    except RedisError as error:
        logger.exception("Could not check access-token revocation")
        raise HTTPException(
            status_code=503,
            detail="Authentication service is unavailable.",
        ) from error
    if is_revoked:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        await _ensure_indexes()
        try:
            user_query = {"_id": ObjectId(subject)}
        except InvalidId:
            # Accept tokens issued before document routes required authentication.
            user_query = {"email": subject.lower()}
        user = await users_collection.find_one(user_query)
    except PyMongoError as error:
        logger.exception("Could not load authenticated user")
        raise HTTPException(
            status_code=503,
            detail="Authentication service is unavailable.",
        ) from error

    if user is None or not user.get("is_active", True):
        raise HTTPException(
            status_code=401,
            detail="Invalid or inactive account.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user








def _serialize_document(document: dict[str, Any]) -> dict[str, Any]:
    public_fields = (
        "filename",
        "status",
        "has_structured_content",
        "error",
        "title",
        "page_count",
        "element_count",
        "chunk_count",
        "chunk_types",
        "citation_graph_stats",
        "citation_node_count",
        "citation_edge_count",
        "citation_network_status",
        "citation_network_error",
    )
    return {
        "document_id": document["_id"],
        **{
            field: document[field]
            for field in public_fields
            if field in document
        },
    }


async def _get_owned_document(
    document_id: str,
    user: dict[str, Any],
) -> dict[str, Any]:
    if not DOCUMENT_ID_PATTERN.fullmatch(document_id):
        raise HTTPException(status_code=404, detail="Document not found.")
    try:
        await _ensure_indexes()
        document = await documents_collection.find_one(
            {"_id": document_id, "owner_id": user["_id"]}
        )
    except PyMongoError as error:
        logger.exception("Could not load document %s", document_id)
        raise HTTPException(
            status_code=503,
            detail="Document storage is unavailable.",
        ) from error
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return document


async def _process_document_and_store(
    document_id: str,
    document_dir: Path,
    owner_id: ObjectId,
) -> None:
    document_filter = {"_id": document_id, "owner_id": owner_id}
    await documents_collection.update_one(
        document_filter,
        {"$set": {"status": "processing", "updated_at": datetime.now(timezone.utc)}},
    )
    try:
        await run_in_threadpool(process_document, document_id, document_dir)
        status = await run_in_threadpool(read_status, document_dir)
        if status["status"] == "ready":
            content = json.loads(
                (document_dir / "chunks.json").read_text(encoding="utf-8")
            )
            normalized = json.loads(
                (document_dir / "normalized_document.json").read_text(
                    encoding="utf-8"
                )
            )
            graph = json.loads(
                (document_dir / "citation_graph.json").read_text(
                    encoding="utf-8"
                )
            )
            chunks = [
                {
                    **chunk,
                    "owner_id": owner_id,
                    "ordinal": ordinal,
                }
                for ordinal, chunk in enumerate(content["chunks"])
            ]
            elements = [
                {
                    "document_id": document_id,
                    "owner_id": owner_id,
                    "ordinal": ordinal,
                    "element": element,
                }
                for ordinal, element in enumerate(normalized["elements"])
            ]
            graph_records = [
                {
                    "document_id": document_id,
                    "owner_id": owner_id,
                    "record_type": record_type,
                    "ordinal": ordinal,
                    "record": record,
                }
                for record_type, records in (
                    ("node", graph["nodes"]),
                    ("edge", graph["edges"]),
                )
                for ordinal, record in enumerate(records)
            ]
            await chunks_collection.delete_many({"document_id": document_id})
            await elements_collection.delete_many({"document_id": document_id})
            await citation_graph_collection.delete_many(
                {"document_id": document_id}
            )
            if chunks:
                await chunks_collection.insert_many(chunks)
            if elements:
                await elements_collection.insert_many(elements)
            if graph_records:
                await citation_graph_collection.insert_many(graph_records)
            citation_status = {"status": "disabled", "reference_count": 0}
            try:
                citation_status = await sync_document_citations(
                    str(owner_id), document_id,
                    status.get("title") or document_id,
                    normalized.get("elements", []),
                )
            except Exception as graph_error:
                # The optional graph database must not break document indexing.
                logger.exception(
                    "Could not update paper citation network for %s", document_id
                )
                citation_status = {
                    "status": "unavailable",
                    "error": str(graph_error)[:500],
                    "reference_count": 0,
                }
            status_fields = {
                key: value
                for key, value in status.items()
                if key
                in {
                    "status",
                    "error",
                    "title",
                    "page_count",
                    "element_count",
                    "chunk_count",
                    "chunk_types",
                    "citation_graph_stats",
                    "citation_node_count",
                    "citation_edge_count",
                }
            }
            status_fields["citation_network_status"] = citation_status["status"]
            status_fields["citation_network_error"] = citation_status.get("error")
        else:
            status_fields = {
                "status": "failed",
                "error": status.get("error") or "Document processing failed.",
            }
        await documents_collection.update_one(
            document_filter,
            {
                "$set": {
                    **status_fields,
                    "updated_at": datetime.now(timezone.utc),
                }
            },
        )
    except Exception as error:
        logger.exception("Could not persist processed document %s", document_id)
        await chunks_collection.delete_many({"document_id": document_id})
        await elements_collection.delete_many({"document_id": document_id})
        await citation_graph_collection.delete_many({"document_id": document_id})
        await documents_collection.update_one(
            document_filter,
            {
                "$set": {
                    "status": "failed",
                    "error": str(error),
                    "updated_at": datetime.now(timezone.utc),
                }
            },
        )


async def _save_upload(upload: UploadFile, destination: Path) -> int:
    size = 0
    with destination.open("wb") as output:
        while content := await upload.read(1024 * 1024):
            size += len(content)
            if size > MAX_UPLOAD_BYTES:
                destination.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=413,
                    detail=(
                        f"File exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} "
                        "MB upload limit."
                    ),
                )
            output.write(content)
    return size


# Route handlers live in focused modules under backend/routers.
from backend.routers.auth import create_router as create_auth_router
from backend.routers.citations import create_router as create_citations_router
from backend.routers.documents import create_router as create_documents_router
from backend.routers.rag import create_router as create_rag_router
from backend.routers.system import create_router as create_system_router

_route_context = sys.modules[__name__]
for _router in (
    create_auth_router(_route_context),
    create_documents_router(_route_context),
    create_rag_router(_route_context),
    create_citations_router(_route_context),
    create_system_router(_route_context),
):
    app.include_router(_router)


@app.get("/{frontend_path:path}", include_in_schema=False)
def frontend_route(frontend_path: str):
    """Serve the React app for browser routes such as /login on refresh."""
    built_index = FRONTEND_DIST_DIR / "index.html"
    if built_index.is_file():
        return FileResponse(built_index)
    raise HTTPException(status_code=404, detail="Not found")
