"""
Test 3: Full spawn flow.
Adam calls spawn_agent → Eve appears in DB → Redis event published.
Run: python tests/test_spawn.py
"""
import sys
import os
import json
import time
import threading
sys.path.insert(0, ".")

import redis
from dotenv import load_dotenv
load_dotenv()

from db.connection import init_db, SessionLocal
from db.checkpointer import setup_checkpointer
from db.models import Agent, SpawnEvent
from agents.registry import create_agent


def test_spawn_flow():
    init_db()
    setup_checkpointer()

    # ── Listen to Redis for events ─────────────────────────────────────
    received: list[dict] = []

    def listen_redis():
        r = redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379"))
        p = r.pubsub()
        p.subscribe("village:events")
        for msg in p.listen():
            if msg["type"] == "message":
                event = json.loads(msg["data"])
                received.append(event)
                print(f"  📡 Redis event: {event['type']} → {event['data'].get('name', '')}")

    t = threading.Thread(target=listen_redis, daemon=True)
    t.start()
    time.sleep(0.3)  # let subscriber connect

    db = SessionLocal()
    try:
        # ── Create founder ─────────────────────────────────────────────
        adam = create_agent(
            db=db,
            role="Founder",
            goal="Build Pixel Village. Spawn helpers when needed.",
            name="Adam",
        )
        print(f"✓ Founder created: {adam.name}")

        # ── Adam spawns Eve via explicit SPAWN_AGENT directive ─────────
        print("\n--- Adam deciding to spawn Eve ---")
        result = adam.chat_and_spawn(
            'Please spawn a researcher now. Use this exact line:\n'
            'SPAWN_AGENT: role="Researcher" goal="Gather knowledge about the village environment." '
            'reason="We need environmental research to grow the village"',
            db=db,
            parent_id=adam.agent_id,
        )
        print(f"Adam said: {result['response'][:200]}")
        print(f"Spawned agents: {result['spawned_agents']}")

        time.sleep(0.5)  # let Redis event propagate

        # ── Assertions ─────────────────────────────────────────────────
        agents = db.query(Agent).filter(Agent.is_active == True).all()
        assert len(agents) >= 2, f"Expected ≥2 agents, got {len(agents)}"
        print(f"\n✓ Active agents in DB: {len(agents)}")
        for a in agents:
            tag = f" ← child of {a.parent_id[:8]}" if a.parent_id else " ← founder"
            print(f"  - {a.name} [{a.role}]{tag}")

        events = db.query(SpawnEvent).all()
        assert len(events) >= 1, "No spawn event recorded in DB"
        print(f"\n✓ Spawn events in DB: {len(events)}")
        for e in events:
            print(f"  - parent={str(e.parent_agent_id)[:8]} → child={e.child_agent_id[:8]}, reason='{e.reason}'")

        spawned_ws = [e for e in received if e["type"] == "AGENT_SPAWNED"]
        assert len(spawned_ws) >= 1, "No AGENT_SPAWNED event received from Redis"
        print(f"\n✓ Redis AGENT_SPAWNED events received: {len(spawned_ws)}")

    finally:
        db.close()

    print("\n✅ test_spawn_flow PASSED — spawn mechanic is working!")


if __name__ == "__main__":
    test_spawn_flow()
