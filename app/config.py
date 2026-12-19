"""Settings in one place. Override any of them with environment variables."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DB_PATH = os.getenv("DATABASE_PATH", str(ROOT / "data" / "app.db"))
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(ROOT / "data" / "uploads")))
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "10"))

# Hosted demo: sample data only, no uploads, no local-AI features. Set PM_DEMO_MODE=1 to switch it on.
DEMO_MODE = os.getenv("PM_DEMO_MODE", "") == "1"

# ---- AI settings ----
CHAT_MODEL = os.getenv("CHAT_MODEL", "qwen3:4b")
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

# ---- Search settings ----
CHROMA_DIR = os.getenv("CHROMA_DIR", str(ROOT / "data" / "chroma"))
CHUNK_CHARS = int(os.getenv("CHUNK_CHARS", "500"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "100"))
TOP_K = int(os.getenv("TOP_K", "6"))
