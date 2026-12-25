"""Where the app keeps its files. The desktop app moves them out of the program folder."""
import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
_custom_dir = os.getenv("SCHEDULER_DATA_DIR")

DATA_DIR = Path(_custom_dir) if _custom_dir else BACKEND_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

ENV_FILE = DATA_DIR / ".env" if _custom_dir else BACKEND_DIR / ".env"
# How messages call that file
ENV_FILE_LABEL = str(ENV_FILE) if _custom_dir else "backend/.env"
