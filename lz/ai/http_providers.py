"""Adaptadores textuais das APIs oficiais do Groq, Gemini, OpenRouter e Ollama."""

import re
from decimal import Decimal
from urllib.parse import quote, urlencode

from ..core import LzError
from .credentials import credential
from .transport import ProviderError, events, json_response, limits, request

ENDPOINTS = {
    "groq": (("api.groq.com", 443, True), "/openai/v1/models"),
    "gemini": (("generativelanguage.googleapis.com", 443, True), "/v1beta/models?pageSize=100"),
    "openrouter": (("openrouter.ai", 443, True), "/api/v1/models"),
    "ollama": (("127.0.0.1", 11434, False), "/api/tags"),
}
LOCAL_RECOMMENDATIONS = ("qwen2.5:1.5b", "qwen2.5:3b", "gemma3:4b")
PRICE_FIELDS = ("prompt", "completion", "request")


def headers(provider):
    if provider == "ollama":
        return {}
    key = credential(provider)
    if not key:
        raise LzError("Chave ausente no chaveiro do sistema.")
    if provider == "gemini":
        return {"x-goog-api-key": key}
    return {"Authorization": "Bearer " + key}


def pricing(data):
    prices = data.get("pricing")
    if not isinstance(prices, dict):
        return {}
    result = {}
    for name in PRICE_FIELDS:
        value = prices.get(name)
        if isinstance(value, (str, int, float)) and re.fullmatch(r"\d{1,12}(?:\.\d{1,30})?", str(value)):
            result[name] = str(value)
    return result


def is_free(model, prices):
    return (model.endswith(":free") and model != "openrouter/free" and
            all(key in prices and Decimal(prices[key]) == 0 for key in ("prompt", "completion")) and
            Decimal(prices.get("request", "0")) == 0)


def local_model(data):
    name = data.get("name", "")
    digest = data.get("digest", "")
    return (isinstance(name, str) and not re.search(r"(^|[/:_-])cloud($|[/:_-])", name, re.I)
            and not data.get("remote_model") and not data.get("remote_host")
            and type(data.get("size")) is int and data["size"] > 0
            and isinstance(digest, str) and re.fullmatch(r"(?:sha256:)?[a-f0-9]{64}", digest))


def catalog(provider, cancel, auth=None):
    endpoint, path = ENDPOINTS[provider]
    auth = headers(provider) if auth is None else auth
    models, quota = [], {}
    for _ in range(10):
        with request(endpoint, path, auth, cancel) as response:
            data, quota = json_response(response), limits(response)
        items = data.get("models" if provider in {"gemini", "ollama"} else "data")
        if not isinstance(items, list):
            raise ProviderError("O catálogo do provedor está indisponível.")
        for row in items:
            if not isinstance(row, dict):
                continue
            identity = row.get("name" if provider in {"gemini", "ollama"} else "id")
            if not isinstance(identity, str) or not identity or len(identity) > 180:
                continue
            if provider == "gemini":
                if "generateContent" not in row.get("supportedGenerationMethods", []):
                    continue
                identity = identity.removeprefix("models/")
            if provider == "ollama" and not local_model(row):
                continue
            model = {"id": identity}
            if provider == "ollama":
                model["size_bytes"] = row["size"]
            elif provider == "openrouter":
                architecture = row.get("architecture", {})
                if isinstance(architecture, dict) and "text" not in architecture.get("output_modalities", ["text"]):
                    continue
                prices = pricing(row)
                model.update(prices_usd=prices, free=is_free(identity, prices))
            models.append(model)
        token = data.get("nextPageToken")
        if provider != "gemini" or not isinstance(token, str) or not token:
            break
        path = "/v1beta/models?" + urlencode({"pageSize": 100, "pageToken": token})
    return sorted(models, key=lambda entry: entry["id"]), quota


def api_request(provider, model, instructions, messages, allow_paid, strict):
    chat = [{"role": "system", "content": instructions}, *messages]
    if provider == "gemini":
        path = f"/v1beta/models/{quote(model, safe='')}:streamGenerateContent?alt=sse"
        return path, "sse", {
            "systemInstruction": {"parts": [{"text": instructions}]},
            "contents": [{"role": "model" if row["role"] == "assistant" else "user",
                          "parts": [{"text": row["content"]}]} for row in messages],
            "generationConfig": {"maxOutputTokens": 2048},
        }
    if provider == "ollama":
        return "/api/chat", "ndjson", {
            "model": model, "messages": chat, "stream": True, "keep_alive": 0,
            "options": {"num_ctx": 4096, "num_predict": 2048},
        }
    if provider == "groq":
        return "/openai/v1/chat/completions", "sse", {
            "model": model, "messages": chat, "stream": True, "max_completion_tokens": 2048,
        }
    routing = {"allow_fallbacks": False, "data_collection": "deny"}
    if strict:
        routing["zdr"] = True
    if not allow_paid:
        routing["max_price"] = dict.fromkeys(PRICE_FIELDS, 0)
    return "/api/v1/chat/completions", "sse", {
        "model": model, "messages": chat, "stream": True, "max_tokens": 2048,
        "stream_options": {"include_usage": True}, "provider": routing,
    }


def extract(provider, event):
    if provider == "gemini":
        chunks = [part["text"] for candidate in event.get("candidates", [])
                  for part in candidate.get("content", {}).get("parts", [])
                  if isinstance(part.get("text"), str) and not part.get("thought")]
        usage = event.get("usageMetadata", {})
        return "".join(chunks), {"input_tokens": usage.get("promptTokenCount"),
                                 "output_tokens": usage.get("candidatesTokenCount"),
                                 "total_tokens": usage.get("totalTokenCount")}
    if provider == "ollama":
        return event.get("message", {}).get("content", ""), {
            "input_tokens": event.get("prompt_eval_count"), "output_tokens": event.get("eval_count"),
        }
    choices = event.get("choices") or []
    delta = choices[0].get("delta", {}) if choices else {}
    usage = event.get("usage") or event.get("x_groq", {}).get("usage") or {}
    return delta.get("content") or "", {"input_tokens": usage.get("prompt_tokens"),
                                        "output_tokens": usage.get("completion_tokens"),
                                        "total_tokens": usage.get("total_tokens"),
                                        "cost_usd": usage.get("cost")}


def generate(provider, model, instructions, messages, cancel, emit, *, allow_paid, strict):
    endpoint, _ = ENDPOINTS[provider]
    auth = headers(provider)
    if provider == "ollama" or (provider == "openrouter" and not allow_paid):
        models, _ = catalog(provider, cancel, auth)
        chosen = next((item for item in models if item["id"] == model), None)
        if provider == "ollama" and not chosen:
            raise LzError("Selecione um modelo local já instalado no Ollama.")
        if provider == "openrouter" and (not chosen or not chosen["free"]):
            raise LzError("O modelo não está confirmado como gratuito. Confira o catálogo antes de autorizar cobrança.")
    path, protocol, payload = api_request(provider, model, instructions, messages, allow_paid, strict)
    usage = {}
    with request(endpoint, path, auth, cancel, payload) as response:
        for event in events(response, protocol, cancel):
            try:
                chunk, counts = extract(provider, event)
            except (TypeError, AttributeError, KeyError):
                raise ProviderError("Resposta incompatível com o formato esperado.") from None
            usage.update({key: value for key, value in counts.items() if type(value) in {int, float}})
            emit(chunk)
        return usage, limits(response)
