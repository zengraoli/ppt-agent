def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_create_list_delete(client):
    a = client.post("/api/conversations", json={}).json()
    b = client.post("/api/conversations", json={"title": "课程汇报"}).json()
    assert a["title"] == "新对话" and b["title"] == "课程汇报"
    ids = [c["id"] for c in client.get("/api/conversations").json()]
    assert set(ids) == {a["id"], b["id"]}
    assert client.patch(f"/api/conversations/{a['id']}", json={"title": "改名"}).json()["title"] == "改名"
    d = client.get(f"/api/conversations/{b['id']}").json()
    assert d["messages"] == [] and d["stage"] == "intake"
    assert client.delete(f"/api/conversations/{a['id']}").json()["ok"]
    assert [c["id"] for c in client.get("/api/conversations").json()] == [b["id"]]
    assert client.get(f"/api/conversations/{a['id']}").status_code == 404


def test_messages_cascade(client):
    from app import db
    from app.store import add_message, list_messages
    c = client.post("/api/conversations", json={}).json()
    s = db.SessionLocal()
    add_message(s, c["id"], "user", "text", {"text": "hi"})
    add_message(s, c["id"], "tool", "tool_result", {"call_id": "x", "output": "{}"})
    assert [m.seq for m in list_messages(s, c["id"])] == [1, 2]
    detail = client.get(f"/api/conversations/{c['id']}").json()
    assert [m["kind"] for m in detail["messages"]] == ["text"]
    client.delete(f"/api/conversations/{c['id']}")
    assert list_messages(s, c["id"]) == []
    s.close()
