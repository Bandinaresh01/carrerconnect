import base64
import os

from .test_contacts import CSV
from .test_jobs import JOB
from .test_parsing import doc


def test_mcp(client):
    client.post("/api/jobs", json=JOB)
    client.headers.update(
        {"host": "localhost:3000", "accept": "application/json, text/event-stream"}
    )

    def rpc(method, **params):
        return client.post(
            "/mcp", json=dict(jsonrpc="2.0", id=1, method=method, params=params)
        )

    assert rpc("tools/list").status_code == 401
    client.headers["authorization"] = "Bearer " + os.environ["MCP_TOKEN"]
    tools = rpc("tools/list").json()["result"]["tools"]
    assert len(tools) == 17

    def call(name, **args):
        r = rpc("tools/call", name=name, arguments=args).json()["result"]
        assert not r.get("isError"), r
        return r["structuredContent"]

    assert (
        call(
            "upload_master_resume",
            filename="cv.docx",
            content_base64=base64.b64encode(doc()).decode(),
        )["name"]
        == "Test User"
    )
    assert call("get_candidate_profile")["profile"]["skills"]
    assert call("search_jobs", query="Python", refresh=False)["jobs"]
    assert call("get_job_details", job_id=1)["title"] == JOB["title"]
    assert call("match_jobs_with_resume")["matches"]
    assert call("tailor_resume", job_id=1)["id"] == 1
    assert call("get_resume_download_link", resume_id=1)["authentication_required"]
    assert rpc(
        "tools/call", name="upload_resume_to_google_drive", arguments={"resume_id": 1}
    ).json()["result"]["isError"]
    assert (
        call(
            "import_linkedin_connections", content_base64=base64.b64encode(CSV).decode()
        )["imported"]
        == 1
    )
    assert call("find_company_connections", company="Example")["contacts"]
    ranked = call("find_company_connections", company="Example", job_id=1)["contacts"][
        0
    ]
    assert ranked["points"]["company"] == 25 and ranked["score"] == sum(
        ranked["points"].values()
    )
    assert call("generate_referral_message", contact_id=1, job_id=1)["length"] <= 200
    assert call("get_job_application_history")["history"] == []
