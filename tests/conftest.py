import pytest

import database.db


@pytest.fixture
def app(tmp_path, monkeypatch):
    """The Flask app on a throwaway database."""
    monkeypatch.setattr(database.db, "DB_PATH", tmp_path / "test.db")

    # Imported only now: importing the app creates and seeds the database.
    from app import app as flask_app

    database.db.init_db()
    database.db.seed_db()
    monkeypatch.setitem(flask_app.config, "TESTING", True)
    return flask_app
