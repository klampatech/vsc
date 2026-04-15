"""
Virtual Software Company (VSC) Configuration

Loads environment variables from .env file using python-dotenv.
"""
from pathlib import Path
from dotenv import load_dotenv

# Load .env file from project root
_project_root = Path(__file__).parent
_env_file = _project_root / ".env"
load_dotenv(_env_file)

# MiniMax / MAF Configuration
OPENAI_API_KEY = "OPENAI_API_KEY"  # Will be loaded from env
ANTHROPIC_BASE_URL = "https://api.minimax.io/anthropic"
ANTHROPIC_API_KEY = "ANTHROPIC_API_KEY"
ANTHROPIC_CHAT_MODEL_ID = "MiniMax-M2.7"

# Workspace Configuration
WORKSPACE_DIR = Path(__file__).parent.absolute()

# VSC Internal Paths
VSC_ROOT = WORKSPACE_DIR / ".vsc"
CHECKPOINTS_DIR = VSC_ROOT / "checkpoints"
MEMORY_DIR = VSC_ROOT / "memory"
LOGS_DIR = VSC_ROOT / "logs"
REVIEWS_DIR = VSC_ROOT / "reviews"
HANDOFFS_DIR = VSC_ROOT / "handoffs"

# Source/Tests Paths
SRC_DIR = WORKSPACE_DIR / "src"
TESTS_DIR = WORKSPACE_DIR / "tests"
DOCS_DIR = WORKSPACE_DIR / "docs"
SPECS_DIR = WORKSPACE_DIR / "specs"
TOOLS_DIR = WORKSPACE_DIR / "tools"

# Phase State Machine
class PhaseState:
    IDLE = "IDLE"
    SPEC_IN_PROGRESS = "SPEC_IN_PROGRESS"
    SPEC_COMPLETE = "SPEC_COMPLETE"
    IMPLEMENTATION_IN_PROGRESS = "IMPLEMENTATION_IN_PROGRESS"
    CODE_COMPLETE = "CODE_COMPLETE"
    REVIEW_IN_PROGRESS = "REVIEW_IN_PROGRESS"
    REVIEW_APPROVED = "REVIEW_APPROVED"
    REVIEW_CHANGES_REQUESTED = "REVIEW_CHANGES_REQUESTED"
    REVIEW_REJECTED = "REVIEW_REJECTED"
    TEST_IN_PROGRESS = "TEST_IN_PROGRESS"
    TEST_COMPLETE = "TEST_COMPLETE"
    DELIVERY_COMPLETE = "DELIVERY_COMPLETE"
