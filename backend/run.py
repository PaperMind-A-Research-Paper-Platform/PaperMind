"""Run the PaperMind API from the backend project directory."""

import os
import sys
from pathlib import Path

import uvicorn


BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BACKEND_DIR.parent
sys.path.insert(0, str(PROJECT_DIR))

if __name__ == "__main__":
    os.chdir(PROJECT_DIR)
    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=True)
