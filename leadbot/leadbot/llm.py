"""Подключение нейросетей. Поддерживаются YandexGPT (Yandex Cloud) и любой
OpenAI-совместимый API (агрегаторы с оплатой в рублях, DeepSeek, локальная Ollama и т.п.)."""

from __future__ import annotations

import logging
from typing import Protocol

import httpx

from .config import Settings

log = logging.getLogger(__name__)

YANDEX_URL = "https://llm.api.cloud.yandex.net/foundationModels/v1/completion"


class LLMError(Exception):
    pass


class LLM(Protocol):
    name: str

    async def complete(self, system: str, messages: list[dict[str, str]], max_tokens: int = 500) -> str:
        """messages: [{"role": "user" | "assistant", "text": "..."}]"""
        ...


class DisabledLLM:
    name = "none"

    async def complete(self, system: str, messages: list[dict[str, str]], max_tokens: int = 500) -> str:
        raise LLMError("нейросеть не подключена")


class YandexGPT:
    name = "yandex"

    def __init__(self, http: httpx.AsyncClient, api_key: str, folder_id: str, model: str, timeout: int = 30):
        self.http = http
        self.api_key = api_key
        self.folder_id = folder_id
        self.model = model
        self.timeout = timeout

    async def complete(self, system: str, messages: list[dict[str, str]], max_tokens: int = 500) -> str:
        body = {
            "modelUri": f"gpt://{self.folder_id}/{self.model}",
            "completionOptions": {"stream": False, "temperature": 0.3, "maxTokens": str(max_tokens)},
            "messages": [{"role": "system", "text": system}]
            + [{"role": m["role"], "text": m["text"]} for m in messages],
        }
        headers = {"Authorization": f"Api-Key {self.api_key}", "x-folder-id": self.folder_id}
        try:
            resp = await self.http.post(YANDEX_URL, json=body, headers=headers, timeout=self.timeout)
        except httpx.HTTPError as err:
            raise LLMError(f"YandexGPT недоступен: {err}") from err
        if resp.status_code != 200:
            raise LLMError(f"YandexGPT ответил {resp.status_code}: {resp.text[:300]}")
        try:
            alt = resp.json()["result"]["alternatives"][0]
            text = alt["message"]["text"]
        except (KeyError, IndexError, ValueError) as err:
            raise LLMError(f"непонятный ответ YandexGPT: {resp.text[:300]}") from err
        if alt.get("status") in {"ALTERNATIVE_STATUS_CONTENT_FILTER"}:
            raise LLMError("ответ заблокирован фильтром YandexGPT")
        return text


class OpenAICompatible:
    name = "openai"

    def __init__(self, http: httpx.AsyncClient, base_url: str, api_key: str, model: str, timeout: int = 30):
        self.http = http
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    async def complete(self, system: str, messages: list[dict[str, str]], max_tokens: int = 500) -> str:
        body = {
            "model": self.model,
            "temperature": 0.3,
            "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}]
            + [{"role": m["role"], "content": m["text"]} for m in messages],
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}
        try:
            resp = await self.http.post(
                f"{self.base_url}/chat/completions", json=body, headers=headers, timeout=self.timeout
            )
        except httpx.HTTPError as err:
            raise LLMError(f"нейросеть недоступна: {err}") from err
        if resp.status_code != 200:
            raise LLMError(f"нейросеть ответила {resp.status_code}: {resp.text[:300]}")
        try:
            return resp.json()["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, ValueError, TypeError) as err:
            raise LLMError(f"непонятный ответ нейросети: {resp.text[:300]}") from err


def build_llm(settings: Settings, http: httpx.AsyncClient) -> LLM:
    if settings.llm_provider == "yandex" and settings.ai_configured:
        return YandexGPT(http, settings.yandex_api_key, settings.yandex_folder_id, settings.yandex_model, settings.llm_timeout)
    if settings.llm_provider == "openai" and settings.ai_configured:
        return OpenAICompatible(
            http, settings.openai_base_url, settings.openai_api_key, settings.openai_model, settings.llm_timeout
        )
    if settings.llm_provider != "none":
        log.warning("LLM_PROVIDER=%s, но ключи не заполнены — бот работает без нейросети", settings.llm_provider)
    return DisabledLLM()
