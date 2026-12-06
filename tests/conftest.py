import os

import pytest

import database.db as db

# Tests get their own key, so they never depend on a developer's .env.
os.environ.setdefault("SECRET_KEY", "test-secret-key")


@pytest.fixture
def app(tmp_path, monkeypatch):
    # Patch before importing app: app.py runs init_db()/seed_db() at import time.
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    from app import app as flask_app

    # Module stays cached across tests, so re-init the fresh tmp DB each time.
    db.init_db()
    db.seed_db()
    flask_app.config.update(TESTING=True)
    yield flask_app
