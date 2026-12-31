import os
import sys
import tempfile

ROOT = os.path.join(os.path.dirname(__file__), "..", "..", "backend")
sys.path.insert(0, ROOT)
# Tests use an isolated SQLite file unless TEST_DATABASE_URL points at a real database (e.g. PostgreSQL).
_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_tmp}/test.db")
os.environ["DEMO_MODE"] = "true"
os.environ["ML_MODEL_PATH"] = ""

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient
    from app.db.session import Base, engine
    import app.models  # noqa: F401
    from app.main import app

    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c
