"""
LLM providers behind one interface.

Every provider except Claude speaks the OpenAI chat completions format, so one
client serves them all. Claude goes through the Anthropic SDK.
"""
import os
from dataclasses import dataclass
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.ai_settings import AISettings
from app.paths import ENV_FILE_LABEL
from app.services import api_keys
from app.services.llama_server import LOG_FILE, LlamaServerError, check_files, llama_server

LOCAL_MAX_TOKENS = 4096  # Stops a small model that got stuck repeating itself
LOCAL_TIMEOUT = 600  # Local models can take minutes to load and answer
CLOUD_TIMEOUT = 120
LIST_TIMEOUT = 10

LLAMACPP = "llamacpp"
# Saved next to the model names: the path of the llama-server program
LLAMACPP_SERVER_KEY = "llamacpp_server"


class LLMError(Exception):
    """A provider problem, worded for the user."""


@dataclass(frozen=True)
class Provider:
    id: str
    label: str
    default_model: str
    model_env: str
    base_url: Optional[str] = None
    base_url_env: Optional[str] = None  # Set for local servers only
    key_env: Optional[str] = None
    # LM Studio has no plain JSON mode. Enforcing our schema instead makes small models
    # worse: they repeat actions endlessly. There the prompt alone asks for JSON.
    has_json_mode: bool = True

    @property
    def is_local(self) -> bool:
        return self.key_env is None

    @property
    def saved_key(self) -> Optional[str]:
        """The key typed in the app."""
        return api_keys.load(self.key_env) if self.key_env else None

    @property
    def api_key(self) -> Optional[str]:
        """The key typed in the app wins over the one from .env."""
        if not self.key_env:
            return None
        return self.saved_key or os.getenv(self.key_env)

    @property
    def is_configured(self) -> bool:
        return self.is_local or bool(self.api_key)

    @property
    def url(self) -> Optional[str]:
        custom = os.getenv(self.base_url_env, "").rstrip("/") if self.base_url_env else ""
        if not custom:
            return self.base_url
        return custom if custom.endswith("/v1") else f"{custom}/v1"


PROVIDERS = {
    provider.id: provider
    for provider in (
        Provider(
            "ollama", "Ollama (local)", "qwen3.5:9b", "OLLAMA_MODEL",
            base_url="http://localhost:11434/v1", base_url_env="OLLAMA_BASE_URL",
        ),
        Provider(
            "lmstudio", "LM Studio (local)", "", "LMSTUDIO_MODEL",
            base_url="http://localhost:1234/v1", base_url_env="LMSTUDIO_BASE_URL",
            has_json_mode=False,
        ),
        # The model is the path of a GGUF file, and the app runs the server by itself
        Provider(LLAMACPP, "GGUF file (local)", "", "LLAMACPP_MODEL"),
        Provider(
            "openai", "OpenAI", "gpt-5.4-mini", "OPENAI_MODEL",
            base_url="https://api.openai.com/v1", key_env="OPENAI_API_KEY",
        ),
        Provider(
            "gemini", "Google Gemini", "gemini-3.8-flash", "GEMINI_MODEL",
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
            key_env="GEMINI_API_KEY",
        ),
        Provider(
            "groq", "Groq", "openai/gpt-oss-120b", "GROQ_MODEL",
            base_url="https://api.groq.com/openai/v1", key_env="GROQ_API_KEY",
        ),
        Provider(
            "mistral", "Mistral", "mistral-large-latest", "MISTRAL_MODEL",
            base_url="https://api.mistral.ai/v1", key_env="MISTRAL_API_KEY",
        ),
        Provider(
            "claude", "Anthropic Claude", "claude-opus-5-6", "CLAUDE_MODEL",
            key_env="ANTHROPIC_API_KEY",
        ),
    )
}


def available_providers() -> List[Provider]:
    """Only the desktop app may start programs. On a server it would let visitors do that."""
    is_desktop = bool(os.getenv("SCHEDULER_DESKTOP"))
    return [p for p in PROVIDERS.values() if p.id != LLAMACPP or is_desktop]


def get_provider(provider_id: str) -> Provider:
    for provider in available_providers():
        if provider.id == provider_id:
            return provider
    raise LLMError(f"Unknown LLM provider: {provider_id}")


def get_server_path(db: Session) -> str:
    row = db.query(AISettings).first()
    return (row.models if row else {}).get(LLAMACPP_SERVER_KEY, "")


def get_selection(db: Session) -> tuple[Provider, dict]:
    """The provider in use and the model of every provider.

    What was saved in the app wins over .env, which wins over the defaults.
    """
    row = db.query(AISettings).first()
    saved_models = row.models if row else {}
    provider_id = row.provider if row else os.getenv("LLM_PROVIDER", "ollama").lower()
    if provider_id == "local":  # Name used by older .env files
        provider_id = "ollama"

    models = {
        provider.id: saved_models.get(provider.id)
        or os.getenv(provider.model_env)
        or provider.default_model
        for provider in PROVIDERS.values()
    }
    return get_provider(provider_id), models


