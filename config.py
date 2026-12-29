import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def load_env():
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.lstrip().startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))

load_env()
DB_PATH = Path(os.getenv("PLANTLOG_DB", str(ROOT / "runtime" / "plantlog.db")))
MAX_BYTES = 12 * 1024 * 1024
MAX_ROWS = 20000
MAX_CHUNKS = 2500
