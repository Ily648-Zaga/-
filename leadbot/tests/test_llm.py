import json

import httpx
import pytest

from leadbot.llm import YANDEX_URL, DisabledLLM, LLMError, OpenAICompatible, YandexGPT, build_llm

from conftest import make_settings, run


def _client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_yandex_request_format_and_parsing():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["headers"] = dict(request.headers)
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"result": {"alternatives": [{"message": {"role": "assistant", "text": "Здравствуйте!"},
                                                "status": "ALTERNATIVE_STATUS_FINAL"}]}},
        )

    async def scenario():
        async with _client(handler) as http:
            llm = YandexGPT(http, "KEY", "FOLDER", "yandexgpt-lite/latest")
            answer = await llm.complete("система", [{"role": "user", "text": "привет"}], max_tokens=100)
        assert answer == "Здравствуйте!"

    run(scenario())
    assert seen["url"] == YANDEX_URL
    assert seen["headers"]["authorization"] == "Api-Key KEY"
    assert seen["headers"]["x-folder-id"] == "FOLDER"
    body = seen["body"]
    assert body["modelUri"] == "gpt://FOLDER/yandexgpt-lite/latest"
    assert body["completionOptions"]["maxTokens"] == "100"
    assert body["messages"][0] == {"role": "system", "text": "система"}
    assert body["messages"][1] == {"role": "user", "text": "привет"}


def test_openai_compatible_request_and_errors():
    seen = {}

    def ok(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "Ответ"}}]})

    async def scenario():
        async with _client(ok) as http:
            llm = OpenAICompatible(http, "https://api.example.ru/v1/", "SECRET", "some-model")
            assert await llm.complete("sys", [{"role": "user", "text": "q"}]) == "Ответ"

        async with _client(lambda r: httpx.Response(402, text="no money")) as http:
            llm = OpenAICompatible(http, "https://api.example.ru/v1", "SECRET", "m")
            with pytest.raises(LLMError, match="402"):
                await llm.complete("sys", [{"role": "user", "text": "q"}])

        async with _client(lambda r: httpx.Response(200, json={"weird": True})) as http:
            llm = YandexGPT(http, "K", "F", "m")
            with pytest.raises(LLMError):
                await llm.complete("sys", [{"role": "user", "text": "q"}])

        with pytest.raises(LLMError):
            await DisabledLLM().complete("s", [])

    run(scenario())
    assert seen["url"] == "https://api.example.ru/v1/chat/completions"
    assert seen["auth"] == "Bearer SECRET"
    assert seen["body"]["messages"] == [{"role": "system", "content": "sys"}, {"role": "user", "content": "q"}]


def test_build_llm_selects_provider():
    async def scenario():
        async with httpx.AsyncClient() as http:
            assert build_llm(make_settings(), http).name == "none"
            assert build_llm(make_settings(LLM_PROVIDER="yandex"), http).name == "none"  # нет ключей
            s = make_settings(LLM_PROVIDER="yandex", YANDEX_API_KEY="k", YANDEX_FOLDER_ID="f")
            assert build_llm(s, http).name == "yandex"
            s = make_settings(LLM_PROVIDER="openai", OPENAI_BASE_URL="https://x/v1", OPENAI_API_KEY="k", OPENAI_MODEL="m")
            assert build_llm(s, http).name == "openai"

    run(scenario())
