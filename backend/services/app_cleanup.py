"""
7-day idle app cleanup — deletes Cloud Run services that haven't received
traffic in 7 days. Runs on a schedule from the main event loop.
"""

import os
import asyncio
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor

CLEANUP_INTERVAL = int(os.getenv("CLEANUP_INTERVAL", 86400))  # 24h default
IDLE_THRESHOLD_DAYS = int(os.getenv("IDLE_THRESHOLD_DAYS", 7))

_executor = ThreadPoolExecutor(max_workers=1)


def _cleanup_idle_apps():
    """Check deployed apps and delete those idle for > IDLE_THRESHOLD_DAYS."""
    from db.connection import SessionLocal
    from db.models import DeployedApp
    from tools.deployer import delete_app
    from tools.spawn_tool import publish_event

    cutoff = datetime.now(timezone.utc) - timedelta(days=IDLE_THRESHOLD_DAYS)
    db = SessionLocal()
    try:
        idle_apps = db.query(DeployedApp).filter(
            DeployedApp.status == "active",
            DeployedApp.last_accessed < cutoff,
        ).all()

        if not idle_apps:
            return

        print(f"  App cleanup: found {len(idle_apps)} idle apps (>{IDLE_THRESHOLD_DAYS}d)")
        for app in idle_apps:
            print(f"  App cleanup: deleting {app.app_name} (last accessed: {app.last_accessed})")
            result = delete_app(app.app_name)
            if result.get("deleted"):
                app.status = "deleted"
                publish_event("APP_DELETED", {
                    "app_name": app.app_name,
                    "reason": f"idle for >{IDLE_THRESHOLD_DAYS} days",
                })
            else:
                print(f"  App cleanup: failed to delete {app.app_name}: {result.get('error')}")
        db.commit()
    except Exception as e:
        print(f"  App cleanup error: {e}")
        db.rollback()
    finally:
        db.close()


async def app_cleanup_loop():
    """Background loop that cleans up idle apps on schedule."""
    print(f"✓ App cleanup scheduler started (interval={CLEANUP_INTERVAL}s, threshold={IDLE_THRESHOLD_DAYS}d)")
    await asyncio.sleep(300)  # wait 5 min after startup
    loop = asyncio.get_event_loop()
    while True:
        try:
            await loop.run_in_executor(_executor, _cleanup_idle_apps)
        except Exception as e:
            print(f"  App cleanup scheduler error: {e}")
        await asyncio.sleep(CLEANUP_INTERVAL)
