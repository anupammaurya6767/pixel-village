from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
import os
from datetime import datetime, timezone

from tools.search import web_search
from tools.browser import scrape_url
from tools.executor import execute_code
from tools.files import write_file, read_file, list_files
from tools.memory import save_memory, search_memories
from tools.deployer import deploy_app as _deploy_app
from db.models import DeployedApp
from db.connection import SessionLocal
from tools.spawn_tool import publish_event

MAX_DEPLOYED_APPS     = int(os.getenv("MAX_DEPLOYED_APPS", "10"))
MAX_DEPLOYS_PER_AGENT = int(os.getenv("MAX_DEPLOYS_PER_AGENT_PER_DAY", "2"))

router = APIRouter(prefix='/tools', tags=['tools'])


# ── Deploy ────────────────────────────────────────────────────────────────────

class DeployRequest(BaseModel):
    agent_id:    str
    app_name:    str
    code:        str
    language:    str = "python"
    description: str = ""

@router.post("/deploy")
async def deploy(req: DeployRequest):
    # Rate limits
    db = SessionLocal()
    try:
        total_apps = db.query(DeployedApp).filter_by(status="active").count()
        if total_apps >= MAX_DEPLOYED_APPS:
            raise HTTPException(400, f"Village app limit reached ({MAX_DEPLOYED_APPS}).")
        today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0)
        agent_today = db.query(DeployedApp).filter(
            DeployedApp.agent_id == req.agent_id,
            DeployedApp.created_at >= today_start
        ).count()
        if agent_today >= MAX_DEPLOYS_PER_AGENT:
            raise HTTPException(429, f"Agent deploy limit ({MAX_DEPLOYS_PER_AGENT}/day) reached.")
    finally:
        db.close()

    # Run deploy pipeline
    result = _deploy_app(
        agent_id=req.agent_id,
        app_name=req.app_name,
        code=req.code,
        language=req.language,
        description=req.description,
    )
    if not result["success"]:
        raise HTTPException(500, detail=result["error"])

    # Persist to DB
    db = SessionLocal()
    try:
        existing = db.query(DeployedApp).filter(
            DeployedApp.app_name == result["app_name"]
        ).first()

        if existing:
            existing.agent_id = req.agent_id
            existing.description = req.description
            existing.language = req.language
            existing.url = result["url"]
            existing.image = result["image"]
            existing.status = "active"
            existing.source_code = req.code
        else:
            app = DeployedApp(
                agent_id=req.agent_id,
                app_name=result["app_name"],
                description=req.description,
                language=req.language,
                url=result["url"],
                image=result["image"],
                status="active",
                source_code=req.code,
            )
            db.add(app)

        db.commit()

    finally:
        db.close()

    ngrok_domain = os.getenv("NGROK_DOMAIN", "")
    public_url = (f"https://{ngrok_domain}/proxy/{result['app_name']}/" if ngrok_domain else result["url"])
    result["public_url"] = public_url

    try:
        from tools.memory import save_memory
        save_memory(
            agent_id=req.agent_id,
            content=f"Deployed app '{result['app_name']}' — public URL: {public_url}",
        )
    except Exception:
        pass

    publish_event("BUILDING_DEPLOYED", {
        "agent_id": req.agent_id,
        "app_name": result["app_name"],
        "url": result["url"],
        "public_url": public_url,
        "description": req.description,
    })

    return result


# ── Memory ────────────────────────────────────────────────────────────────────

class SaveMemoryRequest(BaseModel):
    agent_id: str
    content: str
    tags: Optional[list] = None

class SearchMemoryRequest(BaseModel):
    agent_id: str
    query: str
    limit: int = 5

@router.post('/memory/save')
async def memory_save(req: SaveMemoryRequest):
    return save_memory(req.agent_id, req.content, req.tags)

@router.post('/memory/search')
async def memory_search(req: SearchMemoryRequest):
    return search_memories(req.agent_id, req.query, req.limit)


# ── Files ─────────────────────────────────────────────────────────────────────

class WriteFileRequest(BaseModel):
    agent_id: str
    filename: str
    content: str

class ReadFileRequest(BaseModel):
    agent_id: str
    filename: str

@router.post('/files/write')
async def file_write(req: WriteFileRequest):
    return write_file(req.agent_id, req.filename, req.content)

@router.post('/files/read')
async def file_read(req: ReadFileRequest):
    return read_file(req.agent_id, req.filename)

@router.get('/files/{agent_id}')
async def files_list(agent_id: str):
    return list_files(agent_id)


# ── Execute ───────────────────────────────────────────────────────────────────

class ExecuteRequest(BaseModel):
    code: str
    language: str = 'python'
    agent_id: Optional[str] = None

@router.post('/execute')
async def execute(req: ExecuteRequest):
    try:
        return execute_code(code=req.code, language=req.language, agent_id=req.agent_id)
    except Exception as e:
        raise HTTPException(500, detail=str(e))


# ── Browse ────────────────────────────────────────────────────────────────────

class BrowseRequest(BaseModel):
    url: str
    wait_for_selector: Optional[str] = None
    extract_text: bool = True
    agent_id: Optional[str] = None

@router.post('/browse')
async def browse(req: BrowseRequest):
    try:
        return scrape_url(url=req.url, wait_for_selector=req.wait_for_selector, extract_text=req.extract_text)
    except Exception as e:
        raise HTTPException(500, detail=str(e))


# ── Search ────────────────────────────────────────────────────────────────────

class SearchRequest(BaseModel):
    query: str
    max_results: int = 5
    search_depth: str = 'basic'
    agent_id: Optional[str] = None

@router.post('/search')
async def search(req: SearchRequest):
    try:
        return web_search(query=req.query, max_results=req.max_results,
                          search_depth=req.search_depth, agent_id=req.agent_id)
    except Exception as e:
        raise HTTPException(500, detail=str(e))
