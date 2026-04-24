#!/usr/bin/env bash
# scripts/test.sh
# Runs all tests in sequence. Docker must be up (run scripts/dev.sh first).
# Usage: ./scripts/test.sh
set -e

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

source .venv/bin/activate 2>/dev/null || { python3 -m venv .venv && source .venv/bin/activate && pip install -e . -q; }

GREEN='\033[0;32m'; RED='\033[0;31m'; NC='\033[0m'

pass=0; fail=0

run_test() {
  local name="$1"; local file="$2"
  echo -e "\n${GREEN}▶ $name${NC}"
  if PYTHONPATH="$ROOT" python3 "$file"; then
    ((pass++))
  else
    echo -e "${RED}✗ $name FAILED${NC}"
    ((fail++))
  fi
}

run_test "DB + checkpointer"   tests/test_db.py
run_test "Agent smoke test"    tests/test_agent.py
run_test "Spawn flow"          tests/test_spawn.py
run_test "API endpoints"       tests/test_api.py

echo ""
echo "================================"
echo -e "  Passed: ${GREEN}$pass${NC}  Failed: ${RED}$fail${NC}"
echo "================================"

[ "$fail" -eq 0 ] || exit 1
