"""
Test 4: FastAPI endpoints.
Uses httpx TestClient — no live server needed.
Run: python tests/test_api.py
"""
import sys
sys.path.insert(0, ".")

from fastapi.testclient import TestClient
from api.main import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    print("✓ GET /health → 200 ok")


def test_create_agent():
    r = client.post("/agents", json={
        "role": "Scout",
        "goal": "Explore and report back.",
        "name": "Scout-Test",
    })
    assert r.status_code == 201, f"Got {r.status_code}: {r.text}"
    data = r.json()
    assert "agent_id" in data
    assert data["role"] == "Scout"
    print(f"✓ POST /agents → agent_id={data['agent_id'][:8]}")
    return data["agent_id"]


def test_list_agents():
    r = client.get("/agents")
    assert r.status_code == 200
    agents = r.json()
    assert isinstance(agents, list)
    print(f"✓ GET /agents → {len(agents)} agents")


def test_chat(agent_id: str):
    r = client.post(f"/agents/{agent_id}/chat", json={
        "message": "Hello, what is your role?"
    })
    assert r.status_code == 200, f"Got {r.status_code}: {r.text}"
    data = r.json()
    assert "response" in data
    assert len(data["response"]) > 5
    print(f"✓ POST /agents/:id/chat → {len(data['response'])} char response")


def test_spawn_endpoint():
    r = client.post("/spawn", json={
        "role": "Analyst",
        "goal": "Analyse village data.",
        "reason": "API test spawn",
    })
    assert r.status_code == 201, f"Got {r.status_code}: {r.text}"
    data = r.json()
    assert "agent_id" in data
    print(f"✓ POST /spawn → {data['name']} [{data['role']}]")


def test_spawn_tree():
    r = client.get("/spawn-tree")
    assert r.status_code == 200
    data = r.json()
    assert "events" in data
    print(f"✓ GET /spawn-tree → {len(data['events'])} events")


def test_404_agent():
    r = client.post("/agents/nonexistent-id/chat", json={"message": "hi"})
    assert r.status_code == 404
    print("✓ GET /agents/bad-id → 404 (correct)")


if __name__ == "__main__":
    print("=== API Tests ===\n")
    test_health()
    agent_id = test_create_agent()
    test_list_agents()
    test_chat(agent_id)
    test_spawn_endpoint()
    test_spawn_tree()
    test_404_agent()
    print("\n✅ All API tests PASSED")
