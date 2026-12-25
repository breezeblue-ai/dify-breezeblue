import json

import httpx
import pytest
from dify_plugin.errors.model import (
    CredentialsValidateFailedError,
    InvokeAuthorizationError,
    InvokeBadRequestError,
    InvokeConnectionError,
    InvokeRateLimitError,
    InvokeServerUnavailableError,
)

from breeze import validate
from models.tts.tts import BreezeBlueTTS, audio_frames, segments

KEY = "test-only"
MODEL = "breeze-tts-2.6"
SETTINGS = {"breeze_api_key": KEY, "voice_ids": "first, second"}


@pytest.fixture
def serve(monkeypatch):
    def configure(handler):
        transport = httpx.MockTransport(handler)
        monkeypatch.setattr(httpx.Client, "_transport_for_url", lambda self, url: transport)

    return configure


def invoke(text="Hello!", voice="", credentials=SETTINGS):
    return BreezeBlueTTS([]).invoke(MODEL, "example", credentials, text, voice)


def mp3(content=b"mp3"):
    return httpx.Response(200, headers={"content-type": "audio/mpeg"}, content=content)


def test_request_and_segment_order(serve):
    bodies = []

    def handler(req):
        assert req.method == "POST"
        assert req.headers["xi-api-key"] == KEY
        assert str(req.url) == (
            "https://api.breeze.blue/v1/text-to-speech/first/stream?"
            "output_format=mp3&enable_logging=false"
        )
        bodies.append(json.loads(req.content))
        return mp3(b"mp3" + bytes([len(bodies)]))

    serve(handler)
    text = "A" * 895 + "。"
    rest = "Long sentence " * 8
    assert b"".join(invoke(text + rest)) == b"mp3\x01mp3\x02"
    assert bodies == [{"model_id": MODEL, "text": part} for part in [text, rest]]


@pytest.mark.parametrize(
    "text",
    ["a" * 1000, "文" * 2100, "word " * 310, "!" + "🙂" * 1001, "a" * 995 + ". short"],
)
def test_boundaries(text):
    parts = list(segments(text))
    assert "".join(parts) == text
    assert max(map(len, parts)) <= 1000


def test_synthesis_options(serve):
    def handler(req):
        assert req.url.path.endswith("/second/stream")
        assert json.loads(req.content) == {
            "model_id": MODEL,
            "text": "Hello!",
            "language_code": "en",
            "voice_settings": {"speed": 0.5, "volume": 2.0},
            "instructions": "Calm",
        }
        return mp3()

    serve(handler)
    settings = dict(SETTINGS, language_code="EN", speed="0.5", volume="2", instructions=" Calm ")
    assert b"".join(invoke(voice="second", credentials=settings)) == b"mp3"


def test_public_and_pinned_voice_isolation(serve):
    public = {"name": "A", "voice_id": "a", "visibility": "public"}
    private = {"name": "B", "voice_id": "b", "visibility": "private"}

    def handler(req):
        if req.url.path == "/v1/voices":
            return httpx.Response(200, json={"voices": [public, private]})
        if req.url.path == "/v1/voices/b":
            return httpx.Response(200, json=private)
        pytest.fail("unexpected synthesis")

    serve(handler)
    tts = BreezeBlueTTS([])
    creds = {"breeze_api_key": KEY}
    assert tts.get_tts_model_voices(MODEL, creds) == [{"name": "A", "value": "a"}]
    assert len(tts.get_tts_model_voices(MODEL, SETTINGS)) == 2
    for settings, voice in [(creds, "b"), (creds, "../a"), (SETTINGS, "a")]:
        with pytest.raises(InvokeBadRequestError):
            list(invoke(voice=voice, credentials=settings))


def test_validation_uses_only_metadata(serve):
    def handler(req):
        assert req.method == "GET" and req.url.path == "/v1/models"
        return httpx.Response(200, json=[{"model_id": MODEL, "languages": [{"language_id": "zh"}]}])

    serve(handler)
    validate(dict(SETTINGS, language_code="zh"), MODEL)
    for extra in [
        {"language_code": "ja"},
        {"volume": "NaN"},
        {"speed": "2.1"},
        {"voice_ids": "../x"},
    ]:
        with pytest.raises(CredentialsValidateFailedError):
            validate({**SETTINGS, **extra}, MODEL)


