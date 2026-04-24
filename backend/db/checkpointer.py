import os
import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from dotenv import load_dotenv

load_dotenv()

_checkpointer = None

def get_checkpointer() -> PostgresSaver:
    global _checkpointer
    if _checkpointer is None:
        url = os.getenv("DATABASE_URL")
        # Open a persistent connection — not a context manager
        conn = psycopg.connect(url, autocommit=True)
        _checkpointer = PostgresSaver(conn)
    return _checkpointer

def setup_checkpointer():
    cp = get_checkpointer()
    cp.setup()
    print("✓ LangGraph checkpoint tables ready")
