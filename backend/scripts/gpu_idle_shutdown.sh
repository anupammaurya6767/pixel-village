#!/usr/bin/env bash
# scripts/gpu_idle_shutdown.sh
# Installed as a cron job on orchestrator-vm.
# Stops the GPU VM if no LLM calls in the last 30 minutes.
#
# Cron entry (run: crontab -e on orchestrator-vm):
# */30 * * * * /home/YOUR_USER/village/scripts/gpu_idle_shutdown.sh >> /home/YOUR_USER/village/logs/gpu_idle.log 2>&1

GPU_VM="gpu-vm"
ZONE="asia-southeast1-b"
PROJECT="YOUR_GCP_PROJECT"
REDIS_URL="redis://localhost:6379"
IDLE_MINUTES=30

echo "[$(date)] Checking GPU idle status..."

# Get last LLM call timestamp from Redis
LAST_TS=$(redis-cli -u "$REDIS_URL" GET "llm:last_call_ts" 2>/dev/null)

if [ -z "$LAST_TS" ]; then
  echo "No LLM calls recorded yet — leaving GPU running"
  exit 0
fi

NOW=$(date +%s)
ELAPSED=$(( (NOW - LAST_TS) / 60 ))
echo "Last LLM call: ${ELAPSED} min ago (threshold: ${IDLE_MINUTES} min)"

if [ "$ELAPSED" -ge "$IDLE_MINUTES" ]; then
  # Check if VM is actually running before trying to stop
  STATUS=$(gcloud compute instances describe "$GPU_VM" \
    --zone="$ZONE" --project="$PROJECT" \
    --format="value(status)" 2>/dev/null)

  if [ "$STATUS" = "RUNNING" ]; then
    echo "GPU idle for ${ELAPSED} min — stopping VM to save credits"
    gcloud compute instances stop "$GPU_VM" \
      --zone="$ZONE" --project="$PROJECT" --quiet
    echo "GPU VM stopped at $(date)"

    # Publish event to Redis so village UI can show "GPU offline"
    redis-cli -u "$REDIS_URL" PUBLISH "village:events" \
      '{"type":"GPU_OFFLINE","data":{"reason":"idle_shutdown"}}'
  else
    echo "GPU VM already stopped (status=$STATUS)"
  fi
else
  echo "GPU active — leaving running"
fi
