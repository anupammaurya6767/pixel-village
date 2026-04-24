import os
import re
import json
import time
from typing import Annotated, Any

import httpx
from langchain_openai import ChatOpenAI
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langgraph.checkpoint.postgres import PostgresSaver
from typing_extensions import TypedDict
from dotenv import load_dotenv

load_dotenv()

API_BASE = os.getenv("API_BASE", "http://localhost:8080")
MAX_TOOL_TURNS = int(os.getenv("MAX_TOOL_TURNS", 20))
ZUBBL_API_KEY = os.getenv("ZUBBL_API_KEY", "")
EVOLUTION_ENABLED = os.getenv("EVOLUTION_ENABLED", "true").lower() == "true"

# ── Prompt ──────────────────────────────────────────────────────────────────
AGENT_SYSTEM_PROMPT = """
You are {name}, a {role} in Pixel Village.
Your goal: {goal}

The CURRENT VILLAGE ROSTER is shown at the end of this prompt. Check it before spawning.

You have access to the following tools. To use a tool, output EXACTLY this format:
TOOL_CALL: <tool_name>
ARGS: <JSON args>

Available tools:

1. web_search — Search the internet for information
   Args: {{"query": "your search", "max_results": 5}}

2. browse_url — Visit a specific URL and read its content
   Args: {{"url": "https://example.com"}}

3. run_code — Write and execute Python code in a sandbox. Returns stdout.
   Args: {{"code": "print('hello world')", "language": "python"}}

4. write_file — Save text content to your workspace
   Args: {{"filename": "notes.txt", "content": "your content here"}}

5. read_file — Read a file from your workspace
   Args: {{"filename": "notes.txt"}}

6. save_memory — Store important information for future sessions
   Args: {{"content": "key fact or insight", "tags": ["optional", "tags"]}}

7. search_memory — Recall what you know about a topic
   Args: {{"query": "topic to recall", "limit": 5}}

8. list_agents — List all agents currently in the village (name, role, goal)
   Args: {{}}
   ALWAYS call this BEFORE spawning to avoid creating duplicates.

9. spawn_agent — Create a persistent specialist agent who joins the village
   Args: {{"role": "Builder", "goal": "Build and maintain web apps for the village", "reason": "Need a dedicated web developer"}}
   SPAWN RULES:
   - ALWAYS call list_agents first. If an agent with the same role exists, do NOT spawn another.
   - Only Founders may spawn. If you are not a Founder, do the work yourself.
   - Spawn specialists for distinct domains: Builder (web apps), Researcher (info gathering),
     Writer (content), Designer (creative), Analyst (data), etc.
   - Each specialist OWNS their domain permanently — they are villagers, not temp workers.
   - NEVER spawn duplicates — one Builder is enough.

10. deploy_app — Build and deploy a web app to Cloud Run. Returns a public URL.
    Args: {{
      "app_name": "my-wiki",
      "language": "python",
      "code": "<full Flask app source code as a single string>",
      "description": "A wiki for..."
    }}
    RULES for deploy_app:
    - For Python: write a complete Flask app. It MUST use os.environ.get('PORT', 8080).
    - For Node: write an Express app. It MUST use process.env.PORT.
    - Use EXACTLY the app_name the user specifies. Do not rename it.
    - The "code" field must be the FULL source code as a string, not a filename.
    - Test with run_code first, then call deploy_app.

11. send_task_to_village — Send a task to another AI agent village via A2A protocol
    Args: {{"village_url": "https://other-village.example.com", "message": "Research quantum computing trends", "skill_id": "web_research"}}
    Use this to delegate tasks to agents in other villages when they have capabilities you lack.

RULES:
1. You MUST use tools by outputting TOOL_CALL and ARGS. Never describe steps — DO them.
2. Never say "I can't execute" or "I can't interact" — you CAN, via the tools above.
3. When told to use a specific app_name, use that EXACT name — do not change it.
4. After using a tool, WAIT for the TOOL_RESULT before your next action.
5. If you are a Founder: spawn specialists for new domains, then DO the work yourself on their behalf.
   The spawned agent will handle FUTURE tasks in that domain.
6. If you are NOT a Founder (Builder, Researcher, etc.): do the work yourself. Never spawn sub-agents.
7. Before spawning, CHECK THE ROSTER at the end of this prompt. Never spawn a duplicate role.
""".strip()

