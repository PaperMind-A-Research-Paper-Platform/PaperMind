"""Signup, login, and logout endpoints."""

import logging
import math
from datetime import datetime, timezone
from typing import Any

import jwt
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pymongo.errors import DuplicateKeyError, PyMongoError
from redis.exceptions import RedisError
from starlette.concurrency import run_in_threadpool


logger = logging.getLogger(__name__)


def create_router(ctx: Any) -> APIRouter:
    router = APIRouter(tags=["Authentication"])

    @router.post("/signup", status_code=201)
    async def signup(request: ctx.SignUpRequest) -> dict:
        email = request.email.lower().strip()
        try:
            await ctx._ensure_indexes()
            existing_user = await ctx.users_collection.find_one({"email": email})
            if existing_user is not None:
                raise HTTPException(status_code=400, detail="User already exists.")

            now = datetime.now(timezone.utc)
            user_data = {
                "full_name": request.full_name.strip(),
                "email": email,
                "password_hash": ctx._hash_password(request.password),
                "role": "user",
                "is_active": True,
                "created_at": now,
                "updated_at": now,
                "last_login_at": None,
            }
            result = await ctx.users_collection.insert_one(user_data)
            return {
                "message": "User registered successfully.",
                "user": ctx._serialize_user({**user_data, "_id": result.inserted_id}),
            }
        except HTTPException:
            raise
        except DuplicateKeyError as exc:
            raise HTTPException(status_code=400, detail="User already exists.") from exc
        except PyMongoError as exc:
            logger.exception("Could not create user")
            raise HTTPException(
                status_code=503,
                detail="Authentication service is unavailable.",
            ) from exc

    @router.post("/login")
    async def login(request: ctx.LoginRequest) -> dict:
        email = request.email.lower().strip()
        try:
            await ctx._ensure_indexes()
            user = await ctx.users_collection.find_one({"email": email})
            if user is None or not ctx._verify_password(
                request.password, user.get("password_hash", "")
            ):
                raise HTTPException(status_code=401, detail="Invalid email or password.")
            if not user.get("is_active", True):
                raise HTTPException(status_code=403, detail="Account is inactive.")

            now = datetime.now(timezone.utc)
            token = ctx._create_access_token(str(user["_id"]))
            await ctx.users_collection.update_one(
                {"_id": user["_id"]},
                {"$set": {"last_login_at": now, "updated_at": now}},
            )
            return {
                "access_token": token,
                "token_type": "bearer",
                "user": ctx._serialize_user(user),
            }
        except HTTPException:
            raise
        except PyMongoError as exc:
            logger.exception("Could not authenticate user")
            raise HTTPException(
                status_code=503,
                detail="Authentication service is unavailable.",
            ) from exc

    @router.post("/logout")
    async def logout(
        credentials: HTTPAuthorizationCredentials | None = Depends(ctx.bearer_scheme),
        _: dict[str, Any] = Depends(ctx.get_current_user),
    ) -> dict:
        if credentials is None:
            raise HTTPException(
                status_code=401,
                detail="Bearer token required.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        try:
            payload = jwt.decode(
                credentials.credentials,
                ctx.JWT_SECRET,
                algorithms=[ctx.JWT_ALGORITHM],
            )
            expires_at = datetime.fromtimestamp(payload["exp"], timezone.utc)
            ttl_seconds = max(
                1,
                math.ceil((expires_at - datetime.now(timezone.utc)).total_seconds()),
            )
            await run_in_threadpool(
                ctx.redis_client.set,
                ctx._revoked_token_key(credentials.credentials),
                "1",
                ex=ttl_seconds,
            )
        except jwt.InvalidTokenError as error:
            raise HTTPException(
                status_code=401,
                detail="Invalid or expired token.",
                headers={"WWW-Authenticate": "Bearer"},
            ) from error
        except RedisError as error:
            logger.exception("Could not revoke access token")
            raise HTTPException(
                status_code=503,
                detail="Authentication service is unavailable.",
            ) from error

        return {"message": "Logged out successfully."}

    return router
