import pytest

from app.services import llm

KEY = "sk-test-1234567890-abcd"


@pytest.fixture(autouse=True)
def desktop(monkeypatch):
    monkeypatch.setenv("SCHEDULER_DESKTOP", "1")
    for provider in llm.PROVIDERS.values():
        if provider.key_env:
            monkeypatch.delenv(provider.key_env, raising=False)


def save(client, key=KEY, provider="openai"):
    return client.put(f"/api/ai/keys/{provider}", json={"key": key})


def openai_of(response):
    return next(p for p in response.json()["providers"] if p["id"] == "openai")


def test_key_from_the_app_works_at_once_and_wins_over_env(client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "from-env-1234567890-wxyz")
    assert openai_of(client.get("/api/ai/settings"))["key_source"] == "env"

    response = save(client, f"  {KEY}\n")
    assert openai_of(response)["key_source"] == "app"
    assert openai_of(response)["key_end"] == "abcd"
    assert KEY not in response.text
    assert llm.PROVIDERS["openai"].api_key == KEY

    response = client.delete("/api/ai/keys/openai")
    assert openai_of(response)["key_source"] == "env"
    assert llm.PROVIDERS["openai"].api_key == "from-env-1234567890-wxyz"


def test_deleting_a_missing_key_is_fine(client):
    response = client.delete("/api/ai/keys/openai")
    assert response.status_code == 200
    assert openai_of(response)["is_configured"] is False


@pytest.mark.parametrize("key", ["", "short", "ключ-ключ-ключ-ключ", "two words are not a key"])
def test_wrong_keys_are_rejected(client, key_storage, key):
    assert save(client, key).status_code == 400
    assert key_storage.keys == {}


def test_local_and_unknown_providers_have_no_keys(client):
    assert save(client, provider="ollama").status_code == 400
    assert save(client, provider="nope").status_code == 400


def test_only_the_desktop_app_keeps_keys(client, monkeypatch, key_storage):
    save(client)
    monkeypatch.delenv("SCHEDULER_DESKTOP")
    response = client.get("/api/ai/settings")
    assert response.json()["key_storage"] is None
    assert openai_of(response)["is_configured"] is False
    assert save(client, "another-key-1234567890").status_code == 400
    client.delete("/api/ai/keys/openai")
    assert list(key_storage.keys.values()) == [KEY]


def test_broken_storage_is_explained_without_the_key(client, monkeypatch, key_storage, caplog):
    def fail(*args):
        raise OSError("locked")

    monkeypatch.setattr(key_storage, "set_password", fail)
    response = save(client)
    assert response.status_code == 400 and "Cannot save the key" in response.text
    monkeypatch.setattr(key_storage, "get_password", fail)
    monkeypatch.setenv("OPENAI_API_KEY", "from-env")
    assert openai_of(client.get("/api/ai/settings"))["key_source"] == "env"
    assert KEY not in response.text + caplog.text


def test_export_has_no_keys(client):
    save(client)
    response = client.get("/api/data/export")
    assert response.status_code == 200
    assert KEY not in response.text


def test_message_says_where_to_add_a_key(client, monkeypatch):
    client.put("/api/ai/settings", json={"provider": "openai", "model": "x"})
    ask = lambda: client.post("/api/ai/plan", json={"prompt": "x"}).json()["error"]
    assert "Settings > AI model" in ask()
    monkeypatch.delenv("SCHEDULER_DESKTOP")
    assert "OPENAI_API_KEY" in ask()