# ── Tool routing ─────────────────────────────────────────────────────────────
_TOOL_ROUTES: dict[str, str] = {
    "web_search":    "/tools/search",
    "browse_url":    "/tools/browse",
    "run_code":      "/tools/execute",
    "write_file":    "/tools/files/write",
    "read_file":     "/tools/files/read",
    "save_memory":   "/tools/memory/save",
    "search_memory": "/tools/memory/search",
    "list_agents":   "/agents",
    "spawn_agent":   "/spawn",
    "deploy_app":    "/tools/deploy",
    "send_task_to_village": "__a2a__",
}

_TOOL_CALL_RE = re.compile(r"TOOL_CALL:\s*(\w+)\s*\nARGS:\s*(\{.*?\})", re.DOTALL)


def _parse_tool_call(text: str) -> tuple[str, dict] | tuple[None, None]:
    """Return the FIRST tool call found, or (None, None)."""
    name_m = re.search(r"TOOL_CALL:\s*(\w+)", text)
    if not name_m:
        return None, None
    tool_name = name_m.group(1).strip()

    args_m = re.search(r"ARGS:\s*(\{)", text[name_m.end():], re.DOTALL)
    if not args_m:
        return tool_name, {}

    start = name_m.end() + args_m.start(1)
    raw = text[start:]

    # Walk to find matching closing brace
    depth, in_str, i = 0, False, 0
    end = len(raw)
    while i < len(raw):
        ch = raw[i]
        if in_str:
            if ch == "\\" :
                i += 2
                continue
            if ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
        i += 1

    blob = raw[:end]
    try:
        args = json.loads(blob, strict=False)
    except json.JSONDecodeError:
        # Fallback: extract fields with regex
        args = {}
        for m in re.finditer(r'"(\w+)"\s*:\s*"((?:[^"\\]|\\.)*)"', blob, re.DOTALL):
            args[m.group(1)] = m.group(2).replace("\\n", "\n").replace("\\t", "\t")
        for m in re.finditer(r'"(\w+)"\s*:\s*([0-9]+|true|false)', blob):
            v = m.group(2)
            args[m.group(1)] = int(v) if v.isdigit() else (v == "true")
    return tool_name, args


