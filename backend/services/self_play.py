"""
Self-Play evolution loop — Proposer / Solver / Judge (MAE pattern).

Proposer generates challenging tasks for an agent based on its role.
Solver (the agent itself) attempts them using real tools.
Judge evaluates the quality of the solution.

All three use DeepSeek R1 for reasoning. Results feed into the
reflexion + skill library + meta-agent pipeline.
"""

import os
import json
import uuid
import time
from datetime import datetime, timezone
from typing import Optional

import psycopg
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from dotenv import load_dotenv

load_dotenv()

DEEPSEEK_R1_URL = os.getenv("DEEPSEEK_R1_URL", "http://localhost:11434/v1")
DEEPSEEK_R1_MODEL = os.getenv("DEEPSEEK_R1_MODEL", "deepseek-r1:32b")
DATABASE_URL = os.getenv("DATABASE_URL")

PROPOSER_PROMPT = """You are the Proposer in a self-play evolution loop for Pixel Village agents.

Your job: generate ONE challenging but achievable task for the agent described below.

The task should:
1. Be specific and measurable (clear success/fail criteria)
2. Require using 2-3 tools to complete (web_search, save_memory, run_code, deploy_app, etc.)
3. Match the agent's role and goal
4. Be slightly harder than what they've succeeded at before
5. Be completable in under 2 minutes

Available tools the agent has:
- web_search: search the internet
- save_memory: store information with tags
- search_memory: recall stored information
- run_code: execute Python code
- deploy_app: deploy a Flask app to Cloud Run
- browse_url: visit a URL
- write_file / read_file: file operations

Output EXACTLY this JSON (no other text):
```json
{
  "task": "the specific task description",
  "difficulty": 1-5,
  "expected_tools": ["tool1", "tool2"],
  "success_criteria": "how to judge if this succeeded"
}
```
"""

JUDGE_PROMPT = """You are the Judge in a self-play evolution loop for Pixel Village agents.

You will be given:
1. The task that was assigned
2. The expected success criteria
3. The agent's response and tool calls

Your job: evaluate whether the agent succeeded.

Output EXACTLY this JSON (no other text):
```json
{
  "passed": true or false,
  "score": 0.0 to 1.0,
  "reasoning": "why you scored it this way",
  "improvement_hint": "one specific suggestion for the agent"
}
```

RULES:
- Be strict but fair. Partial success = score 0.3-0.6
- Full success with efficient tool use = score 0.8-1.0
- Must have actually used tools, not just described what to do
- Check if the success criteria was actually met
"""


def _get_r1_llm(temperature: float = 0.3) -> ChatOpenAI:
    return ChatOpenAI(
        base_url=DEEPSEEK_R1_URL,
        api_key="not-needed",
        model=DEEPSEEK_R1_MODEL,
        temperature=temperature,
        max_tokens=1024,
        timeout=120,
    )


def _get_conn():
    return psycopg.connect(DATABASE_URL, autocommit=True)


def _get_agent_context(agent_id: str) -> dict:
    """Get agent info + recent performance for the proposer."""
    with _get_conn() as conn:
        agent_row = conn.execute(
            "SELECT name, role, goal FROM agents WHERE id = %s", (agent_id,)
        ).fetchone()
        if not agent_row:
            return {}

        recent = conn.execute(
            "SELECT task_description, success, reflection->>'lesson_learned' "
            "FROM task_outcomes WHERE agent_id = %s ORDER BY created_at DESC LIMIT 5",
            (agent_id,),
        ).fetchall()

        past_tasks = conn.execute(
            "SELECT task_description, success FROM task_outcomes "
            "WHERE agent_id = %s AND reflection->>'confidence' IS NOT NULL "
            "ORDER BY created_at DESC LIMIT 3",
            (agent_id,),
        ).fetchall()

    return {
        "name": agent_row[0],
        "role": agent_row[1],
        "goal": agent_row[2],
        "recent_tasks": [
            {"task": r[0][:100], "success": r[1], "lesson": r[2] or ""}
            for r in recent
        ],
        "difficulty_history": [r[1] for r in past_tasks],
    }