@pytest.mark.parametrize(
    "status,expected",
    [
        (307, InvokeServerUnavailableError),
        (401, InvokeAuthorizationError),
        (422, InvokeBadRequestError),
        (429, InvokeRateLimitError),
        (503, InvokeServerUnavailableError),
    ],
)
def test_sanitized_errors_without_replay(serve, status, expected):
    calls = []

    def handler(req):
        calls.append(req)
        return httpx.Response(status, text=KEY, headers={"location": "https://example.org"})

    serve(handler)
    with pytest.raises(expected) as error:
        list(invoke())
    assert len(calls) == 1
    assert KEY not in str(error.value)


@pytest.mark.parametrize("cancel", [False, True])
def test_close_after_first_chunk(serve, cancel):
    events = []

    class Stream(httpx.SyncByteStream):
        def __iter__(self):
            yield b"one"
            raise httpx.ReadError(KEY)

        def close(self):
            events.append("closed")

    def handler(req):
        events.append("sent")
        return httpx.Response(200, headers={"content-type": "audio/mpeg"}, stream=Stream())

    serve(handler)
    output = invoke("a" * 1100)
    assert next(output) == b"one"
    if cancel:
        output.close()
    else:
        with pytest.raises(InvokeConnectionError) as error:
            next(output)
        assert KEY not in str(error.value)
    assert events == ["sent", "closed"]


@pytest.mark.parametrize("step", [1, 3, 10, 23, 512])
def test_mp3_tag_may_span_network_chunks(step):
    audio = b"\xff\xf3audioID3rest"
    data = b"ID3\x04\x00\x00\x00\x00\x01\x02" + bytes(130) + audio
    chunks = (data[i : i + step] for i in range(0, len(data), step))
    assert b"".join(audio_frames(chunks)) == audio
    assert b"".join(audio_frames(iter([audio]))) == audio


@pytest.mark.parametrize("data", [b"", b"ID3", b"ID3\x04" + bytes(6), b"ID3" + bytes(6) + b"\xff"])
def test_empty_or_bad_audio(data):
    with pytest.raises(InvokeServerUnavailableError):
        list(audio_frames(iter([data])))


@pytest.mark.parametrize(
    "status,code", [(429, "GENERATION_CONCURRENCY_EXCEEDED"), (502, "UPSTREAM_GENERATION_ERROR")]
)
def test_retry_only_failed_segment(serve, monkeypatch, status, code):
    calls = []
    delays = []
    monkeypatch.setattr("breeze.time.sleep", delays.append)

    def handler(req):
        calls.append(json.loads(req.content)["text"])
        if len(calls) == 2:
            return httpx.Response(status, json={"code": code, "meta": {"retry_after_ms": 600}})
        return mp3()

    serve(handler)
    first = "a" * 1000
    assert b"".join(invoke(first + "tail")) == b"mp3mp3"
    assert calls == [first, "tail", "tail"]
    assert delays == [0.6]


@pytest.mark.parametrize("hint,count", [("1", 2), ("20", 1), ("nan", 1)])
def test_bounded_retry(serve, monkeypatch, hint, count):
    calls = []
    monkeypatch.setattr("breeze.time.sleep", lambda delay: None)

    def handler(req):
        calls.append(req)
        return httpx.Response(
            429, headers={"Retry-After": hint}, json={"code": "GENERATION_CONCURRENCY_EXCEEDED"}
        )

    serve(handler)
    with pytest.raises(InvokeRateLimitError):
        list(invoke())
    assert len(calls) == count


def test_gpu_unavailable_on_follow_up(serve, monkeypatch):
    delays = []
    monkeypatch.setattr("breeze.time.sleep", delays.append)
    responses = iter(
        [
            mp3(b"first"),
            httpx.Response(
                502, json={"error": {"code": "gpu_unavailable", "message": "gpu_unavailable"}}
            ),
            mp3(b"next"),
        ]
    )
    serve(lambda req: next(responses))
    assert b"".join(invoke("First")) == b"first"
    assert b"".join(invoke("Next")) == b"next"
    assert len(delays) == 1


def test_gpu_retries_use_fresh_connections_and_stop(serve, monkeypatch):
    delays = []
    clients = []
    monkeypatch.setattr("breeze.time.sleep", delays.append)
    original = httpx.Client.stream

    def record_client(client, *args, **kwargs):
        clients.append(client)
        return original(client, *args, **kwargs)

    monkeypatch.setattr(httpx.Client, "stream", record_client)
    serve(lambda req: httpx.Response(502, json={"error": {"code": "gpu_unavailable"}}))
    with pytest.raises(InvokeServerUnavailableError):
        list(invoke())
    assert len(set(clients)) == 3
    assert all(client.is_closed for client in clients)
    assert delays == [0.25, 0.5]
