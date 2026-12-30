import pytest

import instances


def test_accounts(tmp_path, monkeypatch):
    monkeypatch.setattr(instances, "STORE", tmp_path)
    instances.create("first", 3101)
    instances.create("second", 3102)
    a, b = map(instances.configuration, ["first", "second"])
    for key in (
        "APP_TOKEN",
        "TOKEN_KEY",
        "MCP_TOKEN",
        "DATABASE_URL",
        "POSTGRES_PASSWORD",
        "BASE_URL",
    ):
        assert a[key] and b[key] and a[key] != b[key]
    with pytest.raises(ValueError):
        instances.create("third", 3102)
    with pytest.raises(ValueError):
        instances.create("../root", 3103)
    with pytest.raises(FileExistsError):
        instances.create("first", 3104)
    assert instances.configuration("first") == a


def test_pre_linkedin_instance(tmp_path, monkeypatch):
    monkeypatch.setattr(instances, "STORE", tmp_path)
    file = instances.create("old", 3199)
    file.write_text(
        "\n".join(
            line
            for line in file.read_text().splitlines()
            if not line.startswith("LINKEDIN_")
        )
    )
    config = instances.configuration("old")
    assert (
        config["LINKEDIN_CLIENT_ID"]
        == config["LINKEDIN_CLIENT_SECRET"]
        == config["LINKEDIN_REDIRECT_URI"]
        == ""
    )
