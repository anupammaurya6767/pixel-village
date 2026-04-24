import os
import json
import re

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from dotenv import load_dotenv

load_dotenv()

CONFIDENCE_THRESHOLD = float(os.getenv("JUDGE_CONFIDENCE_THRESHOLD", 0.70))

JUDGE_SYSTEM_PROMPT = """You are a senior code reviewer acting as a Judge for automated code repairs.

You will be given:
1. The ORIGINAL source code (broken)
2. The PATCHED source code (proposed fix)
3. The error that triggered the repair
4. Sandbox test results

Your job: decide whether this fix is safe to deploy to production.

Evaluate:
- Does the fix address the root cause, not just mask the error?
- Could the fix introduce new bugs or regressions?
- Is the fix minimal and clean (no unnecessary changes)?
- Did the sandbox test pass?

Output EXACTLY this JSON (no other text):
```json
{
  "approved": true or false,
  "confidence": 0.0 to 1.0,
  "reasoning": "one paragraph explaining your decision",
  "concerns": ["list of specific concerns, if any"],
  "risk_level": "low" or "medium" or "high"
}
```

RULES:
- If confidence < 0.70, set approved to false.
- If the sandbox test failed, set approved to false.
- Minor changes to PORT handling (e.g., using os.environ.get('PORT', 8080)) are ACCEPTABLE and should NOT lower confidence.
- A sandbox status code of 200-399 means the test PASSED — do not penalize redirects (3xx).
- Focus on whether the ROOT CAUSE is fixed. If the fix adds the correct import or defines the missing variable, that is a valid fix.
- Be conservative — a false negative (reject good fix) is better than a false positive (deploy bad fix).
"""


def _get_judge_llm() -> ChatOpenAI:
    return ChatOpenAI(
        base_url=os.getenv("LLM_BASE_URL"),
        api_key=os.getenv("LLM_API_KEY", "not-needed"),
        model=os.getenv("LLM_MODEL"),
        temperature=0.1,
        max_tokens=1024,
    )


def _parse_verdict(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return None
    try:
        verdict = json.loads(m.group(0))
        required = {"approved", "confidence", "reasoning"}
        if not required.issubset(verdict.keys()):
            return None
        return verdict
    except json.JSONDecodeError:
        return None


def judge(
    original_code: str,
    patched_code: str,
    error_detail: str,
    test_result: dict,
    app_name: str,
) -> dict:
    llm = _get_judge_llm()

    user_msg = (
        f"App: {app_name}\n\n"
        f"ERROR THAT TRIGGERED REPAIR:\n{error_detail}\n\n"
        f"ORIGINAL CODE:\n```\n{original_code}\n```\n\n"
        f"PATCHED CODE:\n```\n{patched_code}\n```\n\n"
        f"SANDBOX TEST RESULTS:\n{json.dumps(test_result, indent=2)}"
    )

    response = llm.invoke([
        SystemMessage(content=JUDGE_SYSTEM_PROMPT),
        HumanMessage(content=user_msg),
    ])

    verdict = _parse_verdict(response.content)

    if not verdict:
        return {
            "approved": False,
            "confidence": 0.0,
            "reasoning": "Could not parse Judge response",
            "concerns": ["LLM output was not valid JSON"],
            "risk_level": "high",
            "raw_response": response.content[:500],
        }

    # Enforce confidence threshold
    if verdict.get("confidence", 0) < CONFIDENCE_THRESHOLD:
        verdict["approved"] = False

    # Enforce sandbox test gate
    if not test_result.get("passed", False):
        verdict["approved"] = False
        verdict["concerns"] = verdict.get("concerns", []) + ["Sandbox test failed"]

    return verdict
