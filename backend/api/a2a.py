"""
A2A (Agent-to-Agent) Protocol server — JSON-RPC 2.0 over HTTPS.

Implements the Linux Foundation A2A spec:
- GET  /.well-known/agent.json  → Agent Card (capability discovery)
- POST /a2a                     → JSON-RPC 2.0 task lifecycle
"""

import os
import uuid
import json
import hmac
import hashlib
import asyncio
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

router = APIRouter(tags=["a2a"])

VILLAGE_NAME = os.getenv("VILLAGE_NAME", "pixel-village-alpha")
NGROK_DOMAIN = os.getenv("NGROK_DOMAIN", "")
BASE_URL = f"https://{NGROK_DOMAIN}" if NGROK_DOMAIN else "http://localhost:8080"
A2A_SECRET = os.getenv("A2A_JWT_SECRET", "")
_allowed_raw = os.getenv("A2A_ALLOWED_VILLAGES", "")
A2A_ALLOWED_VILLAGES: set[str] = {v.strip() for v in _allowed_raw.split(",") if v.strip()} if _allowed_raw else set()

# Minimal JWT implementation (HS256) — avoids PyJWT dependency
def _b64url_encode(data: bytes) -> str:
    import base64
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

def _b64url_decode(s: str) -> bytes:
    import base64
    pad = 4 - len(s) % 4
    if pad != 4:
        s += "=" * pad
    return base64.urlsafe_b64decode(s)

