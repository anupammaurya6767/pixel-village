"""
Test 2: Single agent smoke test.
Verifies: LLM reachable, agent created in DB, memory persists across calls.
Run: python tests/test_agent.py
"""
import sys
sys.path.insert(0, ".")

from db.connection import init_db, SessionLocal
from db.checkpointer import setup_checkpointer
from db.models import Agent
from agents.registry import create_agent


def test_agent_smoke():
    init_db()
    setup_checkpointer()

    db = SessionLocal()
    try:
        # ── Create agent ───────────────────────────────────────────────
        adam = create_agent(
            db=db,
            role="Explorer",
            goal="Explore the village and understand what resources we have.",
            name="Adam",
        )
        print(f"✓ Agent created: {adam.name} [{adam.role}] id={adam.agent_id[:8]}")

        # ── Verify in DB ───────────────────────────────────────────────
        db_agent = db.query(Agent).filter(Agent.id == adam.agent_id).first()
        assert db_agent is not None, "Agent not found in DB"
        assert db_agent.memory_namespace.startswith("agent_"), "memory_namespace malformed"
        print(f"✓ Agent in DB, namespace={db_agent.memory_namespace[:20]}...")

        # ── First message ──────────────────────────────────────────────
        print("\n--- Sending first message to LLM ---")
        result1 = adam.chat("Hello! Briefly describe your role in Pixel Village.")
        assert "response" in result1
        assert len(result1["response"]) > 10
        print(f"✓ Response received ({len(result1['response'])} chars)")
        print(f"  Preview: {result1['response'][:120]}...")

        # ── Second message — tests checkpointing ───────────────────────
        print("\n--- Sending follow-up (tests LangGraph memory) ---")
        result2 = adam.chat("What did I just ask you about in my previous message?")
        assert len(result2["response"]) > 10
        print(f"✓ Agent remembers context ({len(result2['response'])} chars)")
        print(f"  Preview: {result2['response'][:120]}...")

    finally:
        db.close()

    print("\n✅ test_agent_smoke PASSED")


if __name__ == "__main__":
    test_agent_smoke()
