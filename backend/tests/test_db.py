"""
Test 1: DB + checkpointer setup.
Run: python -m pytest tests/test_db.py -v
or:  python tests/test_db.py
"""
import sys
sys.path.insert(0, ".")

from db.connection import init_db, SessionLocal
from db.checkpointer import setup_checkpointer
from db.models import Agent, Memory, SpawnEvent
from sqlalchemy import text


def test_tables_exist():
    init_db()
    setup_checkpointer()

    db = SessionLocal()
    try:
        # All three tables must be queryable
        db.query(Agent).count()
        db.query(Memory).count()
        db.query(SpawnEvent).count()
        print("✓ agents, memories, spawn_events tables exist")

        # pgvector extension must be enabled
        result = db.execute(text("SELECT extname FROM pg_extension WHERE extname='vector'"))
        row = result.fetchone()
        assert row is not None, "pgvector extension not enabled — run: CREATE EXTENSION vector;"
        print("✓ pgvector extension enabled")

        # LangGraph checkpoint tables must exist
        result2 = db.execute(text(
            "SELECT tablename FROM pg_tables WHERE tablename LIKE 'checkpoint%'"
        ))
        tables = [r[0] for r in result2.fetchall()]
        assert len(tables) >= 1, f"LangGraph checkpoint tables missing. Found: {tables}"
        print(f"✓ LangGraph tables: {tables}")

    finally:
        db.close()

    print("\n✅ test_tables_exist PASSED")


if __name__ == "__main__":
    test_tables_exist()
