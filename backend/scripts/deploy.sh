#!/usr/bin/env bash
# scripts/deploy.sh
# Pushes local code to orchestrator-vm and restarts the API service.
#
# Prerequisites:
#   - SSH key configured for orchestrator-vm
#   - gcloud auth configured locally
#   - village-api.service installed on VM (script installs it if missing)
#
# Usage:
#   ./scripts/deploy.sh                        # deploy to production VM
#   ./scripts/deploy.sh --dry-run              # show what would be pushed
set -e

# ── Config — edit these ────────────────────────────────────────────────────
VM_NAME="orchestrator-vm"
ZONE="asia-southeast1-b"
PROJECT="YOUR_GCP_PROJECT"
REMOTE_USER="$(whoami)"           # usually your GCP username
REMOTE_DIR="/home/$REMOTE_USER/village"
SERVICE_NAME="village-api"

# ── Helpers ────────────────────────────────────────────────────────────────
GREEN='\033[0;32m'; YELLOW='\033[1;33m'; CYAN='\033[0;36m'; NC='\033[0m'
log()  { echo -e "${GREEN}[deploy]${NC} $*"; }
info() { echo -e "${CYAN}[deploy]${NC} $*"; }
warn() { echo -e "${YELLOW}[deploy]${NC} $*"; }

DRY_RUN=false
[[ "$1" == "--dry-run" ]] && DRY_RUN=true && warn "DRY RUN — no changes will be made"

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# ── Step 1: make sure we can reach the VM ─────────────────────────────────
log "Checking SSH access to $VM_NAME..."
gcloud compute ssh "$VM_NAME" \
  --zone="$ZONE" \
  --project="$PROJECT" \
  --command="echo 'SSH OK'" \
  --quiet

# ── Step 2: rsync code (exclude dev-only files) ───────────────────────────
log "Syncing code to $VM_NAME:$REMOTE_DIR ..."

RSYNC_CMD=(
  rsync -avz --progress
  --exclude='.venv/'
  --exclude='__pycache__/'
  --exclude='*.pyc'
  --exclude='.env'           # NEVER push .env — VM has its own
  --exclude='.git/'
  --exclude='docker-compose.yml'   # not needed on VM
  --exclude='scripts/dev.sh'       # local-only
  --exclude='logs/'
  --exclude='*.egg-info/'
  "$ROOT/"
)

if $DRY_RUN; then
  "${RSYNC_CMD[@]}" --dry-run \
    -e "gcloud compute ssh $VM_NAME --zone=$ZONE --project=$PROJECT -- -A" \
    "$REMOTE_USER@$VM_NAME:$REMOTE_DIR/"
  exit 0
fi

"${RSYNC_CMD[@]}" \
  -e "gcloud compute ssh $VM_NAME --zone=$ZONE --project=$PROJECT -- -A" \
  "$REMOTE_USER@$VM_NAME:$REMOTE_DIR/"

log "Code synced ✓"

# ── Step 3: on the VM — install deps + restart service ────────────────────
log "Running remote setup on $VM_NAME..."

gcloud compute ssh "$VM_NAME" \
  --zone="$ZONE" \
  --project="$PROJECT" \
  --command="
    set -e
    cd $REMOTE_DIR

    # Create venv if missing
    if [ ! -d .venv ]; then
      echo '[remote] Creating virtualenv...'
      python3.11 -m venv .venv 2>/dev/null || python3 -m venv .venv
    fi

    source .venv/bin/activate
    echo '[remote] Installing dependencies...'
    pip install -e . --quiet

    # Init DB (idempotent)
    echo '[remote] Initialising DB...'
    PYTHONPATH=$REMOTE_DIR python3 -c '
from db.connection import init_db
from db.checkpointer import setup_checkpointer
init_db()
setup_checkpointer()
print(\"DB ready\")
'

    # Install systemd service if not present
    if [ ! -f /etc/systemd/system/village-api.service ]; then
      echo '[remote] Installing systemd service...'
      sudo tee /etc/systemd/system/village-api.service > /dev/null <<SERVICE
[Unit]
Description=Pixel Village API
After=network.target

[Service]
Type=simple
User=$REMOTE_USER
WorkingDirectory=$REMOTE_DIR
Environment=PATH=$REMOTE_DIR/.venv/bin
ExecStart=$REMOTE_DIR/.venv/bin/uvicorn api.main:app --host 0.0.0.0 --port 8080
Restart=always
RestartSec=5
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
SERVICE
      sudo systemctl daemon-reload
      sudo systemctl enable village-api
    fi

    # Restart API
    echo '[remote] Restarting village-api service...'
    sudo systemctl restart village-api
    sleep 3
    sudo systemctl status village-api --no-pager
  "

log ""
log "✅ Deploy complete!"
log ""
log "API is live at: http://\$(gcloud compute instances describe $VM_NAME --zone=$ZONE --project=$PROJECT --format='get(networkInterfaces[0].accessConfigs[0].natIP)'):8080"
log "Health check:   curl http://<VM_IP>:8080/health"
log "Logs:           gcloud compute ssh $VM_NAME --zone=$ZONE -- journalctl -u village-api -f"