def create_a2a_token(village_name: str, secret: str) -> str:
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    now = int(datetime.now(timezone.utc).timestamp())
    payload = _b64url_encode(json.dumps({
        "iss": village_name,
        "iat": now,
        "exp": now + 300,  # 5 min expiry
    }).encode())
    sig_input = f"{header}.{payload}"
    sig = _b64url_encode(hmac.new(secret.encode(), sig_input.encode(), hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"

def verify_a2a_token(token: str, secret: str) -> dict | None:
    parts = token.split(".")
    if len(parts) != 3:
        return None
    sig_input = f"{parts[0]}.{parts[1]}"
    expected = _b64url_encode(hmac.new(secret.encode(), sig_input.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(expected, parts[2]):
        return None
    payload = json.loads(_b64url_decode(parts[1]))
    now = int(datetime.now(timezone.utc).timestamp())
    if payload.get("exp", 0) < now:
        return None
    return payload

# ── In-memory task store (production would use DB) ────────────────────────────
_a2a_tasks: dict[str, dict] = {}


# ── Agent Card ────────────────────────────────────────────────────────────────
@router.get("/.well-known/agent.json")
def agent_card():
    return {
        "name": VILLAGE_NAME,
        "description": "A self-evolving AI agent village. Agents can search the web, write code, deploy apps, and collaborate.",
        "url": BASE_URL,
        "a2a_endpoint": f"{BASE_URL}/a2a",
        "version": "0.1.0",
        "protocol": "a2a/1.0",
        "capabilities": {
            "streaming": False,
            "pushNotifications": False,
            "stateTransitionHistory": True,
        },
        "skills": [
            {
                "id": "web_research",
                "name": "Web Research",
                "description": "Search the internet and compile research on any topic",
                "inputModes": ["text"],
                "outputModes": ["text"],
            },
            {
                "id": "code_execution",
                "name": "Code Execution",
                "description": "Write and execute Python code in a sandboxed environment",
                "inputModes": ["text"],
                "outputModes": ["text"],
            },
            {
                "id": "app_deployment",
                "name": "App Deployment",
                "description": "Build and deploy web applications to Cloud Run",
                "inputModes": ["text"],
                "outputModes": ["text"],
            },
            {
                "id": "knowledge_search",
                "name": "Knowledge Search",
                "description": "Semantic search across all village agent memories and conversations",
                "inputModes": ["text"],
                "outputModes": ["text"],
            },
        ],
        "authentication": {
            "schemes": ["bearer"] if A2A_SECRET else ["none"],
        },
    }


# ── JSON-RPC handler ─────────────────────────────────────────────────────────

def _jsonrpc_error(req_id, code: int, message: str):
    return JSONResponse(content={
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": code, "message": message},
    })


def _jsonrpc_result(req_id, result: dict):
    return JSONResponse(content={
        "jsonrpc": "2.0",
        "id": req_id,
        "result": result,
    })


def _make_task(task_id: str, skill_id: str, message: str, source_village: str = "") -> dict:
    now = datetime.now(timezone.utc).isoformat()
    return {
        "id": task_id,
        "status": {"state": "submitted", "timestamp": now},
        "skill_id": skill_id,
        "message": message,
        "source_village": source_village,
        "artifacts": [],
        "history": [{"state": "submitted", "timestamp": now}],
        "created_at": now,
    }


async def _execute_a2a_task(task_id: str):
    """Execute an A2A task by routing to the best agent."""
    task = _a2a_tasks.get(task_id)
    if not task:
        return

    now = datetime.now(timezone.utc).isoformat()
    task["status"] = {"state": "working", "timestamp": now}
    task["history"].append({"state": "working", "timestamp": now})

    try:
        from tools.spawn_tool import publish_event
        publish_event("A2A_TASK_RECEIVED", {
            "task_id": task_id,
            "skill_id": task["skill_id"],
            "message": task["message"][:200],
            "source_village": task["source_village"],
        })
    except Exception:
        pass

    try:
        from db.connection import SessionLocal
        from db.models import Agent as AgentModel
        from agents.registry import get_agent, load_agent_from_db

        db = SessionLocal()
        try:
            agents = db.query(AgentModel).filter_by(is_active=True).all()
            # Pick best agent: prefer Founder, then any active agent
            chosen = None
            for a in agents:
                if a.role and "founder" in a.role.lower():
                    chosen = a
                    break
            if not chosen and agents:
                chosen = agents[0]

            if not chosen:
                raise ValueError("No active agents in village")

            agent = get_agent(str(chosen.id)) or load_agent_from_db(db, str(chosen.id))
            if not agent:
                raise ValueError(f"Could not load agent {chosen.id}")

            prefix = f"[A2A Task from {task['source_village'] or 'external village'}] "
            result = agent.chat(prefix + task["message"])

            now2 = datetime.now(timezone.utc).isoformat()
            task["status"] = {"state": "completed", "timestamp": now2}
            task["history"].append({"state": "completed", "timestamp": now2})
            task["artifacts"] = [{
                "parts": [{"type": "text", "text": result.get("response", "")}],
                "agent_id": str(chosen.id),
                "agent_name": chosen.name,
            }]

        finally:
            db.close()

    except Exception as e:
        now3 = datetime.now(timezone.utc).isoformat()
        task["status"] = {"state": "failed", "timestamp": now3, "error": str(e)[:500]}
        task["history"].append({"state": "failed", "timestamp": now3, "error": str(e)[:500]})


@router.post("/a2a")
async def a2a_endpoint(request: Request):
    # JWT auth check when A2A_JWT_SECRET is configured
    source_village = ""
    if A2A_SECRET:
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return _jsonrpc_error(None, -32000, "Authentication required — provide Bearer token")
        token = auth_header[7:]
        claims = verify_a2a_token(token, A2A_SECRET)
        if claims is None:
            return _jsonrpc_error(None, -32000, "Invalid or expired JWT token")
        source_village = claims.get("iss", "")

    # Village allowlist — when set, only accept tasks from listed villages
    if A2A_ALLOWED_VILLAGES:
        sv = source_village or request.headers.get("X-Source-Village", "")
        if sv not in A2A_ALLOWED_VILLAGES:
            return _jsonrpc_error(None, -32000, f"Village '{sv}' not in allowlist")

    try:
        body = await request.json()
    except Exception:
        return _jsonrpc_error(None, -32700, "Parse error")

    req_id = body.get("id")
    method = body.get("method", "")
    params = body.get("params", {})

    if body.get("jsonrpc") != "2.0":
        return _jsonrpc_error(req_id, -32600, "Invalid Request — must be JSON-RPC 2.0")

    # ── tasks/send ────────────────────────────────────────────────
    if method == "tasks/send":
        message_obj = params.get("message", {})
        message_text = ""
        for part in message_obj.get("parts", []):
            if part.get("type") == "text":
                message_text += part.get("text", "")

        if not message_text:
            return _jsonrpc_error(req_id, -32602, "No text content in message")

        skill_id = params.get("skill_id", "web_research")
        source = request.headers.get("X-Source-Village", params.get("source_village", ""))

        task_id = f"a2a-{uuid.uuid4().hex[:12]}"
        task = _make_task(task_id, skill_id, message_text, source)
        _a2a_tasks[task_id] = task

        # Execute asynchronously
        asyncio.create_task(_execute_a2a_task(task_id))

        return _jsonrpc_result(req_id, task)

    # ── tasks/sendSubscribe (synchronous wait) ────────────────────
    if method == "tasks/sendSubscribe":
        message_obj = params.get("message", {})
        message_text = ""
        for part in message_obj.get("parts", []):
            if part.get("type") == "text":
                message_text += part.get("text", "")

        if not message_text:
            return _jsonrpc_error(req_id, -32602, "No text content in message")

        skill_id = params.get("skill_id", "web_research")
        source = request.headers.get("X-Source-Village", params.get("source_village", ""))

        task_id = f"a2a-{uuid.uuid4().hex[:12]}"
        task = _make_task(task_id, skill_id, message_text, source)
        _a2a_tasks[task_id] = task

        # Execute synchronously and return completed result
        await _execute_a2a_task(task_id)

        return _jsonrpc_result(req_id, _a2a_tasks[task_id])

    # ── tasks/get ─────────────────────────────────────────────────
    if method == "tasks/get":
        task_id = params.get("id", "")
        task = _a2a_tasks.get(task_id)
        if not task:
            return _jsonrpc_error(req_id, -32001, f"Task {task_id} not found")
        return _jsonrpc_result(req_id, task)

    # ── tasks/cancel ──────────────────────────────────────────────
    if method == "tasks/cancel":
        task_id = params.get("id", "")
        task = _a2a_tasks.get(task_id)
        if not task:
            return _jsonrpc_error(req_id, -32001, f"Task {task_id} not found")
        now = datetime.now(timezone.utc).isoformat()
        task["status"] = {"state": "canceled", "timestamp": now}
        task["history"].append({"state": "canceled", "timestamp": now})
        return _jsonrpc_result(req_id, task)

    return _jsonrpc_error(req_id, -32601, f"Method '{method}' not found")


# ── A2A client — send task to another village ─────────────────────────────────

async def send_task_to_village(
    village_url: str,
    message: str,
    skill_id: str = "web_research",
    wait: bool = True,
) -> dict:
    import httpx

    # Discover Agent Card
    card_url = village_url.rstrip("/") + "/.well-known/agent.json"
    a2a_url = village_url.rstrip("/") + "/a2a"

    async with httpx.AsyncClient(timeout=30) as client:
        try:
            card_resp = await client.get(card_url, headers={"ngrok-skip-browser-warning": "true"})
            if card_resp.status_code == 200:
                card = card_resp.json()
                a2a_url = card.get("a2a_endpoint", a2a_url)
        except Exception:
            pass

    method = "tasks/sendSubscribe" if wait else "tasks/send"
    payload = {
        "jsonrpc": "2.0",
        "id": str(uuid.uuid4()),
        "method": method,
        "params": {
            "skill_id": skill_id,
            "source_village": VILLAGE_NAME,
            "message": {
                "role": "user",
                "parts": [{"type": "text", "text": message}],
            },
        },
    }

    headers = {
        "X-Source-Village": VILLAGE_NAME,
        "ngrok-skip-browser-warning": "true",
    }
    if A2A_SECRET:
        headers["Authorization"] = f"Bearer {create_a2a_token(VILLAGE_NAME, A2A_SECRET)}"

    async with httpx.AsyncClient(timeout=180) as client:
        resp = await client.post(
            a2a_url,
            json=payload,
            headers=headers,
        )
        resp.raise_for_status()
        rpc_resp = resp.json()

    if "error" in rpc_resp:
        return {"error": rpc_resp["error"]["message"]}

    result = rpc_resp.get("result", {})
    return result
