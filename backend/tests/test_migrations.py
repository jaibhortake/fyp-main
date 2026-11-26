"""Migrations must work on a fresh DB *and* on a pre-Alembic v1.0 DB with data."""
import sqlite3

from sqlalchemy import create_engine, inspect

from app import migrate


def _run_against(monkeypatch, db_path):
    engine = create_engine(f"sqlite:///{db_path}")
    monkeypatch.setattr(migrate, "engine", engine)
    migrate.run_migrations()
    return engine


def test_fresh_database_gets_all_tables(tmp_path, monkeypatch):
    engine = _run_against(monkeypatch, tmp_path / "fresh.db")
    insp = inspect(engine)
    assert {"users", "flights", "batteries", "alembic_version"} <= set(insp.get_table_names())
    assert "notes" in {c["name"] for c in insp.get_columns("batteries")}


def test_legacy_database_is_stamped_and_upgraded_keeping_data(tmp_path, monkeypatch):
    db = tmp_path / "legacy.db"
    # Schema exactly as v1.0's create_all made it (no batteries.notes, no alembic_version).
    con = sqlite3.connect(db)
    con.executescript("""
        CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR NOT NULL, username VARCHAR NOT NULL,
                            hashed_pw VARCHAR NOT NULL, is_active BOOLEAN, created_at DATETIME);
        CREATE TABLE flights (id INTEGER PRIMARY KEY, owner_id INTEGER NOT NULL REFERENCES users(id),
                              mission_id VARCHAR, notes TEXT);
        CREATE TABLE batteries (id INTEGER PRIMARY KEY, owner_id INTEGER NOT NULL REFERENCES users(id),
                                serial VARCHAR, label VARCHAR, capacity_mah INTEGER, cycle_count INTEGER,
                                health_pct FLOAT, created_at DATETIME);
        INSERT INTO users VALUES (1, 'a@b.c', 'pilot', 'x', 1, NULL);
        INSERT INTO flights VALUES (1, 1, 'MSN-1', 'keep me');
        INSERT INTO batteries VALUES (1, 1, 'S1', 'L', 0, 0, 100, NULL);
    """)
    con.commit()
    con.close()

    engine = _run_against(monkeypatch, db)
    assert "notes" in {c["name"] for c in inspect(engine).get_columns("batteries")}
    with engine.connect() as c:
        assert c.exec_driver_sql("SELECT notes FROM flights").scalar() == "keep me"
        assert c.exec_driver_sql("SELECT serial FROM batteries").scalar() == "S1"
        assert c.exec_driver_sql("SELECT version_num FROM alembic_version").scalar() == "0002_battery_notes"

    migrate.run_migrations()  # idempotent on an up-to-date DB