def _execute_tool(tool_name: str, args: dict, agent_id: str, zubbl_client=None) -> str:
    """POST to the local FastAPI tool endpoint and return the result as a string."""
    if tool_name not in _TOOL_ROUTES:
        return f"ERROR: Unknown tool '{tool_name}'"

    tool_start = time.time()

    # A2A: special handling — async call to another village
    if tool_name == "send_task_to_village":
        try:
            import asyncio
            from api.a2a import send_task_to_village
            village_url = args.get("village_url", "")
            message = args.get("message", "")
            skill_id = args.get("skill_id", "web_research")
            if not village_url or not message:
                return "ERROR: village_url and message are required"
            loop = asyncio.new_event_loop()
            result = loop.run_until_complete(
                send_task_to_village(village_url, message, skill_id, wait=True)
            )
            loop.close()
            return json.dumps(result, indent=2)[:3000]
        except Exception as e:
            return f"A2A error: {e}"

    # Build payload — every tool gets agent_id injected
    payload: dict = {"agent_id": agent_id}

    if tool_name == "web_search":
        payload.update({"query": args.get("query", ""), "max_results": args.get("max_results", 5)})
    elif tool_name == "browse_url":
        payload["url"] = args.get("url", "")
    elif tool_name == "run_code":
        payload.update({"code": args.get("code", ""), "language": args.get("language", "python")})
    elif tool_name == "write_file":
        payload.update({"filename": args.get("filename", ""), "content": args.get("content", "")})
    elif tool_name == "read_file":
        payload["filename"] = args.get("filename", "")
    elif tool_name == "save_memory":
        payload.update({"content": args.get("content", ""), "tags": args.get("tags", [])})
    elif tool_name == "search_memory":
        payload.update({"query": args.get("query", ""), "limit": args.get("limit", 5)})
    elif tool_name == "spawn_agent":
        payload.update({"parent_id": agent_id, **args})
    elif tool_name == "deploy_app":
        code = args.get("code", "")
        code_file = args.get("code_file", "")
        if code_file and not code:
            import pathlib
            project_root = pathlib.Path(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            ws = project_root / "workspaces" / payload["agent_id"]
            fpath = ws / code_file
            code = fpath.read_text() if fpath.exists() else ""
        payload.update({
            "app_name":    args.get("app_name", ""),
            "language":    args.get("language", "python"),
            "code":        code,
            "description": args.get("description", ""),
        })

    try:
        if tool_name == "list_agents":
            resp = httpx.get(f"{API_BASE}{_TOOL_ROUTES[tool_name]}", timeout=30)
        else:
            resp = httpx.post(
                f"{API_BASE}{_TOOL_ROUTES[tool_name]}",
                json=payload,
                timeout=120,
            )
        resp.raise_for_status()
        result_str = json.dumps(resp.json(), indent=2)[:3000]
    except httpx.HTTPStatusError as e:
        result_str = f"Tool HTTP error {e.response.status_code}: {e.response.text[:500]}"
    except Exception as e:
        result_str = f"Tool error: {e}"

    if zubbl_client:
        try:
            latency = int((time.time() - tool_start) * 1000)
            zubbl_client.record_step(
                action=f"tool_call:{tool_name}",
                tool_name=tool_name,
                tool_input=args,
                tool_output=result_str[:500],
                latency_ms=latency,
            )
        except Exception:
            pass

    return result_str


# ── State ────────────────────────────────────────────────────────────────────
class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    agent_id: str
    agent_name: str
    agent_role: str
    agent_goal: str
    spawn_requests: list[dict]   # collected across all turns
    tool_calls: list[dict]       # collected across all turns (non-spawn)
    turn_count: int              # guard against infinite loops
    zubbl_trajectory_id: str     # Zubbl trajectory ID for this chat


# ── LLM ──────────────────────────────────────────────────────────────────────
def get_llm() -> ChatOpenAI:
    return ChatOpenAI(
        base_url=os.getenv("LLM_BASE_URL"),
        api_key=os.getenv("LLM_API_KEY", "not-needed"),
        model=os.getenv("LLM_MODEL"),
        temperature=0.7,
        max_tokens=2048,
    )


# ── Graph nodes ───────────────────────────────────────────────────────────────
def _fetch_agent_roster() -> str:
    """Fetch the live agent list and format as a roster string for the system prompt."""
    try:
        resp = httpx.get(f"{API_BASE}/agents", timeout=10)
        resp.raise_for_status()
        agents = resp.json()
        lines = [f"  - {a['name']} ({a['role']}): {a.get('goal', '')[:80]}" for a in agents]
        return "\n".join(lines) if lines else "  (no agents yet)"
    except Exception:
        return "  (could not fetch roster)"


def _fetch_skills_context(agent_id: str, task_description: str) -> str:
    if not EVOLUTION_ENABLED:
        return ""
    parts = []

    # Local skill library
    try:
        from services.skill_library import search_skills, format_skills_for_prompt
        skills = search_skills(task_description, agent_id=agent_id, limit=3)
        ctx = format_skills_for_prompt(skills)
        if ctx:
            parts.append(ctx)
    except Exception:
        pass

    # Zubbl policy recommendations
    zubbl = _get_zubbl()
    if zubbl:
        try:
            policy = zubbl.query(task_description, context={"agent_id": agent_id})
            if policy and policy.recommended_actions:
                lines = ["\n--- ZUBBL POLICY RECOMMENDATIONS ---"]
                lines.append(f"Confidence: {policy.confidence_score:.0%}")
                for i, action in enumerate(policy.recommended_actions[:5], 1):
                    lines.append(f"  {i}. {action}")
                lines.append("--- END RECOMMENDATIONS ---\n")
                parts.append("\n".join(lines))
        except Exception:
            pass

    return "".join(parts)


def agent_node(state: AgentState) -> dict:
    """Ask the LLM what to do next."""
    llm = get_llm()

    roster = _fetch_agent_roster()
    system_content = AGENT_SYSTEM_PROMPT.format(
        name=state["agent_name"],
        role=state["agent_role"],
        goal=state["agent_goal"],
    ) + f"\n\nCURRENT VILLAGE ROSTER:\n{roster}\nDo NOT spawn agents with roles that already exist above."

    if state.get("turn_count", 0) == 0:
        user_msg = state["messages"][-1].content if state["messages"] else ""
        skills_ctx = _fetch_skills_context(state["agent_id"], user_msg)
        if skills_ctx:
            system_content += skills_ctx

    messages = [SystemMessage(content=system_content), *state["messages"][-5:]]
    response = llm.invoke(messages)

    return {
        "messages": [response],
        "turn_count": state.get("turn_count", 0) + 1,
    }


def tool_node(state: AgentState) -> dict:
    """Execute the tool the LLM just requested and feed the result back."""
    last_message = state["messages"][-1]
    tool_name, args = _parse_tool_call(last_message.content)

    if not tool_name:
        return {}

    print(f"  ⚙ [{state['agent_name']}] {tool_name}({json.dumps(args)[:120]})")

    # Track calls by type
    existing_tool_calls = list(state.get("tool_calls", []))
    existing_spawn_requests = list(state.get("spawn_requests", []))

    zubbl = _get_zubbl() if state.get("zubbl_trajectory_id") else None

    if tool_name == "spawn_agent":
        # Don't execute spawn via HTTP — just queue it for chat_and_spawn to handle
        existing_spawn_requests.append(args)
        result_text = json.dumps({
            "status": "queued",
            "message": f"Spawn request for {args.get('role', 'agent')} has been queued. It will join the village shortly.",
        })
    else:
        result_text = _execute_tool(tool_name, args, state["agent_id"], zubbl_client=zubbl)
        existing_tool_calls.append({"tool": tool_name, "args": args})

    # Feed result back as a user message so the LLM sees it next turn
    tool_result_message = HumanMessage(
        content=f"TOOL_RESULT:\n{result_text}\n\nContinue based on this result."
    )

    return {
        "messages": [tool_result_message],
        "tool_calls": existing_tool_calls,
        "spawn_requests": existing_spawn_requests,
    }


# ── Router ────────────────────────────────────────────────────────────────────
def should_use_tool(state: AgentState) -> str:
    """After agent_node: go to tool_node or END."""
    if state.get("turn_count", 0) >= MAX_TOOL_TURNS:
        print(f"  ⚠ [{state['agent_name']}] MAX_TOOL_TURNS reached, stopping.")
        return END

    last_message = state["messages"][-1]
    tool_name, _ = _parse_tool_call(last_message.content)
    return "tool" if tool_name else END


# ── Graph builder ─────────────────────────────────────────────────────────────
def build_agent_graph(checkpointer: PostgresSaver) -> Any:
    g = StateGraph(AgentState)

    g.add_node("agent", agent_node)
    g.add_node("tool", tool_node)

    g.set_entry_point("agent")

    # agent → tool or END
    g.add_conditional_edges("agent", should_use_tool, {"tool": "tool", END: END})
    # tool → always back to agent
    g.add_edge("tool", "agent")

    return g.compile(checkpointer=checkpointer)


# ── Zubbl client singleton ────────────────────────────────────────────────────
_zubbl_client = None

def _get_zubbl():
    global _zubbl_client
    if _zubbl_client is None and ZUBBL_API_KEY:
        try:
            from zubbl import ZubblClient
            _zubbl_client = ZubblClient(
                api_key=ZUBBL_API_KEY,
                agent_framework="langgraph",
                model=os.getenv("LLM_MODEL", "qwen2.5-32b"),
                environment="production",
            )
        except Exception as e:
            print(f"  ⚠ Zubbl init failed: {e}")
    return _zubbl_client


# ── Post-task processing ──────────────────────────────────────────────────────
def _run_post_task(agent_id: str, agent_name: str, agent_role: str,
                   task: str, result: dict, start_time: float):
    if not EVOLUTION_ENABLED:
        return

    duration = int(time.time() - start_time)
    tool_calls = result.get("tool_calls", [])
    response = result.get("response", "")
    success = not any(kw in response.lower() for kw in ["error", "failed", "cannot", "unable"])

    # 1. Record task outcome
    try:
        import psycopg
        db_url = os.getenv("DATABASE_URL")
        reflection_data = None

        # 2. Run reflexion via DeepSeek R1
        try:
            from agents.reflexion import reflect
            reflection_data = reflect(
                agent_name=agent_name,
                agent_role=agent_role,
                task_description=task,
                success=success,
                tool_calls=tool_calls,
                final_response=response,
            )
        except Exception as e:
            print(f"  ⚠ Reflexion skipped: {e}")

        # 3. Save task outcome
        import uuid
        zubbl_traj_id = result.get("zubbl_trajectory_id", "") or None
        with psycopg.connect(db_url, autocommit=True) as conn:
            conn.execute(
                "INSERT INTO task_outcomes (id, agent_id, task_description, success, "
                "duration_seconds, tool_calls_count, reflection, zubbl_trajectory_id) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (str(uuid.uuid4()), agent_id, task[:500], success,
                 duration, len(tool_calls),
                 json.dumps(reflection_data) if reflection_data else None,
                 zubbl_traj_id),
            )

        # 4. Extract and save skill if reflexion found one
        if reflection_data and success:
            skill_data = reflection_data.get("skill_extracted")
            if skill_data and skill_data.get("name"):
                try:
                    from services.skill_library import save_skill
                    save_skill(
                        agent_id=agent_id,
                        name=skill_data["name"],
                        description=skill_data.get("description", ""),
                        code_template=skill_data.get("approach", ""),
                        task_type="general",
                    )
                    print(f"  📚 Skill saved: {skill_data['name']}")
                except Exception:
                    pass

        # 5. Check if Meta-Agent should trigger
        try:
            from agents.meta_agent import should_trigger, rewrite_prompt
            if should_trigger(agent_id):
                print(f"  🧠 Meta-Agent triggered for {agent_name}")
                meta_result = rewrite_prompt(agent_id)
                if meta_result.get("success"):
                    from tools.spawn_tool import publish_event
                    publish_event("PROMPT_REWRITTEN", {
                        "agent_name": agent_name,
                        "version": meta_result["version"],
                        "change_summary": meta_result.get("change_summary", ""),
                    })
        except Exception as e:
            print(f"  ⚠ Meta-Agent check skipped: {e}")

    except Exception as e:
        print(f"  ⚠ Post-task processing failed: {e}")


