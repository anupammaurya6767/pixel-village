from fastapi import APIRouter, HTTPException
from db.models import DeployedApp
from db.connection import SessionLocal
from tools.deployer import delete_app as _delete_cloud_run_service
from datetime import datetime, timezone

router = APIRouter(prefix="/apps", tags=["apps"])


@router.get("")
def list_apps():
    db = SessionLocal()
    try:
        apps = db.query(DeployedApp).filter_by(status="active").order_by(
            DeployedApp.created_at.desc()
        ).all()
        return [
            {"id": str(a.id), "agent_id": str(a.agent_id), "app_name": a.app_name,
             "description": a.description, "url": a.url, "language": a.language,
             "created_at": str(a.created_at)}
            for a in apps
        ]
    finally:
        db.close()


@router.delete("/{app_id}")
def delete_app(app_id: str):
    db = SessionLocal()
    try:
        app = db.query(DeployedApp).filter_by(id=app_id).first()
        if not app:
            raise HTTPException(404, "App not found")
        _delete_cloud_run_service(app.app_name)
        app.status     = "deleted"
        app.deleted_at = datetime.now(timezone.utc)
        db.commit()
        return {"deleted": True, "app_name": app.app_name}
    finally:
        db.close()
