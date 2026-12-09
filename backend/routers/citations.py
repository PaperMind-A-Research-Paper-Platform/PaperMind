"""Citation-network and chunk citation-graph endpoints."""

import json
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pymongo import ASCENDING
from pymongo.errors import PyMongoError
from starlette.concurrency import run_in_threadpool


logger = logging.getLogger(__name__)


def create_router(ctx: Any) -> APIRouter:
    router = APIRouter(tags=["Citations"])

    @router.get("/documents/{document_id}/citation-network")
    async def document_citation_network(
        document_id: str,
        user: dict[str, Any] = Depends(ctx.get_current_user),
    ) -> dict:
        document = await ctx._get_owned_document(document_id, user)
        if document.get("status") != "ready":
            raise HTTPException(
                status_code=409,
                detail=f"Document is {document.get('status')}; wait until it is ready.",
            )
        try:
            return await ctx.get_document_citation_network(
                str(user["_id"]), document_id
            )
        except Exception as error:
            logger.exception("Could not load citation network for document %s", document_id)
            raise HTTPException(
                status_code=503,
                detail="Citation network is unavailable. Check the Neo4j connection.",
            ) from error

    @router.post("/documents/{document_id}/citation-network/rebuild")
    async def rebuild_document_citation_network(
        document_id: str,
        user: dict[str, Any] = Depends(ctx.get_current_user),
    ) -> dict:
        document = await ctx._get_owned_document(document_id, user)
        if document.get("status") != "ready":
            raise HTTPException(
                status_code=409,
                detail=f"Document is {document.get('status')}; wait until it is ready.",
            )
        try:
            normalized_path = ctx.DATA_DIR / document_id / "normalized_document.json"
            normalized = await run_in_threadpool(
                lambda: json.loads(normalized_path.read_text(encoding="utf-8"))
            )
            result = await ctx.sync_document_citations(
                str(user["_id"]),
                document_id,
                document.get("title") or document_id,
                normalized.get("elements", []),
            )
            return {
                **result,
                "document_id": document_id,
                "processed": int(result["status"] == "ready"),
            }
        except Exception as error:
            logger.exception("Could not rebuild citation network for document %s", document_id)
            raise HTTPException(
                status_code=503,
                detail="Citation network is unavailable. Check the Neo4j connection.",
            ) from error

    @router.get("/documents/{document_id}/citation-graph")
    async def get_document_citation_graph(
        document_id: str,
        user: dict[str, Any] = Depends(ctx.get_current_user),
    ) -> dict:
        document = await ctx._get_owned_document(document_id, user)
        if document["status"] != "ready":
            raise HTTPException(
                status_code=409,
                detail=f"Document is {document['status']}; wait until it is ready.",
            )
        try:
            records = await ctx.citation_graph_collection.find(
                {"document_id": document_id, "owner_id": user["_id"]},
                {"_id": 0, "owner_id": 0, "ordinal": 0},
            ).sort("ordinal", ASCENDING).to_list(
                length=(document.get("citation_node_count", 0)
                        + document.get("citation_edge_count", 0))
            )
        except PyMongoError as error:
            logger.exception("Could not load citation graph for %s", document_id)
            raise HTTPException(
                status_code=503, detail="Citation graph storage is unavailable."
            ) from error
        return {
            "document_id": document_id,
            "stats": document.get("citation_graph_stats", {}),
            "nodes": [item["record"] for item in records
                      if item["record_type"] == "node"],
            "edges": [item["record"] for item in records
                      if item["record_type"] == "edge"],
        }

    return router