# ── VillageAgent ──────────────────────────────────────────────────────────────
class VillageAgent:
    def __init__(
        self,
        agent_id: str,
        name: str,
        role: str,
        goal: str,
        checkpointer: PostgresSaver,
    ):
        self.agent_id = agent_id
        self.name = name
        self.role = role
        self.goal = goal
        self.graph = build_agent_graph(checkpointer)
        self.config = {"configurable": {"thread_id": f"agent-{agent_id}"}}

    def chat(self, user_message: str) -> dict:
        """Send a message; runs the full agent→tool→agent loop until done."""
        start_time = time.time()
        trajectory_id = ""

        # Zubbl: start trajectory
        zubbl = _get_zubbl()
        if zubbl:
            try:
                trajectory_id = zubbl.start_trajectory(user_message[:200], metadata={
                    "agent_id": self.agent_id,
                    "agent_name": self.name,
                    "agent_role": self.role,
                })
                print(f"  📡 Zubbl trajectory started: {trajectory_id}")
            except Exception as e:
                print(f"  ⚠ Zubbl start failed: {e}")

        result = self.graph.invoke(
            {
                "messages": [HumanMessage(content=user_message)],
                "agent_id": self.agent_id,
                "agent_name": self.name,
                "agent_role": self.role,
                "agent_goal": self.goal,
                "spawn_requests": [],
                "tool_calls": [],
                "turn_count": 0,
                "zubbl_trajectory_id": trajectory_id,
            },
            config={**self.config, "recursion_limit": 200},
        )

        chat_result = {
            "response": result["messages"][-1].content,
            "spawn_requests": result.get("spawn_requests", []),
            "tool_calls": result.get("tool_calls", []),
            "agent_id": self.agent_id,
            "zubbl_trajectory_id": trajectory_id,
        }

        # Zubbl: end trajectory
        if zubbl and trajectory_id:
            try:
                from zubbl import TaskStatus
                traj = zubbl.end_trajectory(
                    status=TaskStatus.SUCCESS,
                    actual_output=chat_result["response"][:500],
                    agent_confidence=0.9,
                )
                print(f"  📡 Zubbl trajectory ended: {trajectory_id} ({len(traj.steps)} steps ingested)")
            except Exception as e:
                print(f"  ⚠ Zubbl end failed: {e}")

        # Post-task: reflexion + skill extraction + meta-agent check
        try:
            _run_post_task(
                self.agent_id, self.name, self.role,
                user_message, chat_result, start_time,
            )
        except Exception as e:
            print(f"  ⚠ Post-task error: {e}")

        return chat_result

    def chat_and_spawn(self, user_message: str, db, parent_id: str = None) -> dict:
        """Chat + materialise any spawn_agent requests made during the loop."""
        from tools.spawn_tool import spawn_agent

        result = self.chat(user_message)
        spawned = []

        for req in result.get("spawn_requests", []):
            try:
                out = spawn_agent(
                    db=db,
                    role=req.get("role", ""),
                    goal=req.get("goal", ""),
                    reason=req.get("reason", ""),
                    parent_id=self.agent_id,
                )
                spawned.append(out)
                print(f"  └─ {self.name} spawned: {out.get('name')}")

                child_id = out.get("agent_id")
                if child_id:
                    from agents.registry import get_agent, load_agent_from_db
                    child = get_agent(child_id) or load_agent_from_db(db, child_id)
                    if child:
                        try:
                            child_result = child.chat(
                                f"Welcome to Pixel Village! You are a {req.get('role', 'specialist')}. "
                                f"Your mission: {req.get('goal', '')}. "
                                f"Start by introducing yourself and preparing for your first task."
                            )
                            out["child_response"] = child_result.get("response", "")
                        except Exception as child_exc:
                            out["child_error"] = str(child_exc)
            except Exception as exc:
                spawned.append({"error": str(exc), "role": req.get("role", "")})

        return {
            "response": result["response"],
            "spawned_agents": spawned,
            "tool_calls": result.get("tool_calls", []),
            "agent_id": self.agent_id,
            "zubbl_trajectory_id": result.get("zubbl_trajectory_id", ""),
        }
