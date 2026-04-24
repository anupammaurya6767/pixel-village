#!/usr/bin/env python3
"""
GPU idle auto-shutdown — runs on orchestrator VM via cron.

Checks Redis llm:last_call_ts. If no LLM call in the last 30 minutes,
stops the GPU VM to save cost. The chat endpoint sets this key on every call.

Cron entry (every 10 min):
  */10 * * * * /usr/bin/python3 /home/tanjiro/Agent-village/scripts/gpu_idle_shutdown.py >> /tmp/gpu-idle.log 2>&1
"""

import os
import sys
import time
import subprocess

import redis
from dotenv import load_dotenv

load_dotenv()

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
IDLE_THRESHOLD = int(os.getenv("GPU_IDLE_MINUTES", "30")) * 60
GPU_VM_NAME = os.getenv("GPU_VM_NAME", "gpu-vm")
GPU_VM_ZONE = os.getenv("GPU_VM_ZONE", "asia-southeast1-b")
GCP_PROJECT = os.getenv("GCP_PROJECT", "YOUR_GCP_PROJECT")


def main():
    r = redis.from_url(REDIS_URL)

    last_call = r.get("llm:last_call_ts")
    if last_call is None:
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] No llm:last_call_ts key — assuming idle")
        idle_seconds = IDLE_THRESHOLD + 1
    else:
        idle_seconds = int(time.time()) - int(last_call)

    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] GPU idle for {idle_seconds}s (threshold={IDLE_THRESHOLD}s)")

    if idle_seconds < IDLE_THRESHOLD:
        return

    # Check if VM is already stopped
    result = subprocess.run(
        ["gcloud", "compute", "instances", "describe", GPU_VM_NAME,
         f"--zone={GPU_VM_ZONE}", f"--project={GCP_PROJECT}",
         "--format=value(status)"],
        capture_output=True, text=True, timeout=15,
    )
    status = result.stdout.strip()
    if status != "RUNNING":
        print(f"  GPU VM already {status}, skipping")
        return

    print(f"  Stopping GPU VM (idle {idle_seconds // 60}m)...")
    subprocess.run(
        ["gcloud", "compute", "instances", "stop", GPU_VM_NAME,
         f"--zone={GPU_VM_ZONE}", f"--project={GCP_PROJECT}", "--quiet"],
        timeout=120,
    )
    print("  GPU VM stopped")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] ERROR: {e}", file=sys.stderr)
        sys.exit(1)
