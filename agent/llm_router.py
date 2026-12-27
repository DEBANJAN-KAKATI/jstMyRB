"""Optional AI providers (Gemini, OpenAI, Anthropic, Ollama) over plain HTTPS, with a response cache.

The app works without any of them. Calls are only made when the person has
configured a provider and asks for an AI feature.
"""
import hashlib
import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from agent.db import db
from path_utils import get_writable_dir

SETTINGS_PATH = os.path.join(get_writable_dir("data"), "settings.json")
OLLAMA_ENDPOINT = "http://localhost:11434/api/generate"
PROVIDERS = ("gemini", "openai", "anthropic", "ollama")

# Tried in order. Set "<provider>_model" in settings to use a different one.
DEFAULT_MODELS: Dict[str, List[str]] = {
    "gemini": ["gemini-3.6-flash", "gemini-3.1-flash-lite", "gemini-flash-latest"],
    "openai": ["gpt-4o-mini"],
    "anthropic": ["claude-sonnet-5-6"],
    "ollama": ["llama3.2"],
}
# List prices in US dollars per million tokens (input, output), December 2026. Only used to show an estimate.
PRICES: Dict[str, Tuple[float, float]] = {
    "gemini-3.6-flash": (1.50, 7.50),
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "gpt-4o-mini": (0.15, 0.60),
    "claude-sonnet-5-6": (2.00, 10.00),
}
ENV_KEYS = {
    "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "openai": ("OPENAI_API_KEY",),
    "anthropic": ("ANTHROPIC_API_KEY",),
}


def load_settings() -> Dict[str, Any]:
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(settings: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(SETTINGS_PATH), exist_ok=True)
    with open(SETTINGS_PATH, "w", encoding="utf-8") as handle:
        json.dump(settings, handle, indent=2)
    try:
        os.chmod(SETTINGS_PATH, 0o600)  # holds API keys
    except OSError:
        pass


def estimate_cost(provider: str, model: str, tokens_in: int, tokens_out: int) -> Optional[float]:
    """Approximate cost in US dollars, or None when the model's price is not known."""
    if provider == "ollama":
        return 0.0
    price = PRICES.get(model)
    return (tokens_in * price[0] + tokens_out * price[1]) / 1_000_000 if price else None


def extract_json(raw: str) -> Optional[Any]:
    """Parse JSON from a reply, tolerating a code fence or text around it."""
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        return json.loads(raw[start:end + 1])
    except ValueError:
        return None


