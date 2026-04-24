import os
import json
import uuid
from datetime import datetime, timezone

import psycopg
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from dotenv import load_dotenv

load_dotenv()

DEEPSEEK_R1_URL = os.getenv("DEEPSEEK_R1_URL", "http://localhost:11434/v1")
DEEPSEEK_R1_MODEL = os.getenv("DEEPSEEK_R1_MODEL", "deepseek-r1:32b")
DATABASE_URL = os.getenv("DATABASE_URL")
META_AGENT_TRIGGER_THRESHOLD = int(os.getenv("META_AGENT_TRIGGER", 5))

META_PROMPT = """You are the Meta-Agent for Pixel Village — you improve other agents by rewriting their system prompts.

You will be given:
1. An agent's current system prompt
2. Their recent task reflections (successes and failures)
3. Their role and goal

Your job: rewrite their system prompt to incorporate lessons learned.

RULES:
- Keep the existing tool definitions and format rules EXACTLY as they are.
- Only modify the behavioral instructions, strategy, and guidelines.
- Add specific rules based on patterns you see in the reflections.
- If the agent keeps making the same mistake, add an explicit rule to prevent it.
- If the agent found a successful pattern, encode it as a guideline.
- Do NOT remove any tool definitions or change the TOOL_CALL format.
- The prompt must remain compatible with the agent's role.
- Be surgical — small targeted improvements, not wholesale rewrites.

Output format:
```prompt
<the complete rewritten system prompt>
```

CHANGE_SUMMARY: <2-3 sentences explaining what you changed and why>
CONFIDENCE: <0.0 to 1.0 — how confident you are this will improve performance>
"""


def _get_r1_llm() -> ChatOpenAI:
    return ChatOpenAI(
        base_url=DEEPSEEK_R1_URL,
        api_key="not-needed",
        model=DEEPSEEK_R1_MODEL,
        temperature=0.2,
        max_tokens=4096,
    )


def _get_conn():
    return psycopg.connect(DATABASE_URL, autocommit=True)


def get_recent_reflections(agent_id: str, limit: int = 20) -> list[dict]:
    with _get_conn() as conn:
        rows = conn.execute(
            """SELECT task_description, success, reflection, created_at
               FROM task_outcomes
               WHERE agent_id = %s AND reflection IS NOT NULL
               ORDER BY created_at DESC
               LIMIT %s""",
            (agent_id, limit),
        ).fetchall()

    return [
        {
            "task": r[0][:200],
            "success": r[1],
            "reflection": r[2] if isinstance(r[2], dict) else json.loads(r[2]) if r[2] else {},
            "when": str(r[3]),
        }
        for r in rows
    ]


def get_prompt_history(agent_id: str) -> list[dict]:
    with _get_conn() as conn:
        rows = conn.execute(
            """SELECT id, version, created_by, change_summary, performance_score, created_at
               FROM prompt_versions
               WHERE agent_id = %s
               ORDER BY version DESC""",
            (agent_id,),
        ).fetchall()

    return [
        {
            "id": str(r[0]),
            "version": r[1],
            "created_by": r[2],
            "change_summary": r[3],
            "performance_score": r[4],
            "created_at": str(r[5]),
        }
        for r in rows
    ]


def _save_prompt_version(agent_id: str, prompt_text: str, change_summary: str) -> int:
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT COALESCE(MAX(version), 0) FROM prompt_versions WHERE agent_id = %s",
            (agent_id,),
        ).fetchone()
        next_version = row[0] + 1

        conn.execute(
            "INSERT INTO prompt_versions (id, agent_id, version, prompt_text, created_by, change_summary) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (str(uuid.uuid4()), agent_id, next_version, prompt_text, "meta-agent", change_summary),
        )
    return next_version


def _update_agent_prompt(agent_id: str, new_prompt: str):
    with _get_conn() as conn:
        conn.execute(
            "UPDATE agents SET system_prompt = %s WHERE id = %s",
            (new_prompt, agent_id),
        )


