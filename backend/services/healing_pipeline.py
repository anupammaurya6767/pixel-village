import os
import json
import asyncio
from datetime import datetime, timezone

from db.connection import SessionLocal
from db.models import DeployedApp, HealingEvent
from tools.spawn_tool import publish_event

MAX_REPAIR_ATTEMPTS = int(os.getenv("MAX_REPAIR_ATTEMPTS", 3))


async def run_healing(event_id: str):
    db = SessionLocal()
    try:
        event = db.query(HealingEvent).filter_by(id=event_id).first()
        if not event:
            print(f"  ⚠ Healing: event {event_id} not found")
            return

        app = db.query(DeployedApp).filter_by(
            app_name=event.app_name, status="active"
        ).first()
        if not app:
            event.status = "failed"
            event.error_detail = (event.error_detail or "") + "\nApp not found in DB"
            db.commit()
            return

        # ── ANALYZE ──
        event.status = "analyzing"
        db.commit()

        publish_event("HEALING_ANALYZING", {
            "healing_event_id": str(event.id),
            "app_name": event.app_name,
            "error_type": event.error_type,
        })

        # Transient errors: just retry (restart the Cloud Run service)
        if event.error_type == "transient":
            await _handle_transient(event, app, db)
            return

        # Infra failure without source code: can't auto-fix
        if not app.source_code:
            event.status = "failed"
            event.error_detail = (event.error_detail or "") + "\nNo source code stored — cannot auto-repair"
            db.commit()
            publish_event("HEALING_FAILED", {
                "healing_event_id": str(event.id),
                "app_name": event.app_name,
                "reason": "no_source_code",
            })
            return

        # ── REPAIR LOOP (Reflexion pattern) ──
        for attempt in range(1, MAX_REPAIR_ATTEMPTS + 1):
            event.status = "repairing"
            event.repair_attempts = attempt
            db.commit()

            publish_event("HEALING_REPAIRING", {
                "healing_event_id": str(event.id),
                "app_name": event.app_name,
                "attempt": attempt,
            })

            # Run repair in thread pool (it calls LLM + Docker, both blocking)
            repair_result = await asyncio.get_event_loop().run_in_executor(
                None, _run_repair, event, app, attempt,
            )

            if not repair_result["success"]:
                print(f"  ⚠ Repair attempt {attempt} failed: {repair_result.get('error', 'unknown')}")
                if attempt == MAX_REPAIR_ATTEMPTS:
                    event.status = "failed"
                    event.error_detail = (event.error_detail or "") + f"\nAll {MAX_REPAIR_ATTEMPTS} repair attempts failed"
                    db.commit()
                    publish_event("HEALING_FAILED", {
                        "healing_event_id": str(event.id),
                        "app_name": event.app_name,
                        "reason": "max_attempts_exceeded",
                    })
                    return
                continue

            # ── JUDGE ──
            event.status = "judging"
            event.patch_code = repair_result["patched_code"]
            db.commit()

            publish_event("HEALING_JUDGING", {
                "healing_event_id": str(event.id),
                "app_name": event.app_name,
                "attempt": attempt,
            })

            verdict = await asyncio.get_event_loop().run_in_executor(
                None, _run_judge, app.source_code, repair_result, event,
            )
            event.judge_verdict = verdict

            if not verdict.get("approved", False):
                print(f"  ⚠ Judge rejected attempt {attempt}: {verdict.get('reasoning', '')[:100]}")
                db.commit()
                if attempt == MAX_REPAIR_ATTEMPTS:
                    event.status = "failed"
                    db.commit()
                    publish_event("HEALING_FAILED", {
                        "healing_event_id": str(event.id),
                        "app_name": event.app_name,
                        "reason": "judge_rejected",
                    })
                    return
                continue

            # ── DEPLOY ──
            event.status = "deploying"
            db.commit()

            publish_event("HEALING_DEPLOYING", {
                "healing_event_id": str(event.id),
                "app_name": event.app_name,
            })

            deploy_result = await asyncio.get_event_loop().run_in_executor(
                None, _run_deploy, app, repair_result["patched_code"],
            )

            if deploy_result["success"]:
                event.status = "resolved"
                event.resolved_at = datetime.now(timezone.utc)
                app.source_code = repair_result["patched_code"]
                app.url = deploy_result.get("url", app.url)
                app.image = deploy_result.get("image", app.image)
                db.commit()

                publish_event("HEALING_RESOLVED", {
                    "healing_event_id": str(event.id),
                    "app_name": event.app_name,
                    "attempt": attempt,
                    "confidence": verdict.get("confidence", 0),
                })

                # Save to knowledge base
                try:
                    from tools.memory import save_memory
                    save_memory(
                        agent_id=str(app.agent_id),
                        content=(
                            f"[Self-Healing] Fixed {event.app_name}: "
                            f"{repair_result.get('diagnosis', 'unknown error')} → "
                            f"{repair_result.get('fix_summary', 'patched')}. "
                            f"Judge confidence: {verdict.get('confidence', 0):.0%}"
                        ),
                        tags=["healing", "auto-fix"],
                        memory_type="healing",
                    )
                except Exception:
                    pass

                print(f"  ✅ Healed {event.app_name} on attempt {attempt}")
                return
            else:
                print(f"  ⚠ Deploy failed: {deploy_result.get('error', '')[:200]}")
                if attempt == MAX_REPAIR_ATTEMPTS:
                    event.status = "failed"
                    db.commit()
                    publish_event("HEALING_FAILED", {
                        "healing_event_id": str(event.id),
                        "app_name": event.app_name,
                        "reason": "deploy_failed",
                    })
                    return

    except Exception as e:
        print(f"  ⚠ Healing pipeline error: {e}")
        try:
            event = db.query(HealingEvent).filter_by(id=event_id).first()
            if event and event.status not in ("resolved", "failed"):
                event.status = "failed"
                event.error_detail = (event.error_detail or "") + f"\nPipeline error: {str(e)[:300]}"
                db.commit()
        except Exception:
            pass
    finally:
        db.close()


