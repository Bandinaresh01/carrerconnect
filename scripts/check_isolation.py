"""Start two temporary loopback backends and verify the account boundary."""

import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

import instances


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def check():
    children = []
    try:
        accounts = []
        for name in ("alice", "bob"):
            port = free_port()
            instances.create(name, port)
            data = instances.configuration(name)
            accounts.append(data)
            subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "import instances,sys;instances.STORE=instances.Path(sys.argv[1]);instances.launch(sys.argv[2],'check')",
                    str(instances.STORE),
                    name,
                ],
                check=True,
            )
            child = subprocess.Popen(
                [
                    sys.executable,
                    "-c",
                    "import instances,sys;instances.STORE=instances.Path(sys.argv[1]);instances.launch(sys.argv[2],'local')",
                    str(instances.STORE),
                    name,
                ]
            )
            children.append(child)
        with httpx.Client(timeout=10) as c:
            for index, data in enumerate(accounts):
                base = "http://127.0.0.1:" + data["APP_PORT"]
                for _ in range(120):
                    if children[index].poll() is not None:
                        raise RuntimeError("Backend stopped")
                    try:
                        if c.get(base + "/health").is_success:
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(0.5)

                def headers(account, key="APP_TOKEN"):
                    return {
                        "authorization": "Bearer " + account[key],
                        "x-careerconnect": "1",
                        "accept": "application/json, text/event-stream",
                    }

                peer = accounts[1 - index]
                assert (
                    c.get(base + "/api/profile", headers=headers(peer)).status_code
                    == 401
                )
                assert (
                    c.get(base + "/api/profile", headers=headers(data)).json()[
                        "profile"
                    ]
                    == {}
                )
                c.put(
                    base + "/api/profile",
                    headers=headers(data),
                    json={"name": str(index)},
                ).raise_for_status()
                rpc = {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "get_candidate_profile", "arguments": {}},
                }
                assert (
                    c.post(
                        base + "/mcp", headers=headers(peer, "MCP_TOKEN"), json=rpc
                    ).status_code
                    == 401
                )
                assert c.post(
                    base + "/mcp", headers=headers(data, "MCP_TOKEN"), json=rpc
                ).json()["result"]["structuredContent"]["profile"]["name"] == str(index)
                assert c.get(base + "/api/profile").status_code == 401
                c.post(
                    base + "/api/login", headers=headers(data), json={}
                ).raise_for_status()
                assert c.get(base + "/api/profile").status_code == 200
        print("Two accounts isolated across REST, session cookies and MCP")
    finally:
        for child in children:
            child.terminate()
        for child in children:
            child.wait(timeout=30)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        instances.STORE = Path(folder)
        check()
