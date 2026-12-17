import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Before anything is imported or collected: code that runs at import time, and worker threads that outlive their test
# (after the per-test DATA_DIR has been undone), must still land in a temporary directory, never in the real data/.
REAL_DATA = Path(__file__).resolve().parents[2] / "data"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="ppt-agent-tests-")


def _snapshot() -> dict:
    return {p.name: p.stat().st_mtime_ns for p in REAL_DATA.glob("*") if p.is_file()} if REAL_DATA.exists() else {}


@pytest.fixture(scope="session", autouse=True)
def real_data_untouched():
    """Fails the run if any test created or modified a file directly under the real data/ (app.db, *.jsonl, ...)."""
    before = _snapshot()
    yield
    after = _snapshot()
    changed = sorted(k for k in after.keys() | before.keys() if before.get(k) != after.get(k) and not k.endswith(("-shm", "-wal")))
    assert not changed, f"tests touched the real data/: {changed} (or another process wrote there meanwhile, e.g. a backend that is running on data/)"


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path, monkeypatch):
    """Every test writes to a temporary data directory (never data/: search_calls.jsonl, image_calls.jsonl, ...)."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    from app.config import get_settings
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    from app.config import get_settings
    get_settings.cache_clear()
    from app import db
    db.init_db()
    from app.main import create_app
    with TestClient(create_app()) as c:
        yield c
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def offline_template_check(monkeypatch, request):
    """The template check never calls the real model in tests (tests that need a choice patch model_chooser themselves);
    live tests (-m live) keep the real one."""
    from app.layout import tplcheck
    if request.node.get_closest_marker("live"):
        return

    def offline(*a, **k):
        raise RuntimeError("offline test")
    monkeypatch.setattr(tplcheck, "model_chooser", offline)
