import os
import uuid
import psycopg
from typing import Optional, List
from dotenv import load_dotenv

from tools.embeddings import embed, EMBED_DIM

load_dotenv()

DATABASE_URL = os.getenv('DATABASE_URL')


def _get_conn():
    return psycopg.connect(DATABASE_URL, autocommit=True)


def setup_memory_table():
    with _get_conn() as conn:
        conn.execute('CREATE EXTENSION IF NOT EXISTS vector;')
        conn.execute(f'''
            CREATE TABLE IF NOT EXISTS agent_memories (
                id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                agent_id    TEXT NOT NULL,
                content     TEXT NOT NULL,
                embedding   vector({EMBED_DIM}),
                tags        TEXT[],
                memory_type TEXT DEFAULT 'note',
                created_at  TIMESTAMPTZ DEFAULT NOW()
            );
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_memories_agent ON agent_memories(agent_id);')
        try:
            conn.execute(f'''
                CREATE INDEX IF NOT EXISTS idx_memories_embedding
                ON agent_memories USING ivfflat (embedding vector_cosine_ops)
                WITH (lists = 50);
            ''')
        except Exception:
            pass


def save_memory(
    agent_id: str,
    content: str,
    tags: Optional[List[str]] = None,
    memory_type: str = "note",
) -> dict:
    mem_id = str(uuid.uuid4())
    vec = embed(content)
    with _get_conn() as conn:
        conn.execute(
            'INSERT INTO agent_memories (id, agent_id, content, embedding, tags, memory_type) '
            'VALUES (%s, %s, %s, %s::vector, %s, %s)',
            (mem_id, agent_id, content, str(vec), tags or [], memory_type),
        )
    return {'id': mem_id, 'saved': True}


def search_memories(
    agent_id: str,
    query: str,
    limit: int = 5,
) -> dict:
    query_vec = embed(query)
    with _get_conn() as conn:
        rows = conn.execute(
            '''SELECT id, content, tags, memory_type, created_at,
                      1 - (embedding <=> %s::vector) AS similarity
               FROM agent_memories
               WHERE agent_id = %s AND embedding IS NOT NULL
               ORDER BY embedding <=> %s::vector
               LIMIT %s''',
            (str(query_vec), agent_id, str(query_vec), limit),
        ).fetchall()

    return {
        'query': query,
        'agent_id': agent_id,
        'memories': [
            {
                'id': str(r[0]),
                'content': r[1],
                'tags': r[2],
                'type': r[3],
                'created_at': str(r[4]),
                'similarity': round(float(r[5]), 4),
            }
            for r in rows
        ],
    }


def search_all_memories(
    query: str,
    limit: int = 10,
    agent_id: Optional[str] = None,
) -> list[dict]:
    query_vec = embed(query)
    with _get_conn() as conn:
        if agent_id:
            rows = conn.execute(
                '''SELECT m.id, m.agent_id, m.content, m.tags, m.memory_type, m.created_at,
                          1 - (m.embedding <=> %s::vector) AS similarity
                   FROM agent_memories m
                   WHERE m.agent_id = %s AND m.embedding IS NOT NULL
                   ORDER BY m.embedding <=> %s::vector
                   LIMIT %s''',
                (str(query_vec), agent_id, str(query_vec), limit),
            ).fetchall()
        else:
            rows = conn.execute(
                '''SELECT m.id, m.agent_id, m.content, m.tags, m.memory_type, m.created_at,
                          1 - (m.embedding <=> %s::vector) AS similarity
                   FROM agent_memories m
                   WHERE m.embedding IS NOT NULL
                   ORDER BY m.embedding <=> %s::vector
                   LIMIT %s''',
                (str(query_vec), str(query_vec), limit),
            ).fetchall()

    return [
        {
            'id': str(r[0]),
            'agent_id': r[1],
            'content': r[2],
            'tags': r[3],
            'type': r[4],
            'created_at': str(r[5]),
            'similarity': round(float(r[6]), 4),
        }
        for r in rows
    ]
