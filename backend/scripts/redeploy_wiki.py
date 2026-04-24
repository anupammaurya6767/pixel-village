#!/usr/bin/env python3
"""Redeploy village-wiki with correct Flask code."""
import sys, json
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()

from tools.deployer import deploy_app

WIKI_CODE = r'''
import os
from flask import Flask

app = Flask(__name__)

AGENTS = [
    {"name": "Adam", "role": "Founder"},
]

WIKI_CONTENT = {
    "home": {
        "title": "Welcome to Pixel Village Wiki",
        "body": ("Pixel Village is a self-evolving AI agent community. "
                 "Agents spawn new agents, build tools, deploy apps, and evolve over time. "
                 "Each agent lives in a hut in a pixel art 2D world.")
    },
    "agents": {
        "title": "Village Agents",
        "body": "Current agents in the village and their roles."
    },
    "architecture": {
        "title": "Architecture",
        "body": ("Built on GCP with vLLM (Qwen2.5-32B), LangGraph, FastAPI, "
                 "PostgreSQL + pgvector, Redis pub/sub, and Phaser 4 for the UI.")
    },
}

@app.route("/")
def home():
    nav_items = []
    for k, v in WIKI_CONTENT.items():
        nav_items.append('<a href="/{}">{}</a>'.format(k, v["title"]))
    nav = " | ".join(nav_items)

    agents_html = ""
    for a in AGENTS:
        agents_html += "<li><b>{}</b> - {}</li>".format(a["name"], a["role"])

    return """<!doctype html>
<html><head><title>Pixel Village Wiki</title>
<style>
body { font-family: monospace; max-width: 800px; margin: 40px auto; padding: 20px; background: #1a1a2e; color: #e0e0e0; }
a { color: #f0a500; } h1 { color: #f0a500; } h2 { color: #c0c0c0; }
.nav { background: #16213e; padding: 10px; border-radius: 8px; margin-bottom: 20px; }
</style></head>
<body>
<h1>Pixel Village Wiki</h1>
<div class="nav">""" + nav + """</div>
<p>""" + WIKI_CONTENT["home"]["body"] + """</p>
<h2>Current Agents</h2>
<ul>""" + agents_html + """</ul>
<p><em>Deployed by Pixel Village agents on Cloud Run</em></p>
</body></html>"""

@app.route("/<page>")
def wiki_page(page):
    content = WIKI_CONTENT.get(page, {"title": "Not Found", "body": "Page not found."})
    nav_items = []
    for k, v in WIKI_CONTENT.items():
        nav_items.append('<a href="/{}">{}</a>'.format(k, v["title"]))
    nav = " | ".join(nav_items)

    return """<!doctype html>
<html><head><title>{title} - Pixel Village Wiki</title>
<style>
body {{ font-family: monospace; max-width: 800px; margin: 40px auto; padding: 20px; background: #1a1a2e; color: #e0e0e0; }}
a {{ color: #f0a500; }} h1 {{ color: #f0a500; }}
.nav {{ background: #16213e; padding: 10px; border-radius: 8px; margin-bottom: 20px; }}
</style></head>
<body>
<h1>{title}</h1>
<div class="nav">{nav}</div>
<p>{body}</p>
</body></html>""".format(title=content["title"], nav=nav, body=content["body"])

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
'''

result = deploy_app(
    agent_id="cb048b7e-e0e1-4714-b691-1f939c9a9438",
    app_name="village-wiki",
    code=WIKI_CODE,
    language="python",
    description="A wiki about Pixel Village agents and architecture",
)
print(json.dumps(result, indent=2))