def save_selection(
    db: Session, provider: Provider, model: str, server_path: Optional[str] = None
) -> None:
    row = db.query(AISettings).first()
    if not row:
        row = AISettings(id=1, models={})
        db.add(row)
    row.provider = provider.id
    row.models = {**row.models, provider.id: model}
    if provider.id == LLAMACPP and server_path is not None:
        row.models = {**row.models, LLAMACPP_SERVER_KEY: server_path}
    db.commit()


def _sdk(provider: Provider):
    """The SDK that talks to the provider. Both name their errors the same.

    Imported on first use: they take seconds to load, and most launches never need them.
    """
    if provider.id == "claude":
        import anthropic

        return anthropic
    import openai

    return openai


def _explain(provider: Provider, exc: Exception) -> LLMError:
    sdk = _sdk(provider)
    if isinstance(exc, sdk.APITimeoutError):
        return LLMError(f"{provider.label} did not answer in time")
    if isinstance(exc, sdk.APIConnectionError):
        if provider.id == LLAMACPP:
            return LLMError(f"The model stopped. Details are in {LOG_FILE}")
        if provider.is_local:
            return LLMError(f"{provider.label} is not running at {provider.url}")
        return LLMError(f"Cannot connect to {provider.label}")
    is_key_rejected = isinstance(exc, sdk.AuthenticationError) or (
        # Gemini calls a wrong key a bad request
        isinstance(exc, sdk.BadRequestError) and "api key" in str(exc).lower()
    )
    if is_key_rejected:
        source = "" if provider.saved_key else f" from {provider.key_env}"
        return LLMError(f"{provider.label} rejected the API key{source}")
    return LLMError(f"{provider.label} error: {exc}")


def _sdk_errors(provider: Provider):
    sdk = _sdk(provider)
    return sdk.AnthropicError if provider.id == "claude" else sdk.OpenAIError


def _client(provider: Provider, timeout: float, url: Optional[str] = None):
    if not provider.is_configured:
        place = f"set {provider.key_env} in {ENV_FILE_LABEL}"
        if api_keys.get_storage_name():
            place = "add it in Settings > AI model"
        raise LLMError(f"{provider.label} needs a key: {place}")
    if provider.id == "claude":
        return _sdk(provider).AsyncAnthropic(api_key=provider.api_key, timeout=timeout)
    return _sdk(provider).AsyncOpenAI(
        api_key=provider.api_key or "local",  # Local servers ignore the key
        base_url=url or provider.url,
        timeout=timeout,
        max_retries=0 if provider.is_local else 2,
    )


async def list_models(provider: Provider) -> List[str]:
    """Names of the models the provider offers. Also shows whether it is reachable."""
    if provider.id == LLAMACPP:
        return []  # The user picks a file instead
    try:
        async with _client(provider, LIST_TIMEOUT) as client:
            names = [model.id async for model in client.models.list()]
    except _sdk_errors(provider) as exc:
        raise _explain(provider, exc) from exc
    # Gemini prefixes its names, but accepts them without the prefix
    return sorted(name.removeprefix("models/") for name in names)


async def warm_up(db: Session) -> None:
    """Load the model before the first request, if the app is the one that runs it."""
    provider, models = get_selection(db)
    if provider.id != LLAMACPP:
        return
    try:
        async with llama_server.use(get_server_path(db), models[LLAMACPP]):
            pass
    except LlamaServerError as exc:
        raise LLMError(str(exc)) from exc


async def complete_json(
    provider: Provider, model: str, messages: List[dict], server_path: str = ""
) -> str:
    """Ask the model for one JSON object. The caller still has to validate it."""
    if provider.id == LLAMACPP:
        try:
            async with llama_server.use(server_path, model) as url:
                return await _complete(provider, "local", messages, url)
        except LlamaServerError as exc:
            raise LLMError(str(exc)) from exc
    if not model:
        raise LLMError(f"Choose a model for {provider.label} in Settings")
    return await _complete(provider, model, messages)


async def _complete(
    provider: Provider, model: str, messages: List[dict], url: Optional[str] = None
) -> str:
    timeout = LOCAL_TIMEOUT if provider.is_local else CLOUD_TIMEOUT
    try:
        async with _client(provider, timeout, url) as client:
            if provider.id == "claude":
                return await _complete_claude(client, model, messages)

            extra = {}
            if provider.has_json_mode:
                extra["response_format"] = {"type": "json_object"}
            if provider.is_local:
                # Not for the cloud: its reasoning models reject both settings
                extra.update(temperature=0.1, presence_penalty=0, max_tokens=LOCAL_MAX_TOKENS)
            if provider.id == "ollama":
                # Reasoning takes minutes on a home computer and eats the token limit
                extra["reasoning_effort"] = "none"

            response = await client.chat.completions.create(
                model=model, messages=messages, **extra
            )
            return response.choices[0].message.content or ""
    except _sdk_errors(provider) as exc:
        raise _explain(provider, exc) from exc


async def _complete_claude(client, model: str, messages: List[dict]) -> str:
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    response = await client.messages.create(
        model=model,
        max_tokens=16000,
        system=system,
        messages=[m for m in messages if m["role"] != "system"],
    )
    if response.stop_reason == "refusal":
        raise LLMError("Claude declined this request")
    return "".join(block.text for block in response.content if block.type == "text")
