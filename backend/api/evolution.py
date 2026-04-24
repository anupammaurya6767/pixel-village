from typing import Optional

from fastapi import APIRouter, Query, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/evolution", tags=["evolution"])


class TriggerMetaRequest(BaseModel):
    agent_id: str


class RollbackRequest(BaseModel):
    agent_id: str
    target_version: int


@router.get("/skills")
def list_skills(agent_id: Optional[str] = Query(None), limit: int = Query(20)):
    from services.skill_library import search_skills
    if agent_id:
        skills = search_skills("", agent_id=agent_id, limit=limit)
    else:
        skills = search_skills("", limit=limit)
    return skills


@router.get("/skills/search")
def search_skills_endpoint(q: str = Query(...), agent_id: Optional[str] = Query(None), limit: int = Query(5)):
    from services.skill_library import search_skills
    return search_skills(q, agent_id=agent_id, limit=limit)


@router.get("/prompts/{agent_id}")
def get_prompt_history(agent_id: str):
    from agents.meta_agent import get_prompt_history
    return get_prompt_history(agent_id)


@router.post("/meta-agent/trigger")
def trigger_meta_agent(req: TriggerMetaRequest):
    from agents.meta_agent import rewrite_prompt
    result = rewrite_prompt(req.agent_id)
    if result.get("error"):
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@router.post("/meta-agent/rollback")
def rollback_prompt(req: RollbackRequest):
    from agents.meta_agent import rollback_prompt as do_rollback
    result = do_rollback(req.agent_id, req.target_version)
    if result.get("error"):
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@router.get("/outcomes")
def list_outcomes(agent_id: Optional[str] = Query(None), limit: int = Query(20)):
    import os, json, psycopg
    db_url = os.getenv("DATABASE_URL")
    with psycopg.connect(db_url, autocommit=True) as conn:
        if agent_id:
            rows = conn.execute(
                """SELECT o.id, o.agent_id, a.name, o.task_description, o.success,
                          o.duration_seconds, o.tool_calls_count, o.reflection,
                          o.zubbl_trajectory_id, o.created_at
                   FROM task_outcomes o
                   LEFT JOIN agents a ON a.id = o.agent_id
                   WHERE o.agent_id = %s
                   ORDER BY o.created_at DESC LIMIT %s""",
                (agent_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT o.id, o.agent_id, a.name, o.task_description, o.success,
                          o.duration_seconds, o.tool_calls_count, o.reflection,
                          o.zubbl_trajectory_id, o.created_at
                   FROM task_outcomes o
                   LEFT JOIN agents a ON a.id = o.agent_id
                   ORDER BY o.created_at DESC LIMIT %s""",
                (limit,),
            ).fetchall()

    return [
        {
            "id": str(r[0]),
            "agent_id": str(r[1]),
            "agent_name": r[2] or "unknown",
            "task": r[3][:200] if r[3] else "",
            "success": r[4],
            "duration_seconds": r[5],
            "tool_calls_count": r[6],
            "reflection": r[7] if isinstance(r[7], dict) else (json.loads(r[7]) if r[7] else None),
            "zubbl_trajectory_id": r[8],
            "created_at": str(r[9]),
        }
        for r in rows
    ]


@router.get("/stats")
def evolution_stats():
    import os, psycopg
    db_url = os.getenv("DATABASE_URL")
    with psycopg.connect(db_url, autocommit=True) as conn:
        total_outcomes = conn.execute("SELECT COUNT(*) FROM task_outcomes").fetchone()[0]
        successes = conn.execute("SELECT COUNT(*) FROM task_outcomes WHERE success = true").fetchone()[0]
        total_skills = conn.execute("SELECT COUNT(*) FROM skills").fetchone()[0]
        total_rewrites = conn.execute(
            "SELECT COUNT(*) FROM prompt_versions WHERE created_by = 'meta-agent'"
        ).fetchone()[0]
        agents_with_reflections = conn.execute(
            "SELECT COUNT(DISTINCT agent_id) FROM task_outcomes WHERE reflection IS NOT NULL"
        ).fetchone()[0]

    return {
        "total_task_outcomes": total_outcomes,
        "success_count": successes,
        "failure_count": total_outcomes - successes,
        "success_rate": round(successes / total_outcomes * 100, 1) if total_outcomes > 0 else 0,
        "total_skills": total_skills,
        "meta_agent_rewrites": total_rewrites,
        "agents_with_reflections": agents_with_reflections,
    }


# ── Self-Play endpoints ──────────────────────────────────────────────────────

class SelfPlayTriggerRequest(BaseModel):
    agent_id: str


@router.post("/self-play/trigger")
def trigger_self_play(req: SelfPlayTriggerRequest):
    from services.self_play import run_self_play_round
    result = run_self_play_round(req.agent_id)
    if result.get("error"):
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@router.get("/self-play/stats")
def self_play_stats(agent_id: Optional[str] = Query(None)):
    from services.self_play import get_self_play_stats
    return get_self_play_stats(agent_id)


@router.get("/self-play/rounds")
def self_play_rounds(agent_id: Optional[str] = Query(None), limit: int = Query(10)):
    from services.self_play import get_recent_rounds
    return get_recent_rounds(agent_id, limit)


@router.post("/self-play/run-all")
def run_self_play_all_agents():
    """Run one self-play round for every active agent."""
    from db.connection import SessionLocal
    from db.models import Agent as AgentModel
    from services.self_play import run_self_play_round

    db = SessionLocal()
    try:
        agents = db.query(AgentModel).filter_by(is_active=True).all()
        agent_ids = [str(a.id) for a in agents]
    finally:
        db.close()

    results = []
    for aid in agent_ids:
        outcome = run_self_play_round(aid)
        results.append(outcome)
    return {"rounds": len(results), "results": results}
