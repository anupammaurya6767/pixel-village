import os
import json
import asyncio
import time
import subprocess as _sp
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Optional

import httpx as _httpx
import redis.asyncio as aioredis
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session
from dotenv import load_dotenv

from db.connection import get_db, init_db, SessionLocal
from db.checkpointer import setup_checkpointer
from db.models import Agent, SpawnEvent, DeployedApp
from agents.registry import create_agent, get_agent, load_agent_from_db, list_agents
from tools.spawn_tool import spawn_agent, SPAWN_CHANNEL, publish_event

MAX_ACTIVE_AGENTS = int(os.getenv("MAX_ACTIVE_AGENTS", "20"))
MAX_SPAWNS_PER_HOUR = int(os.getenv("MAX_SPAWNS_PER_HOUR", "5"))
from tools.memory import save_memory, search_all_memories
from api.apps import router as apps_router
from api.tools import router as tools_router
from api.healing import router as healing_router
from api.evolution import router as evolution_router
from api.a2a import router as a2a_router
from services.telemetry import setup_otel, setup_logging, metrics_response
load_dotenv()

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")


# ── WebSocket manager ──────────────────────────────────────────────────────
class ConnectionManager:
    def __init__(self):
        self.active: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.append(ws)
        print(f"  WS connected. clients={len(self.active)}")

    def disconnect(self, ws: WebSocket):
        if ws in self.active:
            self.active.remove(ws)
        print(f"  WS disconnected. clients={len(self.active)}")

    async def broadcast(self, message: str):
        dead = []
        for ws in self.active:
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.active.remove(ws)


manager = ConnectionManager()


# ── Redis → WebSocket bridge ───────────────────────────────────────────────
async def redis_to_ws():
    """Subscribe to Redis pub/sub and forward every event to all WS clients."""
    r = aioredis.from_url(REDIS_URL)
    pubsub = r.pubsub()
    await pubsub.subscribe(SPAWN_CHANNEL)
    print(f"✓ Redis → WS bridge on channel '{SPAWN_CHANNEL}'")
    async for msg in pubsub.listen():
        if msg["type"] == "message":
            data = msg["data"]
            if isinstance(data, bytes):
                data = data.decode()
            await manager.broadcast(data)


# ── App lifespan ───────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    setup_checkpointer()
    setup_logging()
    # Ensure healing_events table exists
    from db.connection import engine
    from db.models import Base, HealingEvent
    Base.metadata.create_all(engine, checkfirst=True)

    # Setup skill library and evolution tables
    try:
        from services.skill_library import setup_skills_table
        setup_skills_table()
        print("✓ Evolution tables ready")
    except Exception as e:
        print(f"  ⚠ Evolution tables setup: {e}")

    # Setup self-play table
    try:
        from services.self_play import setup_self_play_table
        setup_self_play_table()
    except Exception as e:
        print(f"  ⚠ Self-play table setup: {e}")

    # Clean stale healing events from prior crashes
    with SessionLocal() as db:
        stale = db.query(HealingEvent).filter(
            HealingEvent.status.notin_(["resolved", "failed"])
        ).all()
        for ev in stale:
            ev.status = "failed"
        if stale:
            db.commit()
            print(f"  Cleaned {len(stale)} stale healing events from prior run")

    ws_task = asyncio.create_task(redis_to_ws())
    # Start watchdog health-check loop
    from services.watchdog import watchdog_loop
    wd_task = asyncio.create_task(watchdog_loop())
    # Start self-play scheduler
    from services.self_play_scheduler import self_play_loop
    sp_task = asyncio.create_task(self_play_loop())
    # Start idle app cleanup scheduler
    from services.app_cleanup import app_cleanup_loop
    cleanup_task = asyncio.create_task(app_cleanup_loop())
    yield
    ws_task.cancel()
    wd_task.cancel()
    sp_task.cancel()
    cleanup_task.cancel()


