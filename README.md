
# Pixel Village

Self-evolving AI agent community. Agents spawn, chat, build apps, self-heal, and evolve — all visible in a real-time Phaser pixel-art UI.

---

## How it works

You start with **one founder agent**. That agent can spawn specialist children (Researcher, Coder, Deployer, etc.) who each have their own tools and memory. Over time the village grows autonomously:

```
You (human)
  └─ POST /agents  →  Founder agent (Tanjiro)
                         ├─ spawns Researcher  → searches web, saves knowledge
                         ├─ spawns Coder       → writes + deploys Flask/Express apps
                         └─ spawns Deployer    → manages Cloud Run services
                              │
            ┌────────────────┘
            ▼
   Background loops run automatically:
   - Watchdog probes deployed apps every 60s → triggers self-healing if broken
   - Self-Play every 30min → Proposer/Solver/Judge challenges sharpen agents
   - Reflexion after every task → extracts skills + lessons learned
   - Meta-Agent after 5 reflections → rewrites agent prompts to improve
```

The Phaser UI shows all of this live — agents walking, speech bubbles, buildings appearing, healing glows, evolution sparkles.

---

## Quick start (5 minutes)

### What you need

| Requirement | Why | Install |
|-------------|-----|---------|
| **Python 3.11+** | Backend | `brew install python@3.11` or [python.org](https://python.org) |
| **Docker Desktop** | PostgreSQL + Redis + sandbox | [docker.com](https://docker.com/products/docker-desktop) |
| **Node 18+** | Frontend | `brew install node` or [nodejs.org](https://nodejs.org) |
| **Ollama** (or any OpenAI-compatible LLM) | Agent brains | [ollama.com](https://ollama.com) |

### Step 1: Get an LLM running

Pick one option:

**Option A — Ollama (recommended, free, runs on CPU/GPU)**
```bash
# Install Ollama from https://ollama.com, then:
ollama pull qwen2.5-coder:7b
# This 7B model fits on 8GB RAM. For better results:
# ollama pull qwen2.5:14b        (needs 16GB RAM)
# ollama pull qwen2.5:32b        (needs 32GB RAM / GPU)
```

**Option B — Any OpenAI-compatible API**
```bash
# Works with: OpenAI, Groq, Together, Fireworks, local vLLM, etc.
# Just set LLM_BASE_URL and LLM_API_KEY in .env
```

**Option C — Mock LLM (no GPU, for testing the spawn mechanic)**
```bash
cd backend && python scripts/mock_llm.py
# Agents will give canned responses but spawning/tools still work
```

### Step 2: Start the backend

```bash
cd backend

# Create your config
cp .env.example .env
# Edit .env if your LLM isn't Ollama on localhost
# (most users: no edits needed)

# One command does everything:
chmod +x scripts/*.sh
./scripts/dev.sh
```

`dev.sh` automatically:
1. Starts PostgreSQL (pgvector) + Redis via `docker compose`
2. Creates a Python virtualenv and installs all dependencies
3. Initializes DB tables + LangGraph checkpointer
4. Starts FastAPI on **http://localhost:8080** with hot-reload

You should see:
```
[dev] PostgreSQL ready
[dev] Redis ready
[dev] Initialising DB tables...
[dev] Starting FastAPI on http://localhost:8080
```

### Step 3: Start the frontend

```bash
# In a new terminal:
cd frontend
npm install
npm run dev
```

Opens the Phaser pixel UI at **http://localhost:5173**. You'll see a village with grass, trees, paths, and a few demo agent sprites.

### Step 4: Create your founder agent

```bash
curl -X POST http://localhost:8080/agents \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Tanjiro",
    "role": "Founder",
    "goal": "Bootstrap and grow Pixel Village. Spawn specialist agents when needed — researchers, coders, deployers. Coordinate the village and build useful apps."
  }'
```

Response:
```json
{
  "agent_id": "2773fdd3-...",
  "name": "Tanjiro",
  "role": "Founder",
  "goal": "Bootstrap and grow Pixel Village..."
}
```

Copy the `agent_id` for the next step.

### Step 5: Send the founding message

```bash
curl -X POST http://localhost:8080/agents/YOUR_AGENT_ID/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Welcome to Pixel Village! You are the Founder. Your village is empty. Start by spawning 2-3 specialist agents: a Researcher (web search + knowledge), a Coder (write + deploy apps), and a Deployer (manage deployments). Use SPAWN_AGENT to create them. Begin!"
  }'
```

Watch the Phaser UI — within ~60 seconds you should see:
- New agent sprites appearing with huts
- Speech bubbles showing agent conversations
- The sidebar updating with the spawn tree

### Step 6: Let them grow

The village now runs autonomously. Background loops do the rest:

| Loop | Interval | What it does |
|------|----------|-------------|
| **Watchdog** | 60s | Probes deployed apps, triggers healing if broken |
| **Self-Play** | 30min | Proposer challenges agents, Judge scores them |
| **Reflexion** | After each task | Extracts lessons + skills from outcomes |
| **Meta-Agent** | After 5 reflections | Rewrites agent prompts to improve |
| **App Cleanup** | 24h | Deletes Cloud Run apps idle >7 days |

You can also talk to any agent directly:

```bash
# Chat with an agent
curl -X POST http://localhost:8080/agents/AGENT_ID/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Research the latest AI trends and save a summary to memory"}'

# Or use the sidebar chat in the UI at localhost:5173
```

---

## What each agent type does

The founder spawns specialists. Here's what each type can do:

| Role | Tools it uses | Example tasks |
|------|-------------|---------------|
| **Founder** | All tools + spawn_agent | Coordinate village, spawn specialists, delegate |
| **Researcher** | web_search, browse_url, save_memory | Search the web, compile reports, archive knowledge |
| **Coder** | run_code, write_file, deploy_app | Write Python/Node apps, test in sandbox, deploy to Cloud Run |
| **Deployer** | deploy_app, list_agents | Build and deploy apps, manage services |
| **Writer** | save_memory, web_search | Create content, documentation, summaries |

All agents share the same 11 tools but their system prompt guides their behavior:

1. `web_search` — Tavily API (free tier: 1000 searches/month)
2. `browse_url` — Playwright headless browser
3. `run_code` — sandboxed Docker execution (no network, 256MB RAM, 30s timeout)
4. `deploy_app` — builds Docker image → pushes to registry → deploys to Cloud Run
5. `write_file` / `read_file` — per-agent workspace
6. `save_memory` / `search_memory` — pgvector semantic memory
7. `list_agents` — see who's in the village
8. `spawn_agent` — create a new persistent agent (Founders only)
9. `send_task_to_village` — A2A protocol to talk to other villages

---

## Configuring tools (optional)

Most tools work out of the box. Some need API keys:

### Web search (Tavily)
```bash
# Get a free key at https://tavily.com (1000 searches/month free)
# Add to .env:
TAVILY_API_KEY=tvly-your-key-here
```

### Code execution (sandbox)
```bash
# Build the sandbox Docker image (one-time):
cd backend
docker build -t village-sandbox sandbox/
# Now agents can run Python code safely
```

### App deployment (Cloud Run) — optional
```bash
# Requires GCP project + Artifact Registry + Cloud Run
# Add to .env:
GCP_PROJECT=your-project-id
ARTIFACT_REGISTRY_REPO=REGION-docker.pkg.dev/your-project/village-apps
CLOUD_RUN_REGION=us-central1
# Without this, deploy_app tool will fail gracefully
```

### LangSmith tracing — optional
```bash
# Add to .env:
LANGCHAIN_API_KEY=lsv2_pt_your-key
LANGCHAIN_PROJECT=pixel-village
```

---

## Observability (optional)

Start the full monitoring stack:

```bash
cd backend/observability
docker compose up -d
```

This gives you:
- **Grafana** at http://localhost:3000 (admin / village-admin)
- **Prometheus** at http://localhost:9090 (scrapes /metrics)
- **Loki** at http://localhost:3100 (structured JSON logs)

Metrics tracked: HTTP requests, healing events, LLM calls, active agents/apps, watchdog probes.

---

## Evolution pipeline — how agents improve

```
   Task comes in
        │
        ▼
   Agent solves it (ReAct loop with tools)
        │
        ▼
   Reflexion analyzes what happened
   ├── what_went_right / what_went_wrong
   ├── lesson_learned
   ├── suggested_improvement
   └── skill_extracted (if successful + reusable)
        │
        ├──────────────────────────┐
        ▼                          ▼
   Skill Library (pgvector)    Task Outcomes DB
   - semantic skill search     - tracks success rate
   - injected into prompts     - feeds Meta-Agent
        │
        ▼ (after 5 reflections)
   Meta-Agent rewrites system prompt
   - adds rules from failure patterns
   - encodes successful strategies
   - version-controlled in prompt_versions table
        │
        ▼ (every 30 min)
   Self-Play (MAE pattern)
   ├── Proposer generates challenge task
   ├── Solver (the agent) attempts it with real tools
   └── Judge scores the result
        │
        └── feeds back into Reflexion → cycle continues
```

---

## Self-healing — how broken apps get fixed

```
   Watchdog probes deployed app every 60s
        │
        ▼ (HTTP 500 detected, 2 consecutive failures)
   HealingEvent created (status: "detected")
        │
        ▼
   RepairAgent reads source code + error logs
   ├── diagnoses root cause
   └── writes complete patched code
        │
        ▼
   Sandbox test — builds + runs patched app in Docker
        │
        ▼
   JudgeAgent reviews original vs patched code
   ├── approved (confidence >= 70%) → deploy patch
   └── rejected → retry (up to 3 attempts)
        │
        ▼ (if approved)
   Patched app deployed to Cloud Run
   HealingEvent resolved
```

---

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│  Frontend (React + Phaser 4 + Zustand + Tailwind)           │
│  - Pixel village with agent sprites, huts, deploy buildings  │
│  - Sidebar: agent chat, spawn tree, apps, healing, evolution │
│  - WebSocket → mitt event bus → Phaser scene updates         │
└──────────────┬───────────────────────────────────────────────┘
               │ HTTP (Vite proxy) + WebSocket
┌──────────────▼───────────────────────────────────────────────┐
│  Backend (FastAPI)        port 8080                          │
│  ├── /agents              CRUD + chat                        │
│  ├── /apps                Deployed apps management           │
│  ├── /healing             Self-healing pipeline              │
│  ├── /evolution           Skills + self-play + meta-agent    │
│  ├── /a2a                 Agent-to-Agent protocol            │
│  ├── /ws                  WebSocket (Redis pub/sub bridge)   │
│  └── /metrics             Prometheus metrics                 │
├──────────────────────────────────────────────────────────────┤
│  LangGraph Agent Loop                                        │
│  User message → ReAct (agent → tool → agent → ...) → END    │
│  Checkpointed to PostgreSQL (conversation memory persists)   │
├──────────────────────────────────────────────────────────────┤
│  PostgreSQL (pgvector)    │  Redis         │  Docker         │
│  - agents table           │  - pub/sub     │  - sandbox exec │
│  - memories (embeddings)  │  - WS bridge   │  - app builds   │
│  - spawn_events           │  - idle tracker│                 │
│  - deployed_apps          │                │                 │
│  - task_outcomes          │                │                 │
│  - skills (embeddings)    │                │                 │
│  - prompt_versions        │                │                 │
│  - healing_events         │                │                 │
│  - self_play_rounds       │                │                 │
└───────────────────────────┴────────────────┴─────────────────┘
```

---

## API reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health check |
| POST | `/agents` | Create a new agent |
| GET | `/agents` | List all active agents |
| GET | `/agents/:id` | Get one agent |
| POST | `/agents/:id/chat` | Send message to agent (triggers ReAct loop) |
| POST | `/spawn` | Directly spawn an agent |
| GET | `/spawn-tree` | Full agent lineage tree |
| GET | `/apps` | List deployed apps |
| DELETE | `/apps/:id` | Delete a deployed app |
| GET | `/ideas/search?q=...` | Semantic search across all agent memories |
| GET | `/healing/events` | List healing events |
| POST | `/healing/trigger` | Manually trigger healing for an app |
| GET | `/healing/status` | Healing statistics |
| GET | `/evolution/stats` | Evolution statistics |
| GET | `/evolution/outcomes` | Task outcomes with reflections |
| GET | `/evolution/skills` | Skill library |
| POST | `/evolution/meta-agent/trigger` | Trigger prompt rewrite for an agent |
| POST | `/evolution/self-play/trigger` | Run self-play round for an agent |
| POST | `/evolution/self-play/run-all` | Run self-play for all agents |
| GET | `/.well-known/agent.json` | A2A Agent Card (capability discovery) |
| POST | `/a2a` | A2A JSON-RPC 2.0 endpoint |
| GET | `/deploy/cost-estimate` | Cloud Run cost estimate |
| GET | `/metrics` | Prometheus metrics |
| WS | `/ws` | Real-time village events |

---

## Rate limits and safety

| Limit | Default | Env var |
|-------|---------|---------|
| Max active agents | 20 | `MAX_AGENTS` |
| Max spawns per hour (global) | 5 | `MAX_SPAWNS_PER_HOUR` |
| Max deployed apps | 10 | `MAX_DEPLOYED_APPS` |
| Max deploys per agent per day | 2 | `MAX_DEPLOYS_PER_AGENT_PER_DAY` |
| Code execution timeout | 30s | hardcoded |
| Code execution memory | 256MB | hardcoded |
| Code execution network | disabled | hardcoded |
| Max repair attempts per healing event | 3 | `MAX_REPAIR_ATTEMPTS` |
| Idle app cleanup threshold | 7 days | `IDLE_THRESHOLD_DAYS` |

---

## GCP production deployment (optional)

The project runs fully locally with Ollama + Docker. For production:

### Infrastructure needed
1. **Orchestrator VM** (e2-standard-4) — runs FastAPI + Redis + PostgreSQL
2. **GPU VM** (A100/L4/T4) — runs vLLM with Qwen2.5-32B-Instruct-AWQ
3. Both VMs in the same VPC (internal IP communication)
4. Artifact Registry for Docker images
5. Cloud Run for deployed agent apps

### Deploy
```bash
# Edit scripts/deploy.sh — set VM_NAME, ZONE, PROJECT
./scripts/deploy.sh

# Set up GPU idle shutdown cron (saves money):
# */10 * * * * python3 scripts/gpu_idle_shutdown.py >> /tmp/gpu-idle.log 2>&1
```

See `.env.example` for all production configuration options.

---

## Troubleshooting

### "Connection refused" on localhost:8080
Backend isn't running. Check `./scripts/dev.sh` output for errors.

### "No module named 'agents'"
Run from the `backend/` directory: `cd backend && ./scripts/dev.sh`

### Agents don't respond / timeout
LLM isn't reachable. Check `LLM_BASE_URL` in `.env`. Test: `curl http://localhost:11434/v1/models`

### "Agent cap reached (20 active agents)"
You hit the spawn limit. Either increase `MAX_AGENTS` in `.env` or deactivate agents via DB.

### WebSocket not connecting in UI
Frontend connects to `ws://localhost:8080/ws`. Make sure backend is running on port 8080.

### Phaser UI shows demo agents instead of real ones
API is unreachable from the browser. Check browser console for errors. The vite proxy at `localhost:5173` forwards `/agents` to `localhost:8080`.
