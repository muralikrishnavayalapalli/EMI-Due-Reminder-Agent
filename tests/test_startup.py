from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect

import app.main as main


def test_startup_creates_the_tables(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'new.db'}")
    monkeypatch.setattr(main, "engine", engine)
    with TestClient(main.app):
        assert set(inspect(engine).get_table_names()) == {"customers", "call_sessions", "call_events"}


def test_every_static_page_uses_routes_that_exist():
    for page in Path("static").glob("*.html"):
        assert "/ws/" not in page.read_text(encoding="utf-8"), page.name