app = FastAPI(title="Pixel Village API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(tools_router)
app.include_router(apps_router)
app.include_router(healing_router)
app.include_router(evolution_router)
app.include_router(a2a_router)

setup_otel(app)


@app.get("/metrics")
def prometheus_metrics():
    data, content_type = metrics_response()
    return Response(content=data, media_type=content_type)

# ── WebSocket ──────────────────────────────────────────────────────────────
@app.websocket("/ws")
async def ws_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    # Send current agent list immediately on connect
    try:
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text(json.dumps({"type": "pong"}))
    except WebSocketDisconnect:
        manager.disconnect(websocket)


# ── Request models ─────────────────────────────────────────────────────────
class CreateAgentReq(BaseModel):
    role: str
    goal: str
    name: Optional[str] = None
    parent_id: Optional[str] = None


class ChatReq(BaseModel):
    message: str


class SpawnReq(BaseModel):
    role: str
    goal: str
    reason: Optional[str] = ""
    parent_id: Optional[str] = None
    name: Optional[str] = None


# ── Endpoints ──────────────────────────────────────────────────────────────
@app.get("/health")
def health():
    return {"status": "ok", "service": "pixel-village-api"}


def _check_spawn_limits(db: Session):
    active_count = db.query(Agent).filter(Agent.is_active == True).count()
    if active_count >= MAX_ACTIVE_AGENTS:
        raise HTTPException(
            status_code=429,
            detail=f"Agent cap reached ({MAX_ACTIVE_AGENTS} active agents). Deactivate an agent first.",
        )
    cutoff = datetime.utcnow() - timedelta(hours=1)
    recent_spawns = db.query(SpawnEvent).filter(SpawnEvent.spawned_at >= cutoff).count()
    if recent_spawns >= MAX_SPAWNS_PER_HOUR:
        raise HTTPException(
            status_code=429,
            detail=f"Global spawn rate limit: {MAX_SPAWNS_PER_HOUR} spawns/hour reached. Try again later.",
        )


@app.post("/agents", status_code=201)
def create_agent_ep(req: CreateAgentReq, db: Session = Depends(get_db)):
    """Manually create an agent (used to create the founder/first agent)."""
    _check_spawn_limits(db)
    try:
        agent = create_agent(
            db=db, role=req.role, goal=req.goal,
            name=req.name, parent_id=req.parent_id,
        )
        publish_event("AGENT_SPAWNED", {
            "agent_id": agent.agent_id,
            "name": agent.name,
            "role": agent.role,
            "goal": agent.goal,
            "parent_id": req.parent_id,
        })
        return {
            "agent_id": agent.agent_id,
            "name": agent.name,
            "role": agent.role,
            "goal": agent.goal,
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/agents")
def list_agents_ep(db: Session = Depends(get_db)):
    """List all active agents."""
    agents = list_agents(db)
    return [
        {
            "agent_id": a.id,
            "name": a.name,
            "role": a.role,
            "goal": a.goal,
            "parent_id": a.parent_id,
            "memory_namespace": a.memory_namespace,
            "created_at": a.created_at.isoformat(),
        }
        for a in agents
    ]


@app.post("/agents/{agent_id}/chat")
def chat_ep(agent_id: str, req: ChatReq, db: Session = Depends(get_db)):
    """Send a message to an agent. It may respond and/or spawn new agents."""
    agent = get_agent(agent_id) or load_agent_from_db(db, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    # Track last LLM call time in Redis (for GPU idle shutdown)
    try:
        import redis as syncredis
        r = syncredis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379"))
        r.set("llm:last_call_ts", int(time.time()))
    except Exception:
        pass

    result = agent.chat_and_spawn(req.message, db=db, parent_id=agent_id)

    # Archive conversation for idea search
    tools_summary = ", ".join(tc.get("tool", "") for tc in result.get("tool_calls", []))
    archive_content = (
        f"[{agent.name} ({agent.role})]\n"
        f"User: {req.message}\n"
        f"Agent: {result['response'][:1500]}"
    )
    if tools_summary:
        archive_content += f"\nTools used: {tools_summary}"
    try:
        save_memory(
            agent_id=agent_id,
            content=archive_content,
            tags=["conversation"],
            memory_type="conversation",
        )
    except Exception as e:
        print(f"  ⚠ Conversation archive failed: {e}")

    # Broadcast message event to WS clients
    publish_event("AGENT_MESSAGE", {
        "agent_id": agent_id,
        "name": agent.name,
        "message_preview": req.message[:100],
        "response_preview": result["response"][:150],
    })

    return result


@app.post("/spawn", status_code=201)
def spawn_ep(req: SpawnReq, db: Session = Depends(get_db)):
    """Directly spawn an agent (for testing or manual control)."""
    _check_spawn_limits(db)
    try:
        return spawn_agent(
            db=db, role=req.role, goal=req.goal,
            reason=req.reason, parent_id=req.parent_id, name=req.name,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/ideas/search")
def ideas_search_ep(
    q: str,
    agent_id: Optional[str] = None,
    limit: int = 10,
    db: Session = Depends(get_db),
):
    """Semantic search across all agent memories and conversations."""
    results = search_all_memories(query=q, limit=limit, agent_id=agent_id)
    # Enrich with agent names
    agents_map = {str(a.id): a.name for a in db.query(Agent).all()}
    for r in results:
        r["agent_name"] = agents_map.get(r["agent_id"], "Unknown")
    return {"query": q, "results": results}


@app.get("/deploy/cost-estimate")
def cost_estimate_ep():
    """Show estimated Cloud Run cost before deploying."""
    from tools.deployer import estimate_cost
    return estimate_cost()


@app.get("/spawn-tree")
def spawn_tree_ep(db: Session = Depends(get_db)):
    """Return full agent lineage as a tree."""
    events = db.query(SpawnEvent).all()
    agents_map = {a.id: a for a in db.query(Agent).all()}
    return {
        "events": [
            {
                "parent_id": e.parent_agent_id,
                "child_id": e.child_agent_id,
                "child_name": agents_map.get(e.child_agent_id, Agent()).name,
                "reason": e.reason,
                "spawned_at": e.spawned_at.isoformat(),
            }
            for e in events
        ]
    }


@app.get("/agents/{agent_id}")
def get_agent_ep(agent_id: str, db: Session = Depends(get_db)):
    """Get a single agent's details."""
    a = db.query(Agent).filter(Agent.id == agent_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Agent not found")
    return {
        "agent_id": a.id,
        "name": a.name,
        "role": a.role,
        "goal": a.goal,
        "parent_id": a.parent_id,
        "memory_namespace": a.memory_namespace,
        "created_at": a.created_at.isoformat(),
        "is_active": a.is_active,
    }


# ── Public app directory ──────────────────────────────────────────────────────

@app.get("/apps/public")
async def public_apps_page(request: Request):
    ngrok_domain = os.getenv("NGROK_DOMAIN", "")
    base = f"https://{ngrok_domain}" if ngrok_domain else str(request.base_url).rstrip("/")
    db = SessionLocal()
    try:
        apps = db.query(DeployedApp).filter_by(status="active").all()
    finally:
        db.close()
    rows = "".join(
        f'<tr><td>{a.app_name}</td><td>{a.description or ""}</td>'
        f'<td><a href="{base}/proxy/{a.app_name}/" target="_blank">{base}/proxy/{a.app_name}/</a></td>'
        f'<td>{str(a.created_at)[:19]}</td></tr>'
        for a in apps
    )
    return HTMLResponse(f"""<!doctype html><html><head><title>Pixel Village Apps</title>
<style>body{{font-family:monospace;padding:20px}}table{{border-collapse:collapse;width:100%}}
td,th{{border:1px solid #ccc;padding:8px;text-align:left}}th{{background:#2E4057;color:#fff}}</style></head>
<body><h1>Pixel Village — Deployed Apps</h1>
<table><tr><th>App</th><th>Description</th><th>Public URL</th><th>Deployed</th></tr>
{rows}</table></body></html>""")


# ── Cloud Run proxy — public access via ngrok tunnel ─────────────────────────

def _id_token(audience: str) -> str:
    try:
        r = _sp.run(["gcloud", "auth", "print-identity-token",
                     f"--audiences={audience}"],
                    capture_output=True, text=True, timeout=10)
        token = r.stdout.strip()
        if token and not token.startswith("ERROR"):
            return token
    except Exception:
        pass
    try:
        import urllib.request
        url = f"http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/identity?audience={audience}"
        req = urllib.request.Request(url, headers={"Metadata-Flavor": "Google"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.read().decode().strip()
    except Exception:
        return ""


@app.api_route("/proxy/{app_name}/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def proxy_app(app_name: str, path: str, request: Request):
    db = SessionLocal()
    try:
        record = db.query(DeployedApp).filter_by(app_name=app_name, status="active").first()
    finally:
        db.close()
    if not record:
        return Response(content=f"App '{app_name}' not found", status_code=404)
    target = record.url.rstrip("/") + "/" + path
    token = _id_token(record.url.rstrip("/"))
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    async with _httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        resp = await client.request(
            method=request.method, url=target,
            headers=headers, content=await request.body(),
            params=request.query_params,
        )
    return Response(content=resp.content, status_code=resp.status_code,
                    media_type=resp.headers.get("content-type", "text/html"))
