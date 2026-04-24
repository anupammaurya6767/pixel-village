"""
scripts/mock_llm.py
Minimal OpenAI-compatible server for local dev when you don't have Ollama.
Returns scripted responses that include SPAWN_AGENT directives so you can
test the spawn mechanic without a real LLM.

Usage:
  python scripts/mock_llm.py          # starts on port 11434
  Then set in .env: LLM_BASE_URL=http://localhost:11434/v1

Stop with Ctrl+C.
"""
import json
import time
import uuid
from http.server import HTTPServer, BaseHTTPRequestHandler

PORT = 11434

# Rotate through these responses to exercise different behaviours
_RESPONSES = [
    "Hello! I'm an Explorer in Pixel Village. My goal is to survey our surroundings and report findings.",
    "Understood. I'll get to work on this immediately.",
    (
        "I need help with research. Let me spawn a specialist:\n"
        'SPAWN_AGENT: role="Researcher" goal="Gather data about the village environment." '
        'reason="Exploration requires dedicated research capacity"'
    ),
    "I remember your previous message — you asked about my role in Pixel Village.",
    (
        "Good idea. I'll spawn two helpers:\n"
        'SPAWN_AGENT: role="Builder" goal="Construct basic infrastructure for the village." '
        'reason="Village needs physical structures"\n'
        'SPAWN_AGENT: role="Scout" goal="Map the surrounding terrain." '
        'reason="We need a map before expanding"'
    ),
]

_counter = 0


class MockHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"[mock-llm] {fmt % args}")

    def do_GET(self):
        if self.path == "/v1/models":
            self._json(200, {
                "object": "list",
                "data": [{"id": "mock-qwen-32b", "object": "model"}],
            })

    def do_POST(self):
        global _counter
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length)) if length else {}

        if self.path == "/v1/chat/completions":
            response_text = _RESPONSES[_counter % len(_RESPONSES)]
            _counter += 1

            self._json(200, {
                "id": f"chatcmpl-{uuid.uuid4().hex[:8]}",
                "object": "chat.completion",
                "created": int(time.time()),
                "model": body.get("model", "mock-qwen-32b"),
                "choices": [{
                    "index": 0,
                    "message": {"role": "assistant", "content": response_text},
                    "finish_reason": "stop",
                }],
                "usage": {"prompt_tokens": 50, "completion_tokens": 30, "total_tokens": 80},
            })
        else:
            self._json(404, {"error": "not found"})

    def _json(self, code: int, data: dict):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    server = HTTPServer(("0.0.0.0", PORT), MockHandler)
    print(f"🤖 Mock LLM server running on http://localhost:{PORT}/v1")
    print("   Set in .env: LLM_BASE_URL=http://localhost:11434/v1")
    print("   Set in .env: LLM_MODEL=mock-qwen-32b")
    print("   Responses rotate through scripted messages including SPAWN_AGENT directives")
    print("   Press Ctrl+C to stop\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nMock LLM server stopped")