def propose_task(agent_id: str) -> dict:
    """Proposer generates a challenging task for the agent."""
    ctx = _get_agent_context(agent_id)
    if not ctx:
        return {"error": "Agent not found"}

    llm = _get_r1_llm(temperature=0.7)

    recent_summary = "\n".join(
        f"  - {'SUCCESS' if t['success'] else 'FAILED'}: {t['task']}"
        for t in ctx.get("recent_tasks", [])
    ) or "  (no recent tasks)"

    user_msg = (
        f"Agent: {ctx['name']} ({ctx['role']})\n"
        f"Goal: {ctx['goal']}\n\n"
        f"Recent task history:\n{recent_summary}\n\n"
        f"Generate a task that pushes this agent slightly beyond its current level."
    )

    try:
        response = llm.invoke([
            SystemMessage(content=PROPOSER_PROMPT),
            HumanMessage(content=user_msg),
        ])

        import re
        m = re.search(r"\{.*\}", response.content, re.DOTALL)
        if m:
            return json.loads(m.group(0))
    except Exception as e:
        print(f"  ⚠ Proposer failed: {e}")

    return {
        "task": f"Search the web for the latest trends in {ctx.get('role', 'technology')} and save a summary to memory.",
        "difficulty": 2,
        "expected_tools": ["web_search", "save_memory"],
        "success_criteria": "Agent searched the web and saved results to memory with relevant tags.",
    }


def judge_solution(task_info: dict, agent_response: str, tool_calls: list) -> dict:
    """Judge evaluates whether the solver succeeded."""
    llm = _get_r1_llm(temperature=0.1)

    tools_summary = "\n".join(
        f"  - {tc.get('tool', '?')}({json.dumps(tc.get('args', {}))[:150]})"
        for tc in tool_calls[:10]
    ) or "  (no tools used)"

    user_msg = (
        f"Task: {task_info.get('task', '')}\n"
        f"Success criteria: {task_info.get('success_criteria', '')}\n"
        f"Expected tools: {task_info.get('expected_tools', [])}\n\n"
        f"Agent's tool calls:\n{tools_summary}\n\n"
        f"Agent's final response (last 500 chars):\n{agent_response[-500:]}"
    )

    try:
        response = llm.invoke([
            SystemMessage(content=JUDGE_PROMPT),
            HumanMessage(content=user_msg),
        ])

        import re
        m = re.search(r"\{.*\}", response.content, re.DOTALL)
        if m:
            verdict = json.loads(m.group(0))
            verdict.setdefault("score", 0.5)
            verdict.setdefault("passed", verdict["score"] >= 0.6)
            return verdict
    except Exception as e:
        print(f"  ⚠ Judge failed: {e}")

    return {"passed": False, "score": 0.0, "reasoning": "Judge evaluation failed", "improvement_hint": ""}


def run_self_play_round(agent_id: str) -> dict:
    """Run one full Proposer → Solver → Judge round."""
    round_id = str(uuid.uuid4())[:8]
    print(f"  🎮 Self-play round {round_id} for agent {agent_id}")

    # 1. Proposer generates task
    task_info = propose_task(agent_id)
    if "error" in task_info:
        return {"error": task_info["error"], "round_id": round_id}

    task_text = task_info.get("task", "")
    difficulty = task_info.get("difficulty", 1)
    print(f"  📝 Proposed (difficulty={difficulty}): {task_text[:80]}")

    # 2. Solver (the actual agent) attempts the task
    start_time = time.time()
    try:
        from db.connection import SessionLocal
        from agents.registry import get_agent, load_agent_from_db

        db = SessionLocal()
        try:
            agent = get_agent(agent_id) or load_agent_from_db(db, agent_id)
            if not agent:
                return {"error": "Could not load agent", "round_id": round_id}

            result = agent.chat(f"[Self-play task] {task_text}")
            agent_response = result.get("response", "")
            tool_calls = result.get("tool_calls", [])
        finally:
            db.close()
    except Exception as e:
        return {"error": f"Solver failed: {e}", "round_id": round_id}

    duration = int(time.time() - start_time)

    # 3. Judge evaluates
    verdict = judge_solution(task_info, agent_response, tool_calls)

    print(f"  ⚖️ Judge: passed={verdict.get('passed')} score={verdict.get('score')} ({duration}s)")

    # 4. Record outcome
    outcome = {
        "round_id": round_id,
        "agent_id": agent_id,
        "task": task_text,
        "difficulty": difficulty,
        "expected_tools": task_info.get("expected_tools", []),
        "success_criteria": task_info.get("success_criteria", ""),
        "tool_calls": [tc.get("tool", "") for tc in tool_calls],
        "passed": verdict.get("passed", False),
        "score": verdict.get("score", 0.0),
        "judge_reasoning": verdict.get("reasoning", ""),
        "improvement_hint": verdict.get("improvement_hint", ""),
        "duration_seconds": duration,
    }

    try:
        with _get_conn() as conn:
            conn.execute(
                "INSERT INTO self_play_rounds (id, agent_id, task_description, difficulty, "
                "passed, score, judge_reasoning, improvement_hint, duration_seconds, metadata) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    round_id, agent_id, task_text, difficulty,
                    verdict.get("passed", False),
                    verdict.get("score", 0.0),
                    verdict.get("reasoning", ""),
                    verdict.get("improvement_hint", ""),
                    duration,
                    json.dumps({"expected_tools": task_info.get("expected_tools", []),
                               "actual_tools": [tc.get("tool", "") for tc in tool_calls]}),
                ),
            )
    except Exception as e:
        print(f"  ⚠ Failed to record self-play round: {e}")

    try:
        from tools.spawn_tool import publish_event
        publish_event("SELF_PLAY_ROUND", {
            "round_id": round_id,
            "agent_id": agent_id,
            "task": task_text[:100],
            "passed": verdict.get("passed", False),
            "score": verdict.get("score", 0.0),
        })
    except Exception:
        pass

    return outcome


