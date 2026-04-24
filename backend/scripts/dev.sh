#!/usr/bin/env bash
# scripts/dev.sh
# One command: starts docker services + FastAPI in reload mode.
# Usage: ./scripts/dev.sh
set -e

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# ── colours ───────────────────────────────────────────────────────────────
GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'
log()  { echo -e "${GREEN}[dev]${NC} $*"; }
warn() { echo -e "${YELLOW}[dev]${NC} $*"; }
err()  { echo -e "${RED}[dev]${NC} $*"; exit 1; }

# ── prereqs ───────────────────────────────────────────────────────────────
command -v docker   >/dev/null || err "Docker not found. Install Docker Desktop."
command -v python3  >/dev/null || err "python3 not found."

# ── .env check ────────────────────────────────────────────────────────────
if [ ! -f .env ]; then
  warn ".env not found — copying from .env.example"
  cp .env.example .env
  warn "Edit .env now if you need to change LLM_BASE_URL, then re-run."
fi

# ── virtualenv ────────────────────────────────────────────────────────────
if [ ! -d .venv ]; then
  log "Creating virtualenv..."
  python3 -m venv .venv
fi
source .venv/bin/activate
log "Virtualenv active: $(python --version)"

# ── install deps (only if pyproject.toml changed) ─────────────────────────
pip install -e . --quiet

# ── docker services ───────────────────────────────────────────────────────
log "Starting PostgreSQL + Redis via docker-compose..."
docker compose up -d

log "Waiting for Postgres to be ready..."
until docker exec village-postgres pg_isready -U village_user -d village -q 2>/dev/null; do
  sleep 1
done
log "PostgreSQL ready ✓"

log "Waiting for Redis to be ready..."
until docker exec village-redis redis-cli ping 2>/dev/null | grep -q PONG; do
  sleep 1
done
log "Redis ready ✓"

# ── init DB ────────────────────────────────────────────────────────────────
log "Initialising DB tables..."
python3 -c "
from db.connection import init_db
from db.checkpointer import setup_checkpointer
init_db()
setup_checkpointer()
"

# ── start FastAPI ──────────────────────────────────────────────────────────
log "Starting FastAPI on http://localhost:8080"
log "Docs at: http://localhost:8080/docs"
log "Press Ctrl+C to stop\n"

PYTHONPATH="$ROOT" uvicorn api.main:app \
  --host 0.0.0.0 \
  --port 8080 \
  --reload \
  --reload-dir "$ROOT"
