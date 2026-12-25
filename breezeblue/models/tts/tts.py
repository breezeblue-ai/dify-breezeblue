import re
from collections.abc import Iterator

from dify_plugin import TTSModel
from dify_plugin.errors.model import (
    InvokeAuthorizationError,
    InvokeBadRequestError,
    InvokeConnectionError,
    InvokeRateLimitError,
    InvokeServerUnavailableError,
)

from breeze import options, select_voice, synthesize, validate, voices

LIMIT = 1000
BOUNDARIES = (re.compile(r"[。！？!?\n]|\.(?=\s)"), re.compile(r"\s"))


def segments(text: str) -> Iterator[str]:
    """Prefer whole sentences, then words, then the provider's character limit."""
    start = 0
    while start < len(text):
        end = start + LIMIT
        if end < len(text):
            for boundary in BOUNDARIES:
                cut = max((m.end() for m in boundary.finditer(text, start, end)), default=0)
                if cut > start:
                    end = cut
                    break
        part = text[start:end]
        if part.strip():
            yield part
        start = end


def audio_frames(chunks: Iterator[bytes]) -> Iterator[bytes]:
    """Remove a leading ID3v2 tag so a segment never inserts metadata between MP3 frames."""
    prefix = b""
    for chunk in chunks:
        prefix += chunk
        if len(prefix) < 3:
            continue
        if not prefix.startswith(b"ID3"):
            break
        if len(prefix) < 10:
            continue
        # ID3v2 encodes the payload length in four 7-bit bytes, excluding the header.
        size = 0
        for byte in prefix[6:10]:
            if byte & 0x80:
                raise InvokeServerUnavailableError("Invalid MP3 metadata size.")
            size = (size << 7) | byte
        if prefix[3] == 4 and prefix[5] & 0x10:
            size += 10  # Optional ID3v2.4 footer.
        prefix = prefix[10:]
        while len(prefix) <= size:
            size -= len(prefix)
            prefix = next(chunks, None)
            if prefix is None:
                raise InvokeServerUnavailableError("Missing MP3 audio after metadata.")
        prefix = prefix[size:]
        break
    else:
        raise InvokeServerUnavailableError("Empty or truncated Breeze audio.")
    yield prefix
    yield from chunks


class BreezeBlueTTS(TTSModel):
    def validate_credentials(self, model: str, credentials: dict, user: str | None = None) -> None:
        validate(credentials, model)

    def get_tts_model_voices(
        self, model: str, credentials: dict, language: str | None = None
    ) -> list:
        available = voices(credentials)
        return [{"name": name, "value": value} for value, name in available.items()]

    def _invoke(self, model, tenant_id, credentials, content_text, voice, user=None):
        if not content_text.strip():
            raise InvokeBadRequestError("Enter text to synthesize.")
        body = {"model_id": model, **options(credentials)}
        selected = select_voice(credentials, voice)
        for part in segments(content_text):
            yield from audio_frames(synthesize(credentials, selected, {**body, "text": part}))

    @property
    def _invoke_error_mapping(self):
        return {
            error: [error]
            for error in (
                InvokeAuthorizationError,
                InvokeBadRequestError,
                InvokeConnectionError,
                InvokeRateLimitError,
                InvokeServerUnavailableError,
            )
        }