def get_self_play_stats(agent_id: Optional[str] = None) -> dict:
    """Get self-play statistics."""
    with _get_conn() as conn:
        if agent_id:
            total = conn.execute(
                "SELECT COUNT(*) FROM self_play_rounds WHERE agent_id = %s", (agent_id,)
            ).fetchone()[0]
            passed = conn.execute(
                "SELECT COUNT(*) FROM self_play_rounds WHERE agent_id = %s AND passed = true", (agent_id,)
            ).fetchone()[0]
            avg_score = conn.execute(
                "SELECT COALESCE(AVG(score), 0) FROM self_play_rounds WHERE agent_id = %s", (agent_id,)
            ).fetchone()[0]
            avg_diff = conn.execute(
                "SELECT COALESCE(AVG(difficulty), 0) FROM self_play_rounds WHERE agent_id = %s", (agent_id,)
            ).fetchone()[0]
        else:
            total = conn.execute("SELECT COUNT(*) FROM self_play_rounds").fetchone()[0]
            passed = conn.execute("SELECT COUNT(*) FROM self_play_rounds WHERE passed = true").fetchone()[0]
            avg_score = conn.execute("SELECT COALESCE(AVG(score), 0) FROM self_play_rounds").fetchone()[0]
            avg_diff = conn.execute("SELECT COALESCE(AVG(difficulty), 0) FROM self_play_rounds").fetchone()[0]

    return {
        "total_rounds": total,
        "passed": passed,
        "failed": total - passed,
        "pass_rate": round(passed / total * 100, 1) if total > 0 else 0,
        "avg_score": round(float(avg_score), 3),
        "avg_difficulty": round(float(avg_diff), 1),
    }


def get_recent_rounds(agent_id: Optional[str] = None, limit: int = 10) -> list:
    with _get_conn() as conn:
        if agent_id:
            rows = conn.execute(
                "SELECT r.id, r.agent_id, a.name, r.task_description, r.difficulty, "
                "r.passed, r.score, r.judge_reasoning, r.improvement_hint, "
                "r.duration_seconds, r.created_at "
                "FROM self_play_rounds r LEFT JOIN agents a ON a.id = r.agent_id "
                "WHERE r.agent_id = %s ORDER BY r.created_at DESC LIMIT %s",
                (agent_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT r.id, r.agent_id, a.name, r.task_description, r.difficulty, "
                "r.passed, r.score, r.judge_reasoning, r.improvement_hint, "
                "r.duration_seconds, r.created_at "
                "FROM self_play_rounds r LEFT JOIN agents a ON a.id = r.agent_id "
                "ORDER BY r.created_at DESC LIMIT %s",
                (limit,),
            ).fetchall()

    return [
        {
            "id": str(r[0]),
            "agent_id": str(r[1]),
            "agent_name": r[2] or "unknown",
            "task": r[3][:200] if r[3] else "",
            "difficulty": r[4],
            "passed": r[5],
            "score": float(r[6]) if r[6] else 0,
            "judge_reasoning": r[7] or "",
            "improvement_hint": r[8] or "",
            "duration_seconds": r[9],
            "created_at": str(r[10]),
        }
        for r in rows
    ]


def setup_self_play_table():
    with _get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS self_play_rounds (
                id VARCHAR(8) PRIMARY KEY,
                agent_id UUID NOT NULL REFERENCES agents(id),
                task_description TEXT NOT NULL,
                difficulty INTEGER DEFAULT 1,
                passed BOOLEAN NOT NULL,
                score FLOAT DEFAULT 0,
                judge_reasoning TEXT,
                improvement_hint TEXT,
                duration_seconds INTEGER,
                metadata JSONB,
                created_at TIMESTAMPTZ DEFAULT NOW()
            );
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_selfplay_agent ON self_play_rounds(agent_id);")
    print("  ✓ Self-play table ready")
