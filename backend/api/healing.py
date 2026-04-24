import asyncio
from typing import Optional
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from db.connection import get_db, SessionLocal
from db.models import HealingEvent, DeployedApp

router = APIRouter(prefix="/healing", tags=["healing"])


@router.get("/events")
def list_healing_events(
    status: Optional[str] = None,
    app_name: Optional[str] = None,
    limit: int = 20,
    db: Session = Depends(get_db),
):
    q = db.query(HealingEvent).order_by(HealingEvent.created_at.desc())
    if status:
        q = q.filter(HealingEvent.status == status)
    if app_name:
        q = q.filter(HealingEvent.app_name == app_name)
    events = q.limit(limit).all()
    return [
        {
            "id": str(e.id),
            "app_name": e.app_name,
            "error_type": e.error_type,
            "error_detail": (e.error_detail or "")[:300],
            "status": e.status,
            "repair_attempts": e.repair_attempts,
            "judge_verdict": e.judge_verdict,
            "resolved_at": str(e.resolved_at) if e.resolved_at else None,
            "created_at": str(e.created_at),
        }
        for e in events
    ]


@router.get("/events/{event_id}")
def get_healing_event(event_id: str, db: Session = Depends(get_db)):
    e = db.query(HealingEvent).filter_by(id=event_id).first()
    if not e:
        raise HTTPException(404, "Healing event not found")
    return {
        "id": str(e.id),
        "app_name": e.app_name,
        "error_type": e.error_type,
        "error_detail": e.error_detail,
        "status": e.status,
        "repair_attempts": e.repair_attempts,
        "patch_code": e.patch_code,
        "judge_verdict": e.judge_verdict,
        "resolved_at": str(e.resolved_at) if e.resolved_at else None,
        "created_at": str(e.created_at),
    }


class TriggerRequest(BaseModel):
    app_name: str
    error_detail: Optional[str] = "Manually triggered healing"


@router.post("/trigger", status_code=201)
async def trigger_healing(req: TriggerRequest, db: Session = Depends(get_db)):
    app = db.query(DeployedApp).filter_by(app_name=req.app_name, status="active").first()
    if not app:
        raise HTTPException(404, f"App '{req.app_name}' not found or not active")

    # Check for existing active healing
    existing = db.query(HealingEvent).filter(
        HealingEvent.app_name == req.app_name,
        HealingEvent.status.notin_(["resolved", "failed"]),
    ).first()
    if existing:
        raise HTTPException(409, f"Healing already in progress for '{req.app_name}' (status: {existing.status})")

    event = HealingEvent(
        app_name=req.app_name,
        error_type="code_bug",
        error_detail=req.error_detail,
        status="detected",
    )
    db.add(event)
    db.commit()
    event_id = str(event.id)

    # Trigger async
    from services.healing_pipeline import run_healing
    asyncio.create_task(run_healing(event_id))

    return {"healing_event_id": event_id, "status": "detected", "message": "Healing pipeline triggered"}


@router.get("/status")
def healing_status(db: Session = Depends(get_db)):
    total = db.query(HealingEvent).count()
    resolved = db.query(HealingEvent).filter_by(status="resolved").count()
    failed = db.query(HealingEvent).filter_by(status="failed").count()
    active = db.query(HealingEvent).filter(
        HealingEvent.status.notin_(["resolved", "failed"])
    ).count()
    active_apps = db.query(DeployedApp).filter_by(status="active").count()

    return {
        "total_events": total,
        "resolved": resolved,
        "failed": failed,
        "active_healings": active,
        "monitored_apps": active_apps,
        "success_rate": round(resolved / total * 100, 1) if total > 0 else 0,
    }
