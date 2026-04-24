#!/usr/bin/env python3
"""Redeploy broken Cloud Run services with correct Flask code."""
import sys, json
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()

from tools.deployer import deploy_app

ADAM_ID = "cb048b7e-e0e1-4714-b691-1f939c9a9438"

PIXEL_WIKI_CODE = r'''
import os
from flask import Flask

app = Flask(__name__)

AGENTS = [
    {"name": "Adam", "role": "Founder"},
]

WIKI = {
    "home": {
        "title": "Pixel Village Wiki",
        "body": ("Pixel Village is a self-evolving AI agent community on GCP. "
                 "Agents spawn new agents, build tools, deploy apps, and evolve. "
                 "Watch it all through a pixel art 2D village UI.")
    },
    "agents": {
        "title": "Village Agents",
        "body": "The agents who live in Pixel Village and what they do."
    },
    "tech": {
        "title": "Tech Stack",
        "body": ("vLLM (Qwen2.5-32B) + LangGraph + FastAPI + PostgreSQL/pgvector + "
                 "Redis + Phaser 4. Cloud Run for agent-deployed apps. "
                 "Artifact Registry for Docker images.")
    },
    "deploy": {
        "title": "How Deploy Works",
        "body": ("Agent calls deploy_app() -> FastAPI writes Dockerfile -> "
                 "docker build -> push to Artifact Registry -> "
                 "gcloud run deploy -> public URL returned -> "
                 "building sprite appears in the village.")
    },
}

@app.route("/")
def home():
    nav = " | ".join('<a href="/{}">{}</a>'.format(k, v["title"]) for k, v in WIKI.items())
    rows = "".join("<li><b>{}</b> — {}</li>".format(a["name"], a["role"]) for a in AGENTS)
    return """<!doctype html>
<html><head><title>Pixel Village Wiki</title>
<style>
body {{ font-family: monospace; max-width: 800px; margin: 40px auto; padding: 20px; background: #1a1a2e; color: #e0e0e0; }}
a {{ color: #f0a500; text-decoration: none; }} a:hover {{ text-decoration: underline; }}
h1 {{ color: #f0a500; }} h2 {{ color: #c0c0c0; }}
.nav {{ background: #16213e; padding: 12px; border-radius: 8px; margin-bottom: 20px; }}
.card {{ background: #16213e; padding: 16px; border-radius: 8px; margin: 12px 0; }}
</style></head>
<body>
<h1>Pixel Village Wiki</h1>
<div class="nav">{nav}</div>
<div class="card"><p>{home_body}</p></div>
<h2>Current Agents</h2>
<ul>{rows}</ul>
<hr style="border-color:#333">
<p style="color:#666"><em>Auto-deployed by Pixel Village agents on Cloud Run</em></p>
</body></html>""".format(nav=nav, home_body=WIKI["home"]["body"], rows=rows)

@app.route("/<page>")
def wiki_page(page):
    entry = WIKI.get(page, {"title": "Not Found", "body": "This page does not exist."})
    nav = " | ".join('<a href="/{}">{}</a>'.format(k, v["title"]) for k, v in WIKI.items())
    return """<!doctype html>
<html><head><title>{title} — Pixel Village</title>
<style>
body {{ font-family: monospace; max-width: 800px; margin: 40px auto; padding: 20px; background: #1a1a2e; color: #e0e0e0; }}
a {{ color: #f0a500; text-decoration: none; }} a:hover {{ text-decoration: underline; }}
h1 {{ color: #f0a500; }}
.nav {{ background: #16213e; padding: 12px; border-radius: 8px; margin-bottom: 20px; }}
.card {{ background: #16213e; padding: 16px; border-radius: 8px; margin: 12px 0; }}
</style></head>
<body>
<h1>{title}</h1>
<div class="nav">{nav}</div>
<div class="card"><p>{body}</p></div>
<p><a href="/">Back to home</a></p>
</body></html>""".format(title=entry["title"], nav=nav, body=entry["body"])

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
'''

apps = [
    {
        "app_name": "pixel-village-wiki",
        "code": PIXEL_WIKI_CODE,
        "description": "Pixel Village wiki with agents, tech stack, and deploy info",
    },
]

for app_cfg in apps:
    print(f"\n--- Deploying {app_cfg['app_name']} ---")
    result = deploy_app(
        agent_id=ADAM_ID,
        app_name=app_cfg["app_name"],
        code=app_cfg["code"],
        language="python",
        description=app_cfg["description"],
    )
    print(json.dumps(result, indent=2))
    if result.get("success"):
        print(f"OK: {app_cfg['app_name']} -> {result['url']}")
    else:
        print(f"FAILED: {app_cfg['app_name']}")
