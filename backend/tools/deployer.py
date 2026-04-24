# ~/village/tools/deployer.py
import os, subprocess, uuid, json, shutil
from typing import Optional
from dotenv import load_dotenv

load_dotenv()

REGISTRY    = os.getenv("ARTIFACT_REGISTRY_REPO")
CR_REGION   = os.getenv("CLOUD_RUN_REGION", "asia-southeast1")
GCP_PROJECT = os.getenv("GCP_PROJECT", "YOUR_GCP_PROJECT")
DEPLOY_SA   = os.getenv("DEPLOY_SA", f"village-deploy-sa@{GCP_PROJECT}.iam.gserviceaccount.com")
MAX_CPU     = "1"
MAX_MEM     = "512Mi"
MAX_INST    = "3"


def _refresh_docker_auth():
    """Get a fresh OAuth2 token from GCE metadata and login to Artifact Registry."""
    registry_host = REGISTRY.split("/")[0] if REGISTRY else "asia-southeast1-docker.pkg.dev"
    try:
        import urllib.request
        url = "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"
        req = urllib.request.Request(url, headers={"Metadata-Flavor": "Google"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            import json as _json
            token = _json.loads(resp.read())["access_token"]
        subprocess.run(
            ["docker", "login", "-u", "oauth2accesstoken", "--password-stdin", f"https://{registry_host}"],
            input=token, capture_output=True, text=True, timeout=10,
        )
    except Exception:
        pass


def _grant_invoker(service_name: str):
    """Grant run.invoker to the deploy SA so the proxy can reach this Cloud Run service."""
    try:
        subprocess.run([
            "gcloud", "run", "services", "add-iam-policy-binding", service_name,
            "--region", CR_REGION,
            "--member", f"serviceAccount:{DEPLOY_SA}",
            "--role", "roles/run.invoker",
            "--quiet",
        ], capture_output=True, text=True, timeout=30)
    except Exception:
        pass


def _sanitize(name: str) -> str:
    """Cloud Run service names: lowercase alphanumeric + hyphens, max 49 chars."""
    s = "".join(c if c.isalnum() else "-" for c in name.lower())
    return s[:49].strip("-")


def _write_python_app(code: str, tmp: str):
    with open(f"{tmp}/app.py", "w") as f: f.write(code)
    # wsgi.py guarantees gunicorn can find the Flask app regardless of variable name
    wsgi = """
import importlib, sys, types
sys.path.insert(0, "/app")
_mod = importlib.import_module("app")
# Find the Flask instance — try common names
app = None
for _name in ("app", "application", "create_app"):
    _obj = getattr(_mod, _name, None)
    if _obj is None: continue
    if callable(_obj) and not hasattr(_obj, "wsgi_app"):
        _obj = _obj()  # factory pattern
    if hasattr(_obj, "wsgi_app"):
        app = _obj
        break
if app is None:
    raise RuntimeError("No Flask app found in app.py. Name your Flask instance 'app'.")
"""
    with open(f"{tmp}/wsgi.py", "w") as f: f.write(wsgi)
    with open(f"{tmp}/requirements.txt", "w") as f:
        f.write("flask==3.0.3\ngunicorn==21.2.0\n")
    with open(f"{tmp}/Dockerfile", "w") as f:
        f.write(
            "FROM python:3.11-slim\n"
            "WORKDIR /app\n"
            "COPY requirements.txt .\n"
            "RUN pip install --no-cache-dir -r requirements.txt\n"
            "COPY app.py wsgi.py ./\n"
            "ENV PORT=8080\n"
            'CMD ["gunicorn","--bind","0.0.0.0:8080","--workers","1","wsgi:app"]\n'
        )


def _write_node_app(code: str, app_name: str, tmp: str):
    with open(f"{tmp}/index.js", "w") as f: f.write(code)
    pkg = {"name": app_name, "version": "1.0.0", "main": "index.js",
           "scripts": {"start": "node index.js"},
           "dependencies": {"express": "^4.19.0"}}
    with open(f"{tmp}/package.json", "w") as f:
        json.dump(pkg, f, indent=2)
    with open(f"{tmp}/Dockerfile", "w") as f:
        f.write(
            "FROM node:20-slim\n"
            "WORKDIR /app\n"
            "COPY package.json .\n"
            "RUN npm install --omit=dev\n"
            "COPY index.js .\n"
            "ENV PORT=8080\n"
            'CMD ["node","index.js"]\n'
        )


def estimate_cost(language: str = "python") -> dict:
    """Estimate monthly cost for a Cloud Run service with our hard limits.
    Based on Cloud Run pricing (asia-southeast1):
    - vCPU: $0.00002400/sec  → $62.21/mo at 100% utilization
    - Memory: $0.00000250/GiB-sec → $3.24/mo for 512Mi
    - Requests: $0.40/million
    - Min instances = 0 → scales to zero when idle
    """
    cpu_per_sec = 0.00002400
    mem_per_gib_sec = 0.00000250
    mem_gib = 0.5  # 512Mi

    idle_monthly = 0.0  # min instances = 0
    active_hour_cost = (cpu_per_sec * 3600) + (mem_per_gib_sec * mem_gib * 3600)

    return {
        "idle_monthly_usd": round(idle_monthly, 2),
        "per_active_hour_usd": round(active_hour_cost, 4),
        "max_monthly_usd": round(active_hour_cost * 730, 2),  # 730h = fully utilized
        "specs": f"{MAX_CPU} vCPU, {MAX_MEM} RAM, max {MAX_INST} instances",
        "note": "Scales to zero when idle. You only pay for active request time.",
    }


def deploy_app(
    agent_id: str,
    app_name: str,
    code: str,
    language: str = "python",
    description: str = ""
) -> dict:
    """
    Build + push + deploy an agent app to Cloud Run.
    Hard limits enforced: 1 vCPU, 512MB RAM, max 3 instances, min 0 (scales to zero).
    """
    if language not in ("python", "node"):
        return {"success": False, "error": f"Unsupported language: {language}. Use python or node."}

    safe_name = _sanitize(app_name)
    image_tag = f"{REGISTRY}/{safe_name}:latest"
    tmp_dir   = f"/tmp/village-deploy-{uuid.uuid4().hex[:8]}"
    os.makedirs(tmp_dir, exist_ok=True)

    try:
        # ── 1. Write app files ──────────────────────────────────────────
        if language == "python":
            _write_python_app(code, tmp_dir)
        else:
            _write_node_app(code, safe_name, tmp_dir)

        # ── 2. Docker build ─────────────────────────────────────────────
        res = subprocess.run(
            ["docker", "build", "-t", image_tag, tmp_dir],
            capture_output=True, text=True, timeout=180
        )
        if res.returncode != 0:
            return {"success": False, "error": f"Docker build failed:\n{res.stderr[:2000]}"}

        # ── 3. Push to Artifact Registry ────────────────────────────────
        _refresh_docker_auth()
        res = subprocess.run(
            ["docker", "push", image_tag],
            capture_output=True, text=True, timeout=180
        )
        if res.returncode != 0:
            return {"success": False, "error": f"Push failed:\n{res.stderr[:2000]}"}

        # ── 4. Cloud Run deploy ─────────────────────────────────────────
        res = subprocess.run([
            "gcloud", "run", "deploy", safe_name,
            "--image",           image_tag,
            "--region",          CR_REGION,
            "--platform",        "managed",
            "--allow-unauthenticated",
            "--cpu",             MAX_CPU,
            "--memory",          MAX_MEM,
            "--max-instances",   MAX_INST,
            "--min-instances",   "0",
            "--port",            "8080",
            "--concurrency",     "80",
            "--set-env-vars",    f"AGENT_ID={agent_id}",
            "--format",          "json"
        ], capture_output=True, text=True, timeout=300)

        if res.returncode != 0:
            return {"success": False, "error": f"Cloud Run deploy failed:\n{res.stderr[:2000]}"}

        data = json.loads(res.stdout)
        url  = data.get("status", {}).get("url", "")

        # ── 5. Grant invoker so proxy can reach this service ───────────
        _grant_invoker(safe_name)

        return {
            "success":     True,
            "url":         url,
            "app_name":    safe_name,
            "image":       image_tag,
            "agent_id":    agent_id,
            "description": description,
            "language":    language,
        }

    except subprocess.TimeoutExpired as e:
        return {"success": False, "error": "Deploy pipeline timed out (>5 min). Check Cloud Run console."}
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def delete_app(app_name: str) -> dict:
    """Delete a Cloud Run service. Called when agent or admin removes an app."""
    safe_name = _sanitize(app_name)
    res = subprocess.run(
        ["gcloud", "run", "services", "delete", safe_name,
         "--region", CR_REGION, "--quiet"],
        capture_output=True, text=True, timeout=60
    )
    return {"deleted": res.returncode == 0, "error": res.stderr[:500] if res.returncode != 0 else ""}