def should_trigger(agent_id: str) -> bool:
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM task_outcomes WHERE agent_id = %s AND reflection IS NOT NULL",
            (agent_id,),
        ).fetchone()
        total_reflections = row[0]

        row2 = conn.execute(
            "SELECT COALESCE(MAX(version), 0) FROM prompt_versions WHERE agent_id = %s AND created_by = 'meta-agent'",
            (agent_id,),
        ).fetchone()
        last_meta_version = row2[0]

        row3 = conn.execute(
            "SELECT COUNT(*) FROM task_outcomes WHERE agent_id = %s AND reflection IS NOT NULL "
            "AND created_at > COALESCE("
            "  (SELECT created_at FROM prompt_versions WHERE agent_id = %s AND created_by = 'meta-agent' ORDER BY version DESC LIMIT 1),"
            "  '1970-01-01'::timestamptz"
            ")",
            (agent_id, agent_id),
        ).fetchone()
        reflections_since_last = row3[0]

    return reflections_since_last >= META_AGENT_TRIGGER_THRESHOLD


def rewrite_prompt(agent_id: str) -> dict:
    with _get_conn() as conn:
        agent_row = conn.execute(
            "SELECT name, role, goal, system_prompt FROM agents WHERE id = %s",
            (agent_id,),
        ).fetchone()
        if not agent_row:
            return {"error": "Agent not found"}

    agent_name, agent_role, agent_goal, current_prompt = agent_row
    reflections = get_recent_reflections(agent_id, limit=20)

    if not reflections:
        return {"error": "No reflections to analyze", "skipped": True}

    reflections_text = "\n\n".join(
        f"Task: {r['task']}\n"
        f"Outcome: {'SUCCESS' if r['success'] else 'FAILED'}\n"
        f"Lesson: {r['reflection'].get('lesson_learned', 'N/A')}\n"
        f"Improvement: {r['reflection'].get('suggested_improvement', 'N/A')}\n"
        f"What went wrong: {', '.join(r['reflection'].get('what_went_wrong', []))}"
        for r in reflections
    )

    successes = sum(1 for r in reflections if r["success"])
    failures = len(reflections) - successes

    llm = _get_r1_llm()

    user_msg = (
        f"Agent: {agent_name} ({agent_role})\n"
        f"Goal: {agent_goal}\n"
        f"Recent performance: {successes} successes, {failures} failures out of {len(reflections)} tasks\n\n"
        f"CURRENT SYSTEM PROMPT:\n```\n{current_prompt}\n```\n\n"
        f"RECENT REFLECTIONS:\n{reflections_text}"
    )

    try:
        response = llm.invoke([
            SystemMessage(content=META_PROMPT),
            HumanMessage(content=user_msg),
        ])

        import re
        m = re.search(r"```prompt\s*\n(.*?)```", response.content, re.DOTALL)
        if not m:
            m = re.search(r"```\s*\n(.*?)```", response.content, re.DOTALL)
        if not m:
            return {"error": "Could not extract prompt from Meta-Agent response"}

        new_prompt = m.group(1).strip()

        change_summary = ""
        cs_match = re.search(r"CHANGE_SUMMARY:\s*(.+?)(?:\n|CONFIDENCE:)", response.content, re.DOTALL)
        if cs_match:
            change_summary = cs_match.group(1).strip()

        confidence = 0.5
        conf_match = re.search(r"CONFIDENCE:\s*([\d.]+)", response.content)
        if conf_match:
            confidence = float(conf_match.group(1))

        version = _save_prompt_version(agent_id, new_prompt, change_summary)
        _update_agent_prompt(agent_id, new_prompt)

        print(f"  ✅ Meta-Agent rewrote prompt for {agent_name} (v{version}, confidence={confidence})")

        return {
            "success": True,
            "agent_name": agent_name,
            "version": version,
            "change_summary": change_summary,
            "confidence": confidence,
            "reflections_analyzed": len(reflections),
        }

    except Exception as e:
        print(f"  ⚠ Meta-Agent failed: {e}")
        return {"error": str(e)}


def rollback_prompt(agent_id: str, target_version: int) -> dict:
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT prompt_text, change_summary FROM prompt_versions WHERE agent_id = %s AND version = %s",
            (agent_id, target_version),
        ).fetchone()
        if not row:
            return {"error": f"Version {target_version} not found"}

        _update_agent_prompt(agent_id, row[0])
        rollback_version = _save_prompt_version(
            agent_id, row[0], f"Rollback to v{target_version}: {row[1] or 'manual rollback'}"
        )

    return {"success": True, "rolled_back_to": target_version, "new_version": rollback_version}
