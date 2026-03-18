import atexit
import os
import tempfile
from pathlib import Path
from uuid import uuid4


DB_DIR = Path(tempfile.gettempdir()) / "itam-pytest"
DB_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DB_DIR / f"test_suite_{os.getpid()}_{uuid4().hex}.db"


def _cleanup_test_db():
    if DB_PATH.exists():
        DB_PATH.unlink()


atexit.register(_cleanup_test_db)

os.environ["DATABASE_URL"] = f"sqlite:///{DB_PATH}"
os.environ["APP_ENV"] = "test"
os.environ["AUTH_USERNAME"] = "admin"
os.environ["AUTH_PASSWORD"] = "admin1234!"
os.environ["AUTH_SECRET_KEY"] = "test-secret-key-for-local-tests-only-123456"
