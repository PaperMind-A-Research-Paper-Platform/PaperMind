import os
from pathlib import Path

from backend.pipeline.rag.env import load_env

load_env()

PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = Path(
    os.environ.get("PAPERMIND_DATA_DIR", PROJECT_ROOT / "data")
).resolve()

MAX_UPLOAD_BYTES = int(os.environ.get("PAPERMIND_MAX_UPLOAD_MB", "50")) * 1024 * 1024
MINERU_COMMAND = os.environ.get("MINERU_COMMAND", "").strip()
MINERU_TIMEOUT_SECONDS = int(os.environ.get("MINERU_TIMEOUT_SECONDS", "900"))

MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB_NAME = os.environ.get("MONGO_DB_NAME", "paper_mind")
REDIS_HOST = os.environ.get("REDIS_HOST", "")
REDIS_PASSWORD = os.environ.get("REDIS_PASSWORD", "")
REDIS_PORT = int(os.environ.get("REDIS_PORT", "14426"))
REDIS_USERNAME = os.environ.get("REDIS_USERNAME", "default")
JWT_SECRET = os.environ.get("JWT_SECRET", "change-me-in-production")
JWT_ALGORITHM = os.environ.get("JWT_ALGORITHM", "HS256")
JWT_EXPIRE_MINUTES = int(os.environ.get("JWT_EXPIRE_MINUTES", "1440"))

NEO4J_URI = os.environ.get("NEO4J_URI", "").strip()
NEO4J_USERNAME = os.environ.get("NEO4J_USERNAME", "neo4j")
NEO4J_PASSWORD = os.environ.get("NEO4J_PASSWORD", "")
NEO4J_DATABASE = os.environ.get("NEO4J_DATABASE", "neo4j")
