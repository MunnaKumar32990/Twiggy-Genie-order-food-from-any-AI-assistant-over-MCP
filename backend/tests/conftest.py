"""Never seed or write to the configured application database during pytest."""
import os
import tempfile
from pathlib import Path

_db = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["DATABASE_URL"] = "sqlite:///" + (Path(_db.name) / "suite.db").as_posix()
os.environ["LLM_PROVIDER"] = "deterministic"
