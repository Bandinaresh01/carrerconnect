CSV = b"""Notes:
Export
First Name,Last Name,URL,Email Address,Company,Position,Connected On
Priya,Rao,https://www.linkedin.com/in/priya/,test@example.org,Example India Pvt. Ltd.,Developer,10 Mar 2026
Fake,User,https://www.linkedin.com.evil/in/someone,,Example,Analyst,
"""


def test_contacts(client):
    for _ in range(2):
        assert client.post(
            "/api/contacts", files={"file": ("Connections.csv", CSV)}
        ).json() == {"imported": 1, "skipped": 1}
    data = client.get("/api/contacts?company=Example").json()
    assert len(data) == 1 and data[0]["connected"] == "10 Mar 2026"
    assert client.get("/api/contacts?company=Exam").json() == []
