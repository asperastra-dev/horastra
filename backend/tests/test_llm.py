import asyncio
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.schemas.ai_commands import SchedulePlan
from app.services import llm

KEYS = ("OPENAI_API_KEY", "GEMINI_API_KEY", "GROQ_API_KEY", "MISTRAL_API_KEY", "ANTHROPIC_API_KEY")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    names = [*KEYS, "LLM_PROVIDER", "OLLAMA_BASE_URL", "LMSTUDIO_BASE_URL"]
    names += [provider.model_env for provider in llm.PROVIDERS.values()]
    for name in names:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def server(monkeypatch):
    """A minimal OpenAI-compatible server; returns the chat requests it received."""
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def reply(self, body):
            data = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self.reply({"object": "list", "data": [
                {"id": name, "object": "model", "created": 0, "owned_by": "x"}
                for name in ("model-b", "models/model-a")]})

        def do_POST(self):
            length = int(self.headers["Content-Length"])
            requests.append(json.loads(self.rfile.read(length)))
            self.reply({"id": "1", "object": "chat.completion", "created": 0, "model": "m",
                        "choices": [{"index": 0, "finish_reason": "stop", "message": {
                            "role": "assistant",
                            "content": '{"response_type": "analyze", "summary": "Fine"}'}}]})

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    # No /v1 on purpose: it is added when missing
    monkeypatch.setenv("OLLAMA_BASE_URL", f"http://127.0.0.1:{httpd.server_port}")
    yield requests
    httpd.shutdown()
    httpd.server_close()


def choose(client, provider, model):
    return client.put("/api/ai/settings", json={"provider": provider, "model": model})


def models_of(settings):
    return {provider["id"]: provider["model"] for provider in settings["providers"]}


def test_choice_is_saved_and_models_are_remembered(client):
    assert client.get("/api/ai/settings").json()["provider"] == "ollama"
    choose(client, "ollama", "my-local")
    settings = choose(client, "openai", "my-cloud").json()
    assert settings["provider"] == "openai"
    assert models_of(settings)["ollama"] == "my-local"
    assert models_of(settings)["openai"] == "my-cloud"


def test_env_sets_the_default_choice(client, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_MODEL", "from-env")
    settings = client.get("/api/ai/settings").json()
    assert settings["provider"] == "groq"
    assert models_of(settings)["groq"] == "from-env"


def test_unknown_provider_is_rejected(client):
    assert choose(client, "nope", "x").status_code == 400


def test_keys_are_not_exposed(client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "secret-value")
    response = client.get("/api/ai/settings")
    assert "secret-value" not in response.text
    configured = {p["id"] for p in response.json()["providers"] if p["is_configured"]}
    assert configured == {"ollama", "lmstudio", "openai"}


def test_models_are_listed(client, server):
    response = client.get("/api/ai/models", params={"provider": "ollama"})
    assert response.json() == ["model-a", "model-b"]


def test_plan_uses_the_chosen_local_model(client, server):
    choose(client, "ollama", "my-local")
    response = client.post("/api/ai/plan", json={"prompt": "how is my day"}).json()
    assert response["success"], response["error"]
    assert response["plan"]["summary"] == "Fine"
    request = server[0]
    assert request["model"] == "my-local"
    assert request["response_format"] == {"type": "json_object"}
    assert request["reasoning_effort"] == "none"


def test_errors_tell_what_to_do(client, monkeypatch):
    monkeypatch.setenv("LMSTUDIO_BASE_URL", "http://127.0.0.1:9/v1")
    choose(client, "lmstudio", "x")
    assert "is not running at" in client.post("/api/ai/plan", json={"prompt": "x"}).json()["error"]
    choose(client, "openai", "x")
    assert "OPENAI_API_KEY" in client.post("/api/ai/plan", json={"prompt": "x"}).json()["error"]


def test_plan_without_actions_is_invalid():
    with pytest.raises(ValueError, match="requires at least one action"):
        SchedulePlan.model_validate({"response_type": "plan", "summary": "Moved it"})


def test_claude_gets_system_prompt_separately(monkeypatch):
    sent = {}

    class Block:
        def __init__(self, type, text=""):
            self.type, self.text = type, text

    class Client:
        class messages:
            @staticmethod
            async def create(**kwargs):
                sent.update(kwargs)
                return type("R", (), {"stop_reason": "end_turn",
                                      "content": [Block("thinking"), Block("text", "{}")]})

    messages = [{"role": "system", "content": "rules"}, {"role": "user", "content": "hi"}]
    assert asyncio.run(llm._complete_claude(Client, "m", messages)) == "{}"
    assert sent["system"] == "rules"
    assert [m["role"] for m in sent["messages"]] == ["user"]
    assert "temperature" not in sent


FAKE_SERVER = """#!{python}
import json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
if "broken" in sys.argv[sys.argv.index("--model") + 1]:
    sys.exit("error: cannot read the model")
class Handler(BaseHTTPRequestHandler):
    def reply(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        self.reply({{"status": "ok"}})
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.reply({{"choices": [{{"message": {{"role": "assistant",
            "content": '{{"response_type": "analyze", "summary": "From a file"}}'}}}}]}})
    def log_message(self, *args):
        pass
HTTPServer(("127.0.0.1", int(sys.argv[sys.argv.index("--port") + 1])), Handler).serve_forever()
"""


@pytest.fixture
def gguf(monkeypatch, tmp_path):
    """The desktop app with a stand-in for llama-server; saves the choice of a model file."""
    monkeypatch.setenv("SCHEDULER_DESKTOP", "1")
    server_path = tmp_path / "llama-server"
    server_path.write_text(FAKE_SERVER.format(python=sys.executable))
    server_path.chmod(0o755)

    def choose_file(client, name="model.gguf"):
        model_path = tmp_path / name
        model_path.touch()
        body = {"provider": "llamacpp", "model": str(model_path), "server_path": str(server_path)}
        return client.put("/api/ai/settings", json=body)

    yield choose_file
    llm.llama_server.stop()


@pytest.mark.skipif(os.name == "nt", reason="the stand-in server is a script")
def test_app_runs_the_model_file_itself(client, gguf):
    assert gguf(client).status_code == 200
    assert client.post("/api/ai/warmup").status_code == 204
    process = llm.llama_server._process
    response = client.post("/api/ai/plan", json={"prompt": "how is my day"}).json()
    assert response["plan"]["summary"] == "From a file", response["error"]
    assert llm.llama_server._process is process  # The same one, not started again

    choose(client, "ollama", "x")
    assert process.poll() is not None


@pytest.mark.skipif(os.name == "nt", reason="the stand-in server is a script")
def test_model_file_that_does_not_start_is_explained(client, gguf):
    gguf(client, "broken.gguf")
    error = client.post("/api/ai/plan", json={"prompt": "x"}).json()["error"]
    assert "cannot read the model" in error


def test_only_llama_server_can_be_started(client, monkeypatch, tmp_path):
    model = tmp_path / "m.gguf"
    model.touch()
    other = tmp_path / "other.exe"
    other.touch()
    body = {"provider": "llamacpp", "model": str(model), "server_path": str(other)}
    assert client.put("/api/ai/settings", json=body).status_code == 400  # Not the desktop app
    monkeypatch.setenv("SCHEDULER_DESKTOP", "1")
    response = client.put("/api/ai/settings", json=body)
    assert response.status_code == 400 and "llama-server is not found" in response.text
