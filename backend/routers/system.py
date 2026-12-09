"""Health and service status endpoints."""

from typing import Any

from fastapi import APIRouter


def create_router(ctx: Any) -> APIRouter:
    router = APIRouter(tags=["System"])

    @router.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    return router
