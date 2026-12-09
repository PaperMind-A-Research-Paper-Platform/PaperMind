"""Document upload, inspection, and asset endpoints."""

import json
import logging
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from bson import ObjectId
from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse, FileResponse
from pymongo import ASCENDING, DESCENDING
from pymongo.errors import PyMongoError


logger = logging.getLogger(__name__)


def create_router(ctx: Any) -> APIRouter:
    router = APIRouter(tags=["Documents"])

    @router.get("/conversations")
    async def list_conversations(
        limit: int = 100,
        user: dict[str, Any] = Depends(ctx.get_current_user),
    ) -> dict:
        if not 1 <= limit <= 100:
            raise HTTPException(status_code=422, detail="limit must be between 1 and 100.")
        try:
            cursor = (
                ctx.documents_collection.find(
                    {"owner_id": user["_id"]},
                    {
                        "_id": 1,
                        "filename": 1,
                        "title": 1,
                        "status": 1,
                        "error": 1,
                        "created_at": 1,
                        "updated_at": 1,
                    },
                )
                .sort("updated_at", DESCENDING)
                .limit(limit)
            )
            documents = await cursor.to_list(length=limit)
            conversations = []
            for document in documents:
                latest_cursor = (
                    ctx.questions_collection.find(
                        {"document_id": document["_id"], "owner_id": user["_id"]},
                        {"_id": 0, "question": 1, "created_at": 1},
                    )
                    .sort("created_at", DESCENDING)
                    .limit(1)
                )
                latest = await latest_cursor.to_list(length=1)
                conversations.append(
                    {
                        "document_id": document["_id"],
                        "filename": document.get("filename"),
                        "title": document.get("title"),
                        "status": document.get("status"),
                        "error": document.get("error"),
                        "created_at": document.get("created_at"),
                        "last_question": latest[0].get("question") if latest else None,
                    }
                )
        except PyMongoError as error:
            logger.exception("Could not list conversations for user %s", user["_id"])
            raise HTTPException(
                status_code=503, detail="Conversation storage is unavailable."
            ) from error
        return {"conversations": conversations}

    @router.post("/documents", status_code=202)
    async def upload_document(
        background_tasks: BackgroundTasks,
        file: UploadFile = File(...),
        structured_content: UploadFile | None = File(default=None),
        user: dict[str, Any] = Depends(ctx.get_current_user),
    ) -> JSONResponse:
        filename = Path(file.filename or "").name
        if not filename.lower().endswith(".pdf"):
            raise HTTPException(status_code=415, detail="Upload a .pdf file.")

        ctx.DATA_DIR.mkdir(parents=True, exist_ok=True)
        document_id = uuid.uuid4().hex
        document_dir = ctx.DATA_DIR / document_id
        document_dir.mkdir()

        try:
            await ctx._ensure_indexes()
            pdf_path = document_dir / "original.pdf"
            await ctx._save_upload(file, pdf_path)
            with pdf_path.open("rb") as pdf:
                if pdf.read(5) != b"%PDF-":
                    raise HTTPException(
                        status_code=415, detail="The uploaded file is not a valid PDF."
                    )

            has_structured_content = structured_content is not None
            if structured_content is not None:
                json_path = document_dir / "structured_content.json"
                await ctx._save_upload(structured_content, json_path)
                try:
                    content = json_path.read_text(encoding="utf-8")
                    if not isinstance(json.loads(content), dict):
                        raise ValueError("Expected a JSON object.")
                except (UnicodeDecodeError, ValueError) as error:
                    raise HTTPException(
                        status_code=415,
                        detail=f"MinerU structured_content must be a JSON object: {error}",
                    ) from error

            status = {
                "document_id": document_id,
                "filename": filename,
                "status": "uploaded",
                "has_structured_content": has_structured_content,
                "error": None,
            }
            ctx._write_status(document_dir, status)
            now = datetime.now(timezone.utc)
            await ctx.documents_collection.insert_one(
                {
                    "_id": document_id,
                    "owner_id": user["_id"],
                    "filename": filename,
                    "file_path": str(pdf_path.resolve()),
                    "structured_content_path": (
                        str((document_dir / "structured_content.json").resolve())
                        if has_structured_content
                        else None
                    ),
                    "has_structured_content": has_structured_content,
                    "status": "uploaded",
                    "error": None,
                    "created_at": now,
                    "updated_at": now,
                }
            )
            background_tasks.add_task(
                ctx._process_document_and_store,
                document_id,
                document_dir,
                user["_id"],
            )
            return JSONResponse(
                status_code=202,
                content={
                    "document_id": document_id,
                    "status": "processing",
                    "status_url": f"/documents/{document_id}",
                },
            )
        except HTTPException:
            shutil.rmtree(document_dir, ignore_errors=True)
            raise
        except PyMongoError as error:
            shutil.rmtree(document_dir, ignore_errors=True)
            logger.exception("Could not save document metadata")
            raise HTTPException(
                status_code=503, detail="Document storage is unavailable."
            ) from error
        except OSError as error:
            shutil.rmtree(document_dir, ignore_errors=True)
            logger.exception("Could not store uploaded document")
            raise HTTPException(
                status_code=500, detail="Could not store uploaded document."
            ) from error
        finally:
            await file.close()
            if structured_content is not None:
                await structured_content.close()

    @router.get("/documents/{document_id}")
    async def get_document_status(
        document_id: str,
        user: dict[str, Any] = Depends(ctx.get_current_user),
    ) -> dict:
        document = await ctx._get_owned_document(document_id, user)
        return ctx._serialize_document(document)

    @router.get("/documents/{document_id}/chunks")
    async def get_document_chunks(
        document_id: str,
        offset: int = 0,
        limit: int = 100,
        user: dict[str, Any] = Depends(ctx.get_current_user),
    ) -> dict:
        if offset < 0 or not 1 <= limit <= 500:
            raise HTTPException(
                status_code=422,
                detail="offset must be non-negative and limit must be between 1 and 500.",
            )
        document = await ctx._get_owned_document(document_id, user)
        if document["status"] != "ready":
            raise HTTPException(
                status_code=409,
                detail=f"Document is {document['status']}; wait until it is ready.",
            )
        try:
            cursor = (
                ctx.chunks_collection.find(
                    {"document_id": document_id, "owner_id": user["_id"]},
                    {"_id": 0, "owner_id": 0, "ordinal": 0},
                )
                .sort("ordinal", ASCENDING)
                .skip(offset)
                .limit(limit)
            )
            chunks = await cursor.to_list(length=limit)
        except PyMongoError as error:
            logger.exception("Could not load chunks for %s", document_id)
            raise HTTPException(
                status_code=503, detail="Chunk storage is unavailable."
            ) from error
        return {
            "document_id": document_id,
            "total": document.get("chunk_count", 0),
            "offset": offset,
            "limit": limit,
            "chunks": chunks,
        }

    @router.get("/documents/{document_id}/elements")
    async def get_document_elements(
        document_id: str,
        offset: int = 0,
        limit: int = 100,
        user: dict[str, Any] = Depends(ctx.get_current_user),
    ) -> dict:
        if offset < 0 or not 1 <= limit <= 500:
            raise HTTPException(
                status_code=422,
                detail="offset must be non-negative and limit must be between 1 and 500.",
            )
        document = await ctx._get_owned_document(document_id, user)
        if document["status"] != "ready":
            raise HTTPException(
                status_code=409,
                detail=f"Document is {document['status']}; wait until it is ready.",
            )
        try:
            cursor = (
                ctx.elements_collection.find(
                    {"document_id": document_id, "owner_id": user["_id"]},
                    {"_id": 0, "owner_id": 0, "ordinal": 0},
                )
                .sort("ordinal", ASCENDING)
                .skip(offset)
                .limit(limit)
            )
            elements = await cursor.to_list(length=limit)
        except PyMongoError as error:
            logger.exception("Could not load elements for %s", document_id)
            raise HTTPException(
                status_code=503, detail="Document element storage is unavailable."
            ) from error
        return {
            "document_id": document_id,
            "total": document.get("element_count", 0),
            "offset": offset,
            "limit": limit,
            "elements": [item["element"] for item in elements],
        }

    @router.get("/documents/{document_id}/assets/{asset_path:path}")
    async def get_document_asset(
        document_id: str,
        asset_path: str,
        user: dict[str, Any] = Depends(ctx.get_current_user),
    ) -> FileResponse:
        document = await ctx._get_owned_document(document_id, user)
        if document["status"] != "ready":
            raise HTTPException(
                status_code=409,
                detail=f"Document is {document['status']}; wait until it is ready.",
            )
        document_root = (ctx.DATA_DIR / document_id).resolve()
        try:
            asset = (document_root / asset_path).resolve(strict=True)
            asset.relative_to(document_root)
        except (OSError, ValueError) as error:
            raise HTTPException(status_code=404, detail="Asset not found.") from error
        if not asset.is_file():
            raise HTTPException(status_code=404, detail="Asset not found.")
        return FileResponse(asset)

    return router
