import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# Project root directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Core App Configurations
API_KEY = os.getenv("API_KEY", "mcp_workspace_dev_api_key_2026")
USE_SQLITE = os.getenv("USE_SQLITE", "True").lower() == "true"
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./database.db")

# Agent Models
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

# Workspace sandboxed filesystem paths
WORKSPACE_DIR = (BASE_DIR / "workspace").resolve()
WORKSPACE_REPORTS_DIR = (WORKSPACE_DIR / "reports").resolve()

def ensure_workspace_dirs():
    """Create workspace directories if they don't exist. Called at app startup, not at import time."""
    WORKSPACE_REPORTS_DIR.mkdir(parents=True, exist_ok=True)
