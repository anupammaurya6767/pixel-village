"""
Scheduled self-play loop — runs Proposer/Solver/Judge rounds for all
active agents on a configurable interval.
"""

import os
import asyncio
from concurrent.futures import ThreadPoolExecutor

SELF_PLAY_INTERVAL = int(os.getenv("SELF_PLAY_INTERVAL", 1800))  # 30 min default

_executor = ThreadPoolExecutor(max_workers=1)


def _run_all_rounds():
    """Run one self-play round per active agent (blocking, runs in thread)."""
    from db.connection import SessionLocal
    from db.models import Agent as AgentModel
    from services.self_play import run_self_play_round
    from tools.spawn_tool import publish_event

    db = SessionLocal()
    try:
        agents = db.query(AgentModel).filter_by(is_active=True).all()
        agent_ids = [str(a.id) for a in agents]
    finally:
        db.close()

    if not agent_ids:
        return

    print(f"  Self-play scheduler: starting rounds for {len(agent_ids)} agents")
    for aid in agent_ids:
        try:
            outcome = run_self_play_round(aid)
            if outcome.get("error"):
                print(f"  Self-play scheduler: agent {aid[:8]} error: {outcome['error']}")
                continue
            passed = outcome.get("passed", False)
            score = outcome.get("score", 0)
            print(f"  Self-play scheduler: agent {aid[:8]} — {'PASS' if passed else 'FAIL'} (score={score})")
        except Exception as e:
            print(f"  Self-play scheduler: agent {aid[:8]} exception: {e}")
            import traceback
            traceback.print_exc()

    try:
        from services.self_play import get_self_play_stats
        stats = get_self_play_stats()
        publish_event("SELF_PLAY_SCHEDULED", {
            "total_rounds": stats["total_rounds"],
            "pass_rate": stats["pass_rate"],
            "agents_count": len(agent_ids),
        })
    except Exception:
        pass


async def self_play_loop():
    """Background loop that triggers self-play rounds on schedule."""
    print(f"✓ Self-play scheduler started (interval={SELF_PLAY_INTERVAL}s)")
    # Wait before first run so the server finishes starting up
    await asyncio.sleep(60)
    loop = asyncio.get_event_loop()
    while True:
        try:
            await loop.run_in_executor(_executor, _run_all_rounds)
        except Exception as e:
            print(f"  Self-play scheduler error: {e}")
        await asyncio.sleep(SELF_PLAY_INTERVAL)