class LLMRouter:
    def __init__(self) -> None:
        self.last_error = ""

    # -- configuration ----------------------------------------------------
    def get_api_key(self, provider: str) -> Optional[str]:
        saved = load_settings().get(f"{provider}_api_key")
        return saved or next((os.environ[name] for name in ENV_KEYS.get(provider, ()) if os.environ.get(name)), None)

    def resolve_provider(self) -> Optional[str]:
        """The provider to use, or None when the person has not set one up."""
        chosen = load_settings().get("llm_provider", "auto")
        if chosen == "ollama":
            return "ollama"
        if chosen in PROVIDERS and self.get_api_key(chosen):
            return chosen
        return next((p for p in PROVIDERS if p != "ollama" and self.get_api_key(p)), None)

    def is_available(self) -> bool:
        return self.resolve_provider() is not None

    # -- generation -------------------------------------------------------
    def generate_json(self, prompt: str, system_prompt: str = "", temperature: float = 0.2, purpose: str = "general") -> Optional[Dict[str, Any]]:
        raw = self.generate_text(prompt, f"{system_prompt}\nReturn only valid JSON.".strip(), temperature, purpose, require_json=True)
        data = extract_json(raw) if raw else None
        if raw and not isinstance(data, dict):
            self.last_error = "The reply was not valid JSON."
        return data if isinstance(data, dict) else None

    def generate_text(self, prompt: str, system_prompt: str = "", temperature: float = 0.2, purpose: str = "general", require_json: bool = False) -> Optional[str]:
        self.last_error = ""
        provider = self.resolve_provider()
        if not provider:
            self.last_error = "No AI provider is set up."
            return None
        custom = load_settings().get(f"{provider}_model")
        models = [custom] if custom else DEFAULT_MODELS[provider]
        key = hashlib.sha256(f"{provider}:{models}:{system_prompt}:{prompt}".encode("utf-8")).hexdigest()
        cached = db.get_cache(key)
        if cached and cached.get("text"):
            return cached["text"]

        for model in models:
            try:
                text, tokens_in, tokens_out = getattr(self, f"_call_{provider}")(model, prompt, system_prompt, temperature, require_json)
            except urllib.error.HTTPError as error:
                self.last_error = self._explain(provider, error)
                if error.code in (401, 403):
                    break  # a different model will not help
                continue
            except (urllib.error.URLError, OSError, ValueError, KeyError, IndexError, TypeError) as error:
                self.last_error = f"{provider.capitalize()} could not be reached or sent an unexpected reply ({type(error).__name__})."
                continue
            if text and text.strip():
                db.log_api_usage(provider, model, tokens_in, tokens_out, purpose)
                db.set_cache(key, {"text": text, "provider": provider, "model": model})
                self.last_error = ""
                return text
            self.last_error = f"{provider.capitalize()} sent an empty reply."
        return None

    @staticmethod
    def _explain(provider: str, error: urllib.error.HTTPError) -> str:
        reason = {400: "rejected the request", 401: "rejected the API key", 403: "rejected the API key", 404: "does not offer this model", 429: "says the usage limit is reached"}
        return f"{provider.capitalize()} {reason.get(error.code, 'returned an error')} (HTTP {error.code})."

    @staticmethod
    def _post(url: str, payload: Dict[str, Any], headers: Dict[str, str], timeout: int = 60) -> Dict[str, Any]:
        request = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json", **headers})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    def _call_gemini(self, model: str, prompt: str, system: str, temperature: float, as_json: bool) -> Tuple[str, int, int]:
        payload: Dict[str, Any] = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": {"temperature": temperature}}
        if system:
            payload["systemInstruction"] = {"parts": [{"text": system}]}
        if as_json:
            payload["generationConfig"]["responseMimeType"] = "application/json"
        data = self._post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", payload, {"x-goog-api-key": self.get_api_key("gemini") or ""})
        text = "".join(part.get("text", "") for part in data["candidates"][0]["content"]["parts"] if not part.get("thought"))
        usage = data.get("usageMetadata", {})
        return text, usage.get("promptTokenCount", 0), usage.get("candidatesTokenCount", 0)

    def _call_openai(self, model: str, prompt: str, system: str, temperature: float, as_json: bool) -> Tuple[str, int, int]:
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        payload: Dict[str, Any] = {"model": model, "messages": messages}
        if as_json:
            payload["response_format"] = {"type": "json_object"}
        data = self._post("https://api.openai.com/v1/chat/completions", payload, {"Authorization": f"Bearer {self.get_api_key('openai')}"})
        usage = data.get("usage", {})
        return data["choices"][0]["message"]["content"], usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)

    def _call_anthropic(self, model: str, prompt: str, system: str, temperature: float, as_json: bool) -> Tuple[str, int, int]:
        payload: Dict[str, Any] = {"model": model, "max_tokens": 8192, "messages": [{"role": "user", "content": prompt}]}
        if system:
            payload["system"] = system
        data = self._post("https://api.anthropic.com/v1/messages", payload, {"x-api-key": self.get_api_key("anthropic") or "", "anthropic-version": "2023-06-01"})
        usage = data.get("usage", {})
        return "".join(block.get("text", "") for block in data["content"] if block.get("type") == "text"), usage.get("input_tokens", 0), usage.get("output_tokens", 0)

    def _call_ollama(self, model: str, prompt: str, system: str, temperature: float, as_json: bool) -> Tuple[str, int, int]:
        payload: Dict[str, Any] = {"model": model, "prompt": prompt, "system": system, "stream": False, "options": {"temperature": temperature}}
        if as_json:
            payload["format"] = "json"
        data = self._post(load_settings().get("ollama_endpoint") or OLLAMA_ENDPOINT, payload, {}, timeout=180)
        return data.get("response", ""), data.get("prompt_eval_count", 0), data.get("eval_count", 0)


router = LLMRouter()
