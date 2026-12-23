import json

from fastapi.testclient import TestClient
from agent_demo import app

url = "/api/v1/sessions/1"
payload = {"message": " hi "}

with TestClient(app) as client:
    assert client.post(url + "/chat", json=payload).status_code == 401
    client.headers["Authorization"] = "Bearer demo-token"
    result = client.post(url + "/chat", json=payload)
    assert result.status_code == 200
    assert result.json() == {"session_id": 1, "reply": "Echo: hi"}

    for body in ({}, {"message": " "}, {"message": "hi", "role": "system"}):
        assert client.post(url + "/chat", json=body).status_code == 422

    for sid, expected in [(0, 422), (2, 404)]:
        path = f"/api/v1/sessions/{sid}/chat"
        assert client.post(path, json=payload).status_code == expected

    stream = client.post(url + "/stream", json=payload)
    assert stream.status_code == 200
    assert stream.headers["content-type"].startswith("text/event-stream")
    lines = stream.text.splitlines()
    events = [s[7:] for s in lines if s.startswith("event: ")]
    data = [json.loads(s[6:]) for s in lines if s.startswith("data: ")]
    assert events == ["delta", "delta", "done"]
    assert "".join(d["text"] for d in data[:-1]) == result.json()["reply"]
    assert data[-1] == {"session_id": 1}

print("OK")