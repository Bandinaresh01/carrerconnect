def test_preferences(client):
    p = client.get("/api/profile").json()["preferences"]
    assert "Hyderabad" in p["locations"]
    assert client.put("/api/preferences", json={"roles": []}).status_code == 422
    assert (
        client.put("/api/preferences", json={**p, "locations": ["Chennai"]}).status_code
        == 200
    )
    assert client.get("/api/profile").json()["preferences"]["locations"] == ["Chennai"]
    client.headers.clear()
    assert client.get("/api/profile").status_code == 401


def test_cookie_and_request_guard(client):
    assert client.post("/api/login", json={}).status_code == 200
    assert client.cookies.get("owner") not in client.headers["authorization"]
    del client.headers["authorization"]
    assert client.get("/api/profile").status_code == 200
    assert client.post("/api/logout", json={}).status_code == 200
    assert client.get("/api/profile").status_code == 401
    client.headers.clear()
    assert client.post("/api/login", json={}).status_code == 403
