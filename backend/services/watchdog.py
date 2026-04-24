import os
import asyncio
import json
import subprocess
import time
from datetime import datetime, timezone

import httpx

from db.connection import SessionLocal
from db.models import DeployedApp, HealingEvent
from tools.spawn_tool import publish_event

CHECK_INTERVAL = int(os.getenv("WATCHDOG_INTERVAL", 60))
PROBE_TIMEOUT = int(os.getenv("WATCHDOG_PROBE_TIMEOUT", 10))
MAX_CONSECUTIVE_FAILURES = int(os.getenv("WATCHDOG_MAX_FAILURES", 2))
GCP_PROJECT = os.getenv("GCP_PROJECT_ID", "YOUR_GCP_PROJECT")
GCP_REGION = os.getenv("GCP_REGION", "asia-southeast1")

_failure_counts: dict[str, int] = {}


def _fetch_cloud_run_logs(app_name: str, limit: int = 10) -> str:
    try:
        result = subprocess.run(
            ["gcloud", "logging", "read",
             f'resource.type="cloud_run_revision" AND resource.labels.service_name="{app_name}" AND severity>=ERROR',
             f"--project={GCP_PROJECT}", f"--limit={limit}",
             "--format=value(textPayload,jsonPayload.message)"],
            capture_output=True, text=True, timeout=15,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()[:2000]
    except Exception:
        pass
    return ""


def _classify_error(status_code: int, body: str) -> str:
    if status_code == 503 or status_code == 429:
        return "transient"
    if status_code == 500:
        if any(kw in body.lower() for kw in ["import", "syntax", "name", "attribute", "type", "index"]):
            return "code_bug"
        return "infra_failure"
    if status_code == 502 or status_code == 504:
        return "infra_failure"
    if status_code == 404:
        return "infra_failure"
    return "code_bug"


async def _probe_app(client: httpx.AsyncClient, app: DeployedApp) -> dict | None:
    url = app.url.rstrip("/") + "/"
    try:
        # Cloud Run apps need an identity token for authenticated access
        from api.main import _id_token
        token = _id_token(app.url.rstrip("/"))
        headers = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"

        resp = await client.get(url, headers=headers, follow_redirects=True)
        if resp.status_code >= 500:
            body = resp.text[:2000]
            logs = _fetch_cloud_run_logs(app.app_name)
            combined = f"{body}\n{logs}" if logs else body
            error_type = _classify_error(resp.status_code, combined)
            detail = f"HTTP {resp.status_code}: {body[:500]}"
            if logs:
                detail += f"\n\nCloud Run logs:\n{logs[:1000]}"
            return {
                "app_name": app.app_name,
                "status_code": resp.status_code,
                "error_type": error_type,
                "error_detail": detail,
            }
        # Healthy — reset failure counter
        _failure_counts.pop(app.app_name, None)
        return None
    except httpx.TimeoutException:
        return {
            "app_name": app.app_name,
            "status_code": 0,
            "error_type": "infra_failure",
            "error_detail": f"Timeout after {PROBE_TIMEOUT}s",
        }
    except Exception as e:
        return {
            "app_name": app.app_name,
            "status_code": 0,
            "error_type": "infra_failure",
            "error_detail": str(e)[:500],
        }


async def _check_all_apps():
    db = SessionLocal()
    try:
        apps = db.query(DeployedApp).filter_by(status="active").all()
        # Only monitor apps that have source_code — can't repair without it
        apps = [a for a in apps if a.source_code]
        if not apps:
            return

        async with httpx.AsyncClient(timeout=PROBE_TIMEOUT) as client:
            results = await asyncio.gather(
                *[_probe_app(client, app) for app in apps],
                return_exceptions=True,
            )

        for result in results:
            if result is None or isinstance(result, Exception):
                continue

            app_name = result["app_name"]
            _failure_counts[app_name] = _failure_counts.get(app_name, 0) + 1

            if _failure_counts[app_name] < MAX_CONSECUTIVE_FAILURES:
                print(f"  ⚠ Watchdog: {app_name} failed ({_failure_counts[app_name]}/{MAX_CONSECUTIVE_FAILURES}), waiting...")
                continue

            # Check if there's already an active healing event for this app
            existing = db.query(HealingEvent).filter(
                HealingEvent.app_name == app_name,
                HealingEvent.status.notin_(["resolved", "failed"]),
            ).first()
            if existing:
                continue

            # Cooldown: skip if the app failed healing in the last 10 minutes
            from sqlalchemy import desc
            recent_fail = db.query(HealingEvent).filter(
                HealingEvent.app_name == app_name,
                HealingEvent.status == "failed",
            ).order_by(desc(HealingEvent.created_at)).first()
            if recent_fail:
                age = (datetime.now(timezone.utc) - recent_fail.created_at.replace(tzinfo=timezone.utc)).total_seconds()
                if age < 600:
                    continue

            # Create healing event
            event = HealingEvent(
                app_name=app_name,
                error_type=result["error_type"],
                error_detail=result["error_detail"],
                status="detected",
            )
            db.add(event)
            db.commit()

            print(f"  🚨 Watchdog: {app_name} — {result['error_type']} detected, healing event created")

            publish_event("HEALING_DETECTED", {
                "app_name": app_name,
                "error_type": result["error_type"],
                "error_detail": result["error_detail"][:200],
                "healing_event_id": str(event.id),
            })

            # Trigger healing pipeline asynchronously
            asyncio.create_task(_trigger_healing(str(event.id)))

    except Exception as e:
        print(f"  ⚠ Watchdog check failed: {e}")
    finally:
        db.close()


async def _trigger_healing(event_id: str):
    try:
        from services.healing_pipeline import run_healing
        await run_healing(event_id)
    except Exception as e:
        print(f"  ⚠ Healing pipeline failed for {event_id}: {e}")


async def watchdog_loop():
    print(f"✓ Watchdog started (interval={CHECK_INTERVAL}s, max_failures={MAX_CONSECUTIVE_FAILURES})")
    while True:
        try:
            await _check_all_apps()
        except Exception as e:
            print(f"  ⚠ Watchdog loop error: {e}")
        await asyncio.sleep(CHECK_INTERVAL)
