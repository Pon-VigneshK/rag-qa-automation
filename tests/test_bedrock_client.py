"""Tests for the Amazon Bedrock client's request shaping."""
# Import json to inspect request bodies
import json
# Import pytest for assertions and fixtures
import pytest
# Import the botocore error the retry path handles
from botocore.exceptions import ClientError
# Import the client under test
from core.bedrock_client import BedrockClient
# Import settings so the temperature behaviour can be toggled
from config.settings import settings
# Import the stub helpers
from tests.conftest import ScriptedRuntime, text_turn


@pytest.fixture
def client(scripted_runtime):
    """A Bedrock client backed by the scripted runtime."""
    # Install the stub, then hand back a client using it
    runtime = scripted_runtime()
    instance = BedrockClient()
    instance._runtime = runtime
    return instance


def test_generate_text_builds_a_converse_request(client):
    """generate_text sends the prompt and system prompt in Converse format."""
    client._runtime.script = [text_turn("stub answer")]
    client._runtime.router = None

    answer = client.generate_text("Write a test case", system_prompt="You are a QA expert.")

    assert answer == "stub answer"
    request = client._runtime.requests[-1]
    assert request["modelId"] == client.text_model
    assert request["messages"] == [{"role": "user", "content": [{"text": "Write a test case"}]}]
    assert request["system"] == [{"text": "You are a QA expert."}]


def test_temperature_is_omitted_by_default(client):
    """Newer Claude models reject sampling parameters, so temperature is opt-in."""
    client._runtime.script = [text_turn("ok")]
    client._runtime.router = None

    client.generate_text("hi")

    assert "temperature" not in client._runtime.requests[-1]["inferenceConfig"]
    assert client._runtime.requests[-1]["inferenceConfig"]["maxTokens"] > 0


def test_temperature_is_sent_when_enabled(client, monkeypatch):
    """Setting BEDROCK_USE_TEMPERATURE opts back in for models that accept it."""
    monkeypatch.setattr(settings, "bedrock_use_temperature", True)
    client._runtime.script = [text_turn("ok")]
    client._runtime.router = None

    client.generate_text("hi")

    assert client._runtime.requests[-1]["inferenceConfig"]["temperature"] == settings.temperature


def test_a_model_rejecting_temperature_is_retried_without_it(client, monkeypatch):
    """A ValidationException naming temperature retries once without sampling params."""
    monkeypatch.setattr(settings, "bedrock_use_temperature", True)

    attempts = {"count": 0}

    def router(system, kwargs):
        """Fail the first call the way Bedrock does, then succeed."""
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise ClientError(
                {"Error": {"Code": "ValidationException",
                           "Message": "temperature is not supported for this model"}},
                "Converse",
            )
        return text_turn("retried")

    client._runtime.router = router

    assert client.generate_text("hi") == "retried"
    assert "temperature" in client._runtime.requests[0]["inferenceConfig"]
    assert "temperature" not in client._runtime.requests[1]["inferenceConfig"]


def test_analyze_image_sends_raw_bytes_and_the_right_format(client, tmp_path):
    """Converse takes image bytes with a format string, not base64."""
    # A minimal but valid PNG header is enough - the stub never decodes it
    image = tmp_path / "screen.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 128)

    client._runtime.script = [text_turn("a login form")]
    client._runtime.router = None

    assert client.analyze_image(str(image), "Describe it") == "a login form"

    content = client._runtime.requests[-1]["messages"][0]["content"]
    assert content[0]["image"]["format"] == "png"
    assert isinstance(content[0]["image"]["source"]["bytes"], bytes)
    assert content[1]["text"] == "Describe it"


def test_unsupported_image_types_are_rejected_before_calling_bedrock(client, tmp_path):
    """An unsupported extension fails fast rather than inside the API."""
    image = tmp_path / "screen.bmp"
    image.write_bytes(b"BM")

    with pytest.raises(ValueError, match="Unsupported image type"):
        client.analyze_image(str(image), "Describe it")

    assert not client._runtime.requests


@pytest.mark.parametrize(
    "model_id,expected_keys",
    [
        ("amazon.titan-embed-text-v2:0", {"inputText", "dimensions", "normalize"}),
        ("amazon.titan-embed-text-v1", {"inputText"}),
        ("cohere.embed-english-v3", {"texts", "input_type"}),
    ],
)
def test_embedding_payloads_match_the_model_family(client, model_id, expected_keys):
    """Each embedding model family takes a different request body."""
    client.embed_model = model_id

    body = json.loads(client._embed_payload("patient registration"))

    assert set(body) == expected_keys


def test_embedding_responses_are_parsed_per_family():
    """Titan returns one vector, Cohere returns a list of them."""
    assert BedrockClient._parse_embedding("amazon.titan-embed-text-v2:0", {"embedding": [1, 2]}) == [1, 2]
    assert BedrockClient._parse_embedding("cohere.embed-english-v3", {"embeddings": [[3, 4]]}) == [3, 4]


def test_extract_text_joins_text_blocks_and_ignores_tool_blocks():
    """A response can interleave text and toolUse blocks."""
    response = {"output": {"message": {"content": [
        {"text": "hello "}, {"toolUse": {"name": "x"}}, {"text": "world"},
    ]}}}

    assert BedrockClient.extract_text(response) == "hello world"


def test_streaming_yields_text_deltas(client):
    """stream_text turns the event stream into text fragments."""
    assert list(client.stream_text("stream please")) == ["hel", "lo"]


def test_chat_moves_system_turns_into_the_system_field(client):
    """Converse carries system prompts separately from the message list."""
    client._runtime.script = [text_turn("hi there")]
    client._runtime.router = None

    client.chat([
        {"role": "system", "content": "Be terse."},
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "hello"},
        {"role": "user", "content": "again"},
    ])

    request = client._runtime.requests[-1]
    assert request["system"] == [{"text": "Be terse."}]
    assert [message["role"] for message in request["messages"]] == ["user", "assistant", "user"]
