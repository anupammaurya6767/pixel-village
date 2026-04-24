import os
import json
import subprocess
import uuid
import shutil

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from dotenv import load_dotenv

load_dotenv()

REPAIR_SYSTEM_PROMPT = """You are a senior software engineer fixing a broken web application.

You will be given:
1. The current source code of the app
2. The error details (HTTP status, error message, and possibly Cloud Run logs with the actual traceback)
3. The programming language (python or node)

Your job:
- Diagnose the ROOT CAUSE of the error by carefully reading the source code AND the error/logs
- Write a COMPLETE fixed version of the source code
- The fix must be minimal — change only what's needed to fix the bug

DIAGNOSTIC CHECKLIST (check each before writing your fix):
1. Are all used modules imported? (e.g., if code uses datetime.datetime, is 'import datetime' present?)
2. Are all variables defined before use?
3. Are there any syntax errors?
4. Does the Flask/Express route return a proper response?
5. If logs show a NameError/ImportError/ModuleNotFoundError, fix the IMPORT — do NOT wrap in try-except.

CRITICAL RULES:
- NEVER wrap errors in try-except as a fix. Find and fix the actual bug.
- If a name is undefined, add the missing import or define the variable. Do NOT catch the NameError.
- For Python apps: they use Flask. Keep the existing port configuration as-is unless it's broken.
- For Node apps: they use Express. Keep the existing port configuration as-is unless it's broken.
- Output the COMPLETE fixed source code between ```code and ``` markers.
- After the code block, output a brief explanation of what you fixed.
- Do NOT add unnecessary features or refactor working code.
- The app must respond with HTTP 200 on GET /.

Output format:
```code
<complete fixed source code>
```

DIAGNOSIS: <one line explaining the bug>
FIX: <one line explaining what you changed>
"""


def _get_repair_llm() -> ChatOpenAI:
    return ChatOpenAI(
        base_url=os.getenv("LLM_BASE_URL"),
        api_key=os.getenv("LLM_API_KEY", "not-needed"),
        model=os.getenv("LLM_MODEL"),
        temperature=0.3,
        max_tokens=2048,
    )


def _extract_code(response: str) -> str | None:
    import re
    m = re.search(r"```(?:code|python|javascript|js)?\s*\n(.*?)```", response, re.DOTALL)
    if m:
        return m.group(1).strip()
    return None


def _sandbox_test(code: str, language: str, app_name: str) -> dict:
    tmp_dir = f"/tmp/village-sandbox-{uuid.uuid4().hex[:8]}"
    os.makedirs(tmp_dir, exist_ok=True)
    port = 9090

    try:
        if language == "python":
            with open(f"{tmp_dir}/app.py", "w") as f:
                f.write(code)
            with open(f"{tmp_dir}/requirements.txt", "w") as f:
                f.write("flask==3.0.3\ngunicorn==21.2.0\n")
            with open(f"{tmp_dir}/Dockerfile", "w") as f:
                f.write(
                    "FROM python:3.11-slim\nWORKDIR /app\n"
                    "COPY requirements.txt .\nRUN pip install --no-cache-dir -r requirements.txt\n"
                    "COPY app.py .\nENV PORT=8080\n"
                    'CMD ["python","app.py"]\n'
                )
        else:
            with open(f"{tmp_dir}/index.js", "w") as f:
                f.write(code)
            pkg = {"name": app_name, "version": "1.0.0", "main": "index.js",
                   "dependencies": {"express": "^4.19.0"}}
            with open(f"{tmp_dir}/package.json", "w") as f:
                json.dump(pkg, f)
            with open(f"{tmp_dir}/Dockerfile", "w") as f:
                f.write(
                    "FROM node:20-slim\nWORKDIR /app\n"
                    "COPY package.json .\nRUN npm install --omit=dev\n"
                    "COPY index.js .\nENV PORT=8080\n"
                    'CMD ["node","index.js"]\n'
                )

        container_name = f"sandbox-{uuid.uuid4().hex[:8]}"

        # Build
        res = subprocess.run(
            ["docker", "build", "-t", f"sandbox-{app_name}", tmp_dir],
            capture_output=True, text=True, timeout=120,
        )
        if res.returncode != 0:
            return {"passed": False, "error": f"Build failed: {res.stderr[:500]}"}

        # Run
        subprocess.run(
            ["docker", "run", "-d", "--name", container_name,
             "-p", f"{port}:8080", "-e", "PORT=8080", f"sandbox-{app_name}"],
            capture_output=True, text=True, timeout=10,
        )

        import time
        time.sleep(3)

        # Test
        try:
            import httpx
            resp = httpx.get(f"http://localhost:{port}/", timeout=5)
            passed = resp.status_code < 400
            return {
                "passed": passed,
                "status_code": resp.status_code,
                "body": resp.text[:500],
            }
        except Exception as e:
            # Check container logs for crash info
            logs = subprocess.run(
                ["docker", "logs", container_name],
                capture_output=True, text=True, timeout=5,
            )
            return {
                "passed": False,
                "error": f"App unreachable: {e}",
                "container_logs": logs.stdout[-500:] + logs.stderr[-500:] if logs.returncode == 0 else "",
            }
        finally:
            subprocess.run(["docker", "rm", "-f", container_name],
                           capture_output=True, timeout=10)

    except subprocess.TimeoutExpired:
        return {"passed": False, "error": "Sandbox timeout"}
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def repair(app_name: str, source_code: str, language: str,
           error_detail: str, attempt: int = 1) -> dict:
    llm = _get_repair_llm()

    user_msg = (
        f"App name: {app_name}\n"
        f"Language: {language}\n"
        f"Repair attempt: {attempt}\n\n"
        f"ERROR:\n{error_detail}\n\n"
        f"CURRENT SOURCE CODE:\n```\n{source_code}\n```\n\n"
        f"IMPORTANT: Read the source code carefully. Check every name used — is it imported? "
        f"Is it defined? Fix the ROOT CAUSE, not the symptom. Never use try-except to hide errors."
    )

    response = llm.invoke([
        SystemMessage(content=REPAIR_SYSTEM_PROMPT),
        HumanMessage(content=user_msg),
    ])

    reply = response.content
    patched_code = _extract_code(reply)

    if not patched_code:
        return {
            "success": False,
            "error": "Could not extract code from LLM response",
            "raw_response": reply[:1000],
        }

    # Sandbox test
    test_result = _sandbox_test(patched_code, language, app_name)

    return {
        "success": test_result["passed"],
        "patched_code": patched_code,
        "test_result": test_result,
        "diagnosis": reply.split("DIAGNOSIS:")[-1].split("\n")[0].strip() if "DIAGNOSIS:" in reply else "",
        "fix_summary": reply.split("FIX:")[-1].split("\n")[0].strip() if "FIX:" in reply else "",
    }
