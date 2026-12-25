"""Breeze HTTP client and workspace settings."""

import re
import time
from collections.abc import Iterator
from contextlib import contextmanager

import httpx
from dify_plugin.errors.model import (
    CredentialsValidateFailedError,
    InvokeAuthorizationError,
    InvokeBadRequestError,
    InvokeConnectionError,
    InvokeError,
    InvokeRateLimitError,
    InvokeServerUnavailableError,
)

BASE_URL = "https://api.breeze.blue/v1/"
VOICE_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")


def setting(credentials: dict, name: str) -> str:
    return str(credentials.get(name) or "").strip()


def voice_ids(credentials: dict) -> list[str]:
    raw = setting(credentials, "voice_ids")
    if not raw:
        return []
    ids = list(dict.fromkeys(item.strip() for item in raw.split(",")))
    if not all(VOICE_ID.fullmatch(item) for item in ids):
        raise InvokeBadRequestError("Enter comma-separated Breeze voice IDs.")
    return ids


def options(credentials: dict) -> dict:
    result = {}
    language = setting(credentials, "language_code").lower()
    if language and language != "auto":
        if not re.fullmatch("[a-z]{2}", language):
            raise InvokeBadRequestError("Use a two-letter language code.")
        result["language_code"] = language
    if instructions := setting(credentials, "instructions"):
        result["instructions"] = instructions
    settings = {}
    for field, minimum in (("speed", 0.5), ("volume", 0.01)):
        if raw := setting(credentials, field):
            try:
                number = float(raw)
            except ValueError:
                raise InvokeBadRequestError(f"Enter a numeric {field}.") from None
            if not minimum <= number <= 2:
                raise InvokeBadRequestError(f"Set {field} between {minimum} and 2.")
            settings[field] = number
    if settings:
        result["voice_settings"] = settings
    return result


@contextmanager
def connect(credentials: dict) -> Iterator[httpx.Client]:
    key = setting(credentials, "breeze_api_key")
    if not re.fullmatch(r"[!-~]+", key):
        raise InvokeAuthorizationError()
    try:
        with httpx.Client(
            base_url=BASE_URL,
            headers={"xi-api-key": key},
            follow_redirects=False,
            timeout=httpx.Timeout(60, connect=5),
        ) as client:
            yield client
    except httpx.HTTPError:
        raise InvokeConnectionError("Breeze connection interrupted.") from None


def check(response: httpx.Response) -> None:
    status = response.status_code
    if status == 200:
        return
    if status in (401, 403):
        raise InvokeAuthorizationError()
    if status == 429:
        raise InvokeRateLimitError("Breeze rate or concurrency limit reached.")
    if 400 <= status < 500:
        raise InvokeBadRequestError(
            f"Breeze rejected the request ({status}). Check voice, model and language."
        )
    raise InvokeServerUnavailableError(f"Unexpected Breeze status ({status}).")


def metadata(client: httpx.Client, path: str):
    response = client.get(path)
    check(response)
    try:
        return response.json()
    except ValueError:
        raise InvokeServerUnavailableError("Invalid metadata from Breeze.") from None


def validate(credentials: dict, model: str | None = None) -> None:
    try:
        voice_ids(credentials)
        language = options(credentials).get("language_code")
        with connect(credentials) as client:
            models = metadata(client, "models")
        if not isinstance(models, list):
            raise InvokeServerUnavailableError("Invalid Breeze model list.")
        if not any(
            isinstance(item, dict)
            and (not model or item.get("model_id") == model)
            and (
                not language
                or any(
                    isinstance(lang, dict) and lang.get("language_id") == language
                    for lang in (item.get("languages") or [])
                )
            )
            for item in models
        ):
            raise InvokeBadRequestError(
                "No available Breeze model matches the selected model and language."
            )
    except InvokeError as exc:
        raise CredentialsValidateFailedError(str(exc)) from None


def voices(credentials: dict) -> dict[str, str]:
    """Expose only identifiers and display names, in catalog or administrator order."""
    if ids := voice_ids(credentials):
        return {value: value for value in ids}
    with connect(credentials) as client:
        data = metadata(client, "voices?page_size=50")
    if not isinstance(data, dict) or not isinstance(data.get("voices"), list):
        raise InvokeServerUnavailableError("Invalid Breeze voice list.")
    result = {}
    for item in data["voices"]:
        if not isinstance(item, dict) or item.get("visibility") != "public":
            continue
        value = item.get("voice_id")
        if isinstance(value, str) and VOICE_ID.fullmatch(value):
            name = item.get("name")
            result[value] = name if isinstance(name, str) and name.strip() else value
    if not result:
        raise InvokeBadRequestError("Configure an authorized Breeze voice ID in provider settings.")
    return result


def select_voice(credentials: dict, requested: str | None) -> str:
    if not requested:
        available = voices(credentials)
        return next(iter(available))
    if ids := voice_ids(credentials):
        if requested in ids:
            return requested
    elif VOICE_ID.fullmatch(requested):
        # A saved selection may no longer be on the first page of the catalog.
        with connect(credentials) as client:
            item = metadata(client, f"voices/{requested}")
        if (
            isinstance(item, dict)
            and item.get("voice_id") == requested
            and item.get("visibility") == "public"
        ):
            return requested
    raise InvokeBadRequestError("Select a voice allowed by the Breeze provider.")


def retry_delay(response: httpx.Response, attempt: int) -> float | None:
    """Only retry an explicit pre-audio rejection from the synthesis API."""
    if response.status_code not in (429, 502) or attempt >= 2:
        return None
    try:
        response.read()
        payload = response.json()
        error = payload.get("error") or payload
        code = str(error.get("code", "")).upper()
        if (response.status_code, code) not in (
            (429, "GENERATION_CONCURRENCY_EXCEEDED"),
            (502, "GPU_UNAVAILABLE"),
            (502, "UPSTREAM_GENERATION_ERROR"),
            (502, "GENERATION_INVALID_RESPONSE"),
        ):
            return None
        if attempt and code != "GPU_UNAVAILABLE":
            return None
        hint = response.headers.get("Retry-After")
        if hint is None:
            meta = error.get("meta") or payload.get("meta") or {}
            hint = meta.get("retry_after_seconds")
            if hint is None:
                hint = float(meta.get("retry_after_ms", 250 * 2**attempt)) / 1000
        delay = float(hint)
        return delay if 0 <= delay <= 5 else None
    except (ValueError, AttributeError, TypeError, OverflowError):
        return None


def synthesize(credentials: dict, voice: str, body: dict) -> Iterator[bytes]:
    # An unavailable worker can reject consecutive requests on a reused connection.
    for attempt in range(3):
        with (
            connect(credentials) as client,
            client.stream(
                "POST",
                f"text-to-speech/{voice}/stream",
                params={"output_format": "mp3", "enable_logging": "false"},
                json=body,
            ) as response,
        ):
            delay = retry_delay(response, attempt)
            if delay is None:
                check(response)
                if response.headers.get("content-type", "").split(";")[0] != "audio/mpeg":
                    raise InvokeServerUnavailableError("Expected MP3 audio from Breeze.")
                yield from response.iter_bytes()
                return
        time.sleep(delay)
