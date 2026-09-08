from jarvis.core.config import LLMSettings
from jarvis.core.llm import LLMError, query_llm


SETTINGS = LLMSettings("http://localhost:11434", "test-model", 0.2, 10)


class StreamingClient:
    def __init__(self):
        self.request = None

    def chat(self, **kwargs):
        self.request = kwargs
        return iter(
            [
                {"message": {"content": "Hello"}},
                {"message": {"content": " world"}},
            ]
        )


def test_query_llm_returns_and_streams_response():
    client = StreamingClient()
    streamed = []

    answer = query_llm("Hi", context="Be helpful.", tools=[], on_token=streamed.append, settings=SETTINGS, client=client)

    assert answer == "Hello world"
    assert streamed == ["Hello", " world"]
    assert client.request["model"] == "test-model"
    assert client.request["messages"] == [
        {"role": "system", "content": "Be helpful."},
        {"role": "user", "content": "Hi"},
    ]


class RefusingClient:
    def chat(self, **kwargs):
        raise ConnectionRefusedError("Connection refused")


def test_query_llm_explains_unavailable_ollama():
    try:
        query_llm("Hi", settings=SETTINGS, client=RefusingClient())
    except LLMError as exc:
        assert "Cannot reach Ollama" in str(exc)
    else:
        raise AssertionError("Expected an LLMError")
