"""The knowledge backend setting: env wins, else the saved value, else local; changeable without a restart."""

import pytest

from hoardtest import make_services
from hypatia import knowledge_backend as kb
from hypatia.agent_tools import call_tool
from hypatia.config import Config

URL = "/api/settings/knowledge-backend"


def auth(client):
    return {"Authorization": f"Bearer {client.services.token}"}


def test_default_is_local_and_reported_as_default(client):
    block = client.get("/api/health").json()["knowledgeBackend"]
    assert block["backend"] == "local" and block["effectiveBackend"] == "local" and block["source"] == "default"
    state = client.get(URL, headers=auth(client)).json()
    assert state["backend"] == "local" and state["source"] == "default" and state["saved"] is None


def test_put_applies_at_once_and_health_shows_the_setting(client):
    res = client.put(URL, headers=auth(client), json={"backend": " Shadow "})
    assert res.status_code == 200
    body = res.json()
    assert body["backend"] == "shadow" and body["effectiveBackend"] == "shadow" and body["source"] == "setting"
    assert body["saved"] == "shadow"
    assert client.services.config.knowledge_backend == "shadow"  # what the next library search reads
    block = client.get("/api/health").json()["knowledgeBackend"]
    assert block["backend"] == "shadow" and block["source"] == "setting"
    client.put(URL, headers=auth(client), json={"backend": "mopple"})
    block = client.get("/api/health").json()["knowledgeBackend"]
    assert block["backend"] == "mopple" and block["effectiveBackend"] == "mopple" and block["source"] == "setting"
    client.put(URL, headers=auth(client), json={"backend": "local"})
    assert client.get("/api/health").json()["knowledgeBackend"]["backend"] == "local"


def test_routes_need_the_token(client):
    assert client.get(URL).status_code == 401
    assert client.put(URL, json={"backend": "shadow"}).status_code == 401
    assert client.put(URL, headers={"Authorization": "Bearer wrong"}, json={"backend": "shadow"}).status_code == 401
    assert client.services.config.knowledge_backend == "local" and kb.saved(client.services) is None


def test_invalid_value_is_a_clear_error_and_changes_nothing(client):
    client.put(URL, headers=auth(client), json={"backend": "shadow"})
    res = client.put(URL, headers=auth(client), json={"backend": "bogus"})
    assert res.status_code == 400
    assert "bogus" in res.json()["error"] and "local, shadow, mopple" in res.json()["error"]
    assert client.services.config.knowledge_backend == "shadow" and kb.saved(client.services) == "shadow"
    assert client.put(URL, headers=auth(client), json={}).status_code == 400


def test_saved_value_survives_a_restart(tmp_path, clock):
    first = make_services(tmp_path, clock)
    kb.set_backend(first, "shadow")
    first.stop()
    second = make_services(tmp_path, clock)
    try:
        assert second.config.knowledge_backend == "local"
        kb.apply_saved(second)
        assert second.config.knowledge_backend == "shadow" and second.config.knowledge_backend_source == "setting"
    finally:
        second.stop()


def test_env_wins_over_the_saved_value(tmp_path, clock):
    svc = make_services(tmp_path, clock, knowledge_backend="local", knowledge_backend_source="env")
    try:
        svc.store.kv_set(kb.KV_KEY, "shadow")
        kb.apply_saved(svc)
        assert svc.config.knowledge_backend == "local"
        state = kb.set_backend(svc, "mopple")  # saved for when the variable goes, not applied now
        assert state["backend"] == "local" and state["source"] == "env" and state["saved"] == "mopple" and state["note"]
    finally:
        svc.stop()


def test_a_corrupt_saved_value_is_ignored(services):
    services.store.kv_set(kb.KV_KEY, "nonsense")
    kb.apply_saved(services)
    assert services.config.knowledge_backend == "local" and services.config.knowledge_backend_source == "default"


def test_config_source_from_env(monkeypatch):
    def cfg(value):
        monkeypatch.delenv("HYPATIA_KNOWLEDGE_BACKEND", raising=False)
        if value is not None:
            monkeypatch.setenv("HYPATIA_KNOWLEDGE_BACKEND", value)
        return Config.from_env()
    assert cfg(None).knowledge_backend_source == "default"
    assert cfg("").knowledge_backend_source == "default"
    assert cfg("local").knowledge_backend_source == "env"
    assert cfg("shadow").knowledge_backend_source == "env"
    assert cfg("bogus").knowledge_backend_source == "default"  # an invalid variable does not hide the setting


def test_agent_tool_reads_and_changes(services):
    assert call_tool(services, "knowledge_backend", {})["backend"] == "local"
    out = call_tool(services, "knowledge_backend", {"backend": "shadow"})
    assert out["backend"] == "shadow" and out["source"] == "setting" and services.config.knowledge_backend == "shadow"
    with pytest.raises(ValueError, match="local, shadow, mopple"):
        call_tool(services, "knowledge_backend", {"backend": "elsewhere"})
    assert services.config.knowledge_backend == "shadow"


def test_agent_tool_over_http_rejects_invalid(client):
    res = client.post("/api/agent/call", headers=auth(client),
                      json={"name": "knowledge_backend", "arguments": {"backend": "nope"}})
    assert res.status_code == 400 and "nope" in res.json()["error"]
    res = client.post("/api/agent/call", headers=auth(client),
                      json={"name": "knowledge_backend", "arguments": {"backend": "shadow"}})
    assert res.status_code == 200 and res.json()["backend"] == "shadow"