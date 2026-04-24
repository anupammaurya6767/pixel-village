import os
import json

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from dotenv import load_dotenv

load_dotenv()

DEEPSEEK_R1_URL = os.getenv("DEEPSEEK_R1_URL", "http://localhost:11434/v1")
DEEPSEEK_R1_MODEL = os.getenv("DEEPSEEK_R1_MODEL", "deepseek-r1:32b")

REFLEXION_PROMPT = """You are a reflection engine for an AI agent in Pixel Village.

After a task completes, you analyze what happened and extract lessons.

You will be given:
1. The agent's name and role
2. The task description
3. Whether it succeeded or failed
4. The tool calls the agent made
5. The final response
6. Any error details

Your job: produce a structured reflection in JSON.

Output EXACTLY this JSON (no other text):
```json
{
  "what_went_right": ["list of things that worked well"],
  "what_went_wrong": ["list of mistakes or inefficiencies"],
  "root_cause": "if failed, the root cause. if succeeded, 'N/A'",
  "lesson_learned": "one sentence — the key takeaway for future tasks",
  "suggested_improvement": "one specific, actionable change to the agent's behavior or prompt",
  "skill_extracted": {
    "name": "short_snake_case_name or null if no reusable skill",
    "description": "when to use this skill",
    "approach": "step-by-step approach that worked"
  },
  "confidence": 0.0 to 1.0
}
```

RULES:
- Be specific, not generic. "Agent should plan better" is useless. "Agent should call list_agents before spawn_agent to check for duplicates" is useful.
- If the task succeeded, focus on what made it work (for the skill library).
- If it failed, focus on root cause and what to change.
- skill_extracted should be null if the task failed or the approach isn't reusable.
"""


def _get_r1_llm() -> ChatOpenAI:
    return ChatOpenAI(
        base_url=DEEPSEEK_R1_URL,
        api_key="not-needed",
        model=DEEPSEEK_R1_MODEL,
        temperature=0.1,
        max_tokens=2048,
    )


def reflect(
    agent_name: str,
    agent_role: str,
    task_description: str,
    success: bool,
    tool_calls: list[dict],
    final_response: str,
    error_detail: str = "",
) -> dict:
    llm = _get_r1_llm()

    tools_summary = "\n".join(
        f"  - {tc.get('tool', '?')}({json.dumps(tc.get('args', {}))[:200]})"
        for tc in tool_calls[:15]
    ) or "  (no tools used)"

    user_msg = (
        f"Agent: {agent_name} ({agent_role})\n"
        f"Task: {task_description}\n"
        f"Outcome: {'SUCCESS' if success else 'FAILED'}\n"
        f"Error: {error_detail[:500] if error_detail else 'None'}\n\n"
        f"Tool calls made:\n{tools_summary}\n\n"
        f"Final response (last 500 chars):\n{final_response[-500:]}"
    )

    try:
        response = llm.invoke([
            SystemMessage(content=REFLEXION_PROMPT),
            HumanMessage(content=user_msg),
        ])

        import re
        m = re.search(r"\{.*\}", response.content, re.DOTALL)
        if m:
            reflection = json.loads(m.group(0))
            reflection.setdefault("confidence", 0.5)
            return reflection
    except Exception as e:
        print(f"  ⚠ Reflexion failed: {e}")

    return {
        "what_went_right": [],
        "what_went_wrong": ["Reflexion analysis failed"],
        "root_cause": "reflection_error",
        "lesson_learned": "",
        "suggested_improvement": "",
        "skill_extracted": None,
        "confidence": 0.0,
    }