async def _handle_transient(event: HealingEvent, app: DeployedApp, db):
    import subprocess
    from tools.deployer import CR_REGION

    safe_name = app.app_name
    try:
        res = subprocess.run(
            ["gcloud", "run", "services", "update", safe_name,
             "--region", CR_REGION, "--quiet", "--format", "json"],
            capture_output=True, text=True, timeout=60,
        )
        if res.returncode == 0:
            event.status = "resolved"
            event.resolved_at = datetime.now(timezone.utc)
            event.judge_verdict = {"action": "restart", "reason": "transient error"}
            db.commit()
            publish_event("HEALING_RESOLVED", {
                "healing_event_id": str(event.id),
                "app_name": event.app_name,
                "action": "restart",
            })
            print(f"  ✅ Transient fix: restarted {safe_name}")
        else:
            event.status = "failed"
            db.commit()
    except Exception as e:
        event.status = "failed"
        event.error_detail = (event.error_detail or "") + f"\nRestart failed: {e}"
        db.commit()


def _run_repair(event: HealingEvent, app: DeployedApp, attempt: int) -> dict:
    from agents.repair_agent import repair
    return repair(
        app_name=app.app_name,
        source_code=app.source_code,
        language=app.language or "python",
        error_detail=event.error_detail or "",
        attempt=attempt,
    )


def _run_judge(original_code: str, repair_result: dict, event: HealingEvent) -> dict:
    from agents.judge_agent import judge
    return judge(
        original_code=original_code,
        patched_code=repair_result["patched_code"],
        error_detail=event.error_detail or "",
        test_result=repair_result.get("test_result", {}),
        app_name=event.app_name,
    )


def _run_deploy(app: DeployedApp, patched_code: str) -> dict:
    from tools.deployer import deploy_app
    return deploy_app(
        agent_id=str(app.agent_id),
        app_name=app.app_name,
        code=patched_code,
        language=app.language or "python",
        description=app.description or "",
    )
