"""Question answering and RAG chat-history endpoints."""

import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pymongo import DESCENDING
from pymongo.errors import PyMongoError
from starlette.concurrency import run_in_threadpool


logger = logging.getLogger(__name__)


def create_router(ctx: Any) -> APIRouter:
    router = APIRouter(tags=["RAG questions"])

    @router.post("/documents/{document_id}/questions")
    async def ask_document(
        document_id: str,
        request: ctx.QuestionRequest,
        user: dict[str, Any] = Depends(ctx.get_current_user),
    ) -> dict:
        document = await ctx._get_owned_document(document_id, user)
        if document["status"] != "ready":
            raise HTTPException(
                status_code=409,
                detail=f"Document is {document['status']}; wait until it is ready.",
            )
        document_dir = ctx.DATA_DIR / document_id
        if not (document_dir / "index" / "chunks.json").is_file():
            logger.error(
                "Document %s is marked ready but its local search index is missing",
                document_id,
            )
            raise HTTPException(
                status_code=409,
                detail=(
                    "This document's local search index is missing. "
                    "Re-upload and process the PDF before asking questions."
                ),
            )
        try:
            response = await run_in_threadpool(
                ctx.answer_question,
                document_id,
                document_dir,
                request.question,
                request.k,
                request.mode,
                request.include_references,
            )
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

        try:
            now = datetime.now(timezone.utc)
            await ctx.questions_collection.insert_one(
                {
                    "document_id": document_id,
                    "owner_id": user["_id"],
                    "question": response["question"],
                    "answer": response["answer"],
                    "answer_mode": response["answer_mode"],
                    "sources": response["sources"],
                    "retrieval": {
                        "k": request.k,
                        "mode": request.mode,
                        "include_references": request.include_references,
                    },
                    "created_at": now,
                }
            )
            await ctx.documents_collection.update_one(
                {"_id": document_id, "owner_id": user["_id"]},
                {"$set": {"updated_at": now}},
            )
        except PyMongoError as error:
            logger.exception("Could not save question history for %s", document_id)
            raise HTTPException(
                status_code=503, detail="Question history storage is unavailable."
            ) from error
        return response

    @router.get("/documents/{document_id}/questions")
    async def get_document_question_history(
        document_id: str,
        limit: int = 50,
        user: dict[str, Any] = Depends(ctx.get_current_user),
    ) -> dict:
        if not 1 <= limit <= 100:
            raise HTTPException(status_code=422, detail="limit must be between 1 and 100.")
        document = await ctx._get_owned_document(document_id, user)
        if document["status"] != "ready":
            raise HTTPException(
                status_code=409,
                detail=f"Document is {document['status']}; wait until it is ready.",
            )
        try:
            cursor = (
                ctx.questions_collection.find(
                    {"document_id": document_id, "owner_id": user["_id"]},
                    {"_id": 0, "owner_id": 0, "document_id": 0},
                )
                .sort("created_at", DESCENDING)
                .limit(limit)
            )
            history = await cursor.to_list(length=limit)
        except PyMongoError as error:
            logger.exception("Could not load question history for %s", document_id)
            raise HTTPException(
                status_code=503, detail="Question history storage is unavailable."
            ) from error
        history.reverse()
        return {"document_id": document_id, "history": history}

    return router
