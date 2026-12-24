"""Use the explicitly configured local Gemini key file for Google Live."""

import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from .base import ProviderError

KEY_FILE_ENV = "JUMP_MASTER_GEMINI_KEY_FILE"
GEMINI_HOST = "generativelanguage.googleapis.com"
_SLOTS = tuple(f"GEMINI_API_KEY_{number}" for number in range(1, 5))
_QUOTA_ERRORS = (429, "429", "RESOURCE_EXHAUSTED", "quota_exceeded", "rate_limit_exceeded")


class GeminiKeyRejected(ProviderError):
    """Google explicitly identified an expired or invalid API key."""


def rejected_key_reason(reason) -> bool:
    if not isinstance(reason, str):
        return False
    return reason.strip().lower().startswith(
        ("api key expired", "api key not valid", "api_key_expired", "api_key_invalid")
    )


def rejected_key(error) -> bool:
    if not isinstance(error, dict):
        return False
    codes = [error.get("code"), error.get("status"), error.get("reason")]
    details = error.get("details")
    if isinstance(details, list):
        codes.extend(detail.get("reason") for detail in details if isinstance(detail, dict))
    if any(code in _QUOTA_ERRORS for code in codes):
        return False
    return any(code in ("API_KEY_EXPIRED", "API_KEY_INVALID") for code in codes) or rejected_key_reason(
        error.get("message")
    )


def rejected_key_body(body: bytes | None) -> bool:
    try:
        response = json.loads(body or b"")
    except ValueError:
        return False
    return isinstance(response, dict) and rejected_key(response.get("error"))


class GeminiKeys:
    def __init__(self, primary: str | None, base_url: str):
        keys = []
        path = os.environ.get(KEY_FILE_ENV)
        endpoint = urlsplit(base_url)
        if path and endpoint.scheme == "https" and endpoint.netloc == GEMINI_HOST:
            values = {}
            try:
                with Path(path).open(encoding="utf-8-sig") as key_file:
                    for line in key_file:
                        name, _, value = line.partition("=")
                        if name.strip() in _SLOTS:
                            values[name.strip()] = value.strip().strip("'").strip('"')
            except (OSError, UnicodeError):
                raise ProviderError("Could not read the Gemini key file") from None
            keys = list(dict.fromkeys(values[slot] for slot in _SLOTS if values.get(slot)))
        self._keys = keys or [primary]

    @property
    def current(self) -> str | None:
        return self._keys[0]

    def advance(self, rejected: str | None) -> bool:
        if self.current == rejected and len(self._keys) > 1:
            self._keys.pop(0)
        return self.current is not None and self.current != rejected
