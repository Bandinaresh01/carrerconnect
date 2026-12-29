import httpx

from backend.app.integrations import ranking


def test_provider(monkeypatch):
    monkeypatch.setattr(ranking.settings, "ai_provider", "ollama")

    def respond(*a, **kw):
        assert "format" in kw["json"]
        return httpx.Response(
            200,
            request=httpx.Request("POST", "http://localhost"),
            json={"response": '{"skills":[1,0],"projects":[0]}'},
        )

    monkeypatch.setattr(httpx, "post", respond)
    assert ranking.rank({"skills": ["SQL", "Python"]}, "Python")["skills"] == [1, 0]
    monkeypatch.setattr(ranking.settings, "ai_provider", "openai")
    monkeypatch.setattr(
        httpx,
        "post",
        lambda *a, **kw: httpx.Response(
            200,
            request=httpx.Request("POST", "https://example.org"),
            json={"choices": [{"message": {"content": "bad output"}}]},
        ),
    )
    assert ranking.rank({}, "Python") is None
