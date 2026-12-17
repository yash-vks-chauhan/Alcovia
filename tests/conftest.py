import pytest
from fastapi.testclient import TestClient

from alcovia.main import create_app


@pytest.fixture
def journal(tmp_path):
    return tmp_path / "actions_log.jsonl"


@pytest.fixture
def client(journal):
    with TestClient(create_app(journal)) as client:
        yield client


@pytest.fixture
def call(client):
    def post(tool, caller, **args):
        role = {"S": "teen", "C": "coach", "P": "parent"}[caller[0]]
        response = client.post(
            f"/tools/{tool}", json={"caller_id": caller, "role": role, "args": args}
        )
        assert response.status_code == 200
        body = response.json()
        if body["ok"]:
            assert set(body) == {"ok", "data"}
        else:
            assert set(body) == {"ok", "error"}
            assert set(body["error"]) == {"code", "message"}
            assert body["error"]["message"]
        return body

    return post
