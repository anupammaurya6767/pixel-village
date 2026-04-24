import os
import json
import time
from datetime import datetime, timedelta

import redis
from sqlalchemy.orm import Session
from dotenv import load_dotenv

from agents.registry import create_agent
from db.models import SpawnEvent

load_dotenv()

SPAWN_CHANNEL = "village:events"
_redis_client: redis.Redis | None = None


def _get_redis() -> redis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379"))
    return _redis_client


def publish_event(event_type: str, data: dict):
    """Publish an event to Redis pub/sub → WebSocket clients receive it."""
    payload = json.dumps({"type": event_type, "data": data, "ts": time.time()}, default=str)
    try:
        _get_redis().publish(SPAWN_CHANNEL, payload)
        print(f"  📡 {event_type} published")
    except Exception as exc:
        # Never crash the whole request because Redis is down
        print(f"  ⚠ Redis publish failed: {exc}")


def spawn_agent(
    db: Session,
    role: str,
    goal: str,
    reason: str = "",
    parent_id: str | None = None,
    name: str | None = None,
) -> dict:
    """
    The spawn_agent tool.

    Called by:
    - Agents (via chat_and_spawn when they output SPAWN_AGENT: ...)
    - FastAPI /spawn endpoint (manual / testing)

    Returns dict with new agent info.
    """
    # Rate limit: max spawns per parent per hour
    if parent_id:
        max_per_hour = int(os.getenv("MAX_SPAWNS_PER_HOUR", 5))
        cutoff = datetime.utcnow() - timedelta(hours=1)
        recent = (
            db.query(SpawnEvent)
            .filter(
                SpawnEvent.parent_agent_id == parent_id,
                SpawnEvent.spawned_at >= cutoff,
            )
            .count()
        )
        if recent >= max_per_hour:
            return {
                "error": f"Rate limit: max {max_per_hour} spawns/hour reached",
                "agent_id": None,
            }

    new_agent = create_agent(
        db=db,
        role=role,
        goal=goal,
        name=name,
        parent_id=parent_id,
        reason=reason,
    )

    publish_event("AGENT_SPAWNED", {
        "agent_id": new_agent.agent_id,
        "name": new_agent.name,
        "role": new_agent.role,
        "goal": new_agent.goal,
        "parent_id": parent_id,
    })

    return {
        "agent_id": new_agent.agent_id,
        "name": new_agent.name,
        "role": new_agent.role,
        "goal": new_agent.goal,
        "message": f"Spawned {new_agent.name} ({role})",
    }
