from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def resolve_project_path(path: str) -> Path:
    """Resolve a workspace-relative path against the project root."""
    configured = Path(path)
    if configured.is_absolute():
        return configured
    return PROJECT_ROOT / configured

