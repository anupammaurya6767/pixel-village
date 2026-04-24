import os
import uuid
import psycopg
from typing import Optional

from tools.embeddings import embed, EMBED_DIM
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")


def _get_conn():
    return psycopg.connect(DATABASE_URL, autocommit=True)


def setup_skills_table():
    with _get_conn() as conn:
        conn.execute(f"""
            CREATE TABLE IF NOT EXISTS skills (
                id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                agent_id    UUID NOT NULL REFERENCES agents(id),
                name        VARCHAR(128) NOT NULL,
                description TEXT NOT NULL,
                code_template TEXT,
                task_type   VARCHAR(64) DEFAULT 'general',
                embedding   vector({EMBED_DIM}),
                success_count INTEGER DEFAULT 1,
                created_at  TIMESTAMPTZ DEFAULT NOW()
            );
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_skills_agent ON skills(agent_id);")
        try:
            conn.execute(f"""
                CREATE INDEX IF NOT EXISTS idx_skills_embedding
                ON skills USING ivfflat (embedding vector_cosine_ops)
                WITH (lists = 20);
            """)
        except Exception:
            pass


def save_skill(
    agent_id: str,
    name: str,
    description: str,
    code_template: str = "",
    task_type: str = "general",
) -> dict:
    skill_id = str(uuid.uuid4())
    vec = embed(f"{name}: {description}")

    with _get_conn() as conn:
        existing = conn.execute(
            "SELECT id, success_count FROM skills WHERE agent_id = %s AND name = %s",
            (agent_id, name),
        ).fetchone()

        if existing:
            conn.execute(
                "UPDATE skills SET success_count = success_count + 1, "
                "description = %s, code_template = %s WHERE id = %s",
                (description, code_template, str(existing[0])),
            )
            return {"id": str(existing[0]), "updated": True, "success_count": existing[1] + 1}

        conn.execute(
            "INSERT INTO skills (id, agent_id, name, description, code_template, task_type, embedding) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s::vector)",
            (skill_id, agent_id, name, description, code_template, task_type, str(vec)),
        )
    return {"id": skill_id, "saved": True}


def list_all_skills(agent_id: Optional[str] = None, limit: int = 20) -> list[dict]:
    with _get_conn() as conn:
        if agent_id:
            rows = conn.execute(
                "SELECT id, name, description, code_template, task_type, success_count "
                "FROM skills WHERE agent_id = %s ORDER BY created_at DESC LIMIT %s",
                (agent_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, name, description, code_template, task_type, success_count "
                "FROM skills ORDER BY created_at DESC LIMIT %s",
                (limit,),
            ).fetchall()
    return [
        {
            "id": str(r[0]),
            "name": r[1],
            "description": r[2],
            "code_template": r[3] or "",
            "task_type": r[4],
            "success_count": r[5],
            "similarity": 1.0,
        }
        for r in rows
    ]


def search_skills(
    query: str,
    agent_id: Optional[str] = None,
    limit: int = 3,
) -> list[dict]:
    if not query.strip():
        return list_all_skills(agent_id=agent_id, limit=limit)
    query_vec = embed(query)
    with _get_conn() as conn:
        if agent_id:
            rows = conn.execute(
                """SELECT id, name, description, code_template, task_type, success_count,
                          1 - (embedding <=> %s::vector) AS similarity
                   FROM skills
                   WHERE agent_id = %s AND embedding IS NOT NULL
                   ORDER BY embedding <=> %s::vector
                   LIMIT %s""",
                (str(query_vec), agent_id, str(query_vec), limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT id, name, description, code_template, task_type, success_count,
                          1 - (embedding <=> %s::vector) AS similarity
                   FROM skills
                   WHERE embedding IS NOT NULL
                   ORDER BY embedding <=> %s::vector
                   LIMIT %s""",
                (str(query_vec), str(query_vec), limit),
            ).fetchall()

    return [
        {
            "id": str(r[0]),
            "name": r[1],
            "description": r[2],
            "code_template": r[3] or "",
            "task_type": r[4],
            "success_count": r[5],
            "similarity": round(float(r[6]), 4),
        }
        for r in rows
        if float(r[6]) > 0.3
    ]


def format_skills_for_prompt(skills: list[dict]) -> str:
    if not skills:
        return ""
    lines = ["\n--- RELEVANT SKILLS FROM PAST SUCCESSES ---"]
    for i, s in enumerate(skills, 1):
        lines.append(f"\nSkill {i}: {s['name']} (used {s['success_count']}x)")
        lines.append(f"  When to use: {s['description']}")
        if s["code_template"]:
            lines.append(f"  Approach: {s['code_template'][:500]}")
    lines.append("--- END SKILLS ---\n")
    return "\n".join(lines)
