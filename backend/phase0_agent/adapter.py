from __future__ import annotations

import json
import os
import random
import time
import urllib.error
import urllib.request
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Mapping


class ModelAdapterError(RuntimeError):
    """A sanitized adapter failure safe to log without credentials."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        response_body: str | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.response_body = response_body
        self.retryable = retryable


@dataclass(frozen=True)
class ModelResult:
    text: str
    model: str
    response_id: str | None = None
    usage: Mapping[str, Any] = field(default_factory=dict)
    raw: Mapping[str, Any] = field(default_factory=dict)


class ModelAdapter(ABC):
    """Provider-neutral text generation interface used by the Local Agent."""

    @abstractmethod
    def generate_text(
        self,
        prompt: str,
        *,
        instructions: str | None = None,
        max_output_tokens: int | None = None,
    ) -> ModelResult:
        raise NotImplementedError


@dataclass(frozen=True)
class OpenCodeGoConfig:
    api_key: str
    base_url: str = "https://opencode.ai/zen/go/v1"
    model: str = "deepseek-v4.1-flash"
    timeout_seconds: float = 180.0
    max_output_tokens: int = 512
    max_retries: int = 2
    session_id: str | None = None

    @classmethod
    def from_env(cls) -> "OpenCodeGoConfig":
        api_key = os.environ.get("OPENCODE_GO_API_KEY", "").strip()
        if not api_key:
            raise ModelAdapterError(
                "OPENCODE_GO_API_KEY is not set; refusing to call the model endpoint."
            )
        return cls(
            api_key=api_key,
            base_url=os.environ.get(
                "OPENCODE_GO_BASE_URL", "https://opencode.ai/zen/go/v1"
            ).strip(),
            model=os.environ.get(
                "OPENCODE_GO_MODEL", "deepseek-v4.1-flash"
            ).strip(),
            timeout_seconds=float(
                os.environ.get("OPENCODE_GO_TIMEOUT_SECONDS", "180")
            ),
            max_output_tokens=int(
                os.environ.get("OPENCODE_GO_MAX_OUTPUT_TOKENS", "512")
            ),
            max_retries=int(os.environ.get("OPENCODE_GO_MAX_RETRIES", "2")),
            session_id=os.environ.get("OPENCODE_GO_SESSION_ID") or None,
        )


class OpenCodeGoAdapter(ModelAdapter):
    """OpenAI Responses-compatible adapter for the OpenCode Go endpoint.

    OpenCode Go requires the x-opencode-session header in addition to a bearer
    token. The session identifier is intentionally generated per adapter unless
    the caller supplies one.
    """

    _RETRYABLE_STATUS = {429, 500, 502, 503, 504}

    def __init__(self, config: OpenCodeGoConfig) -> None:
        self._config = config
        self._session_id = config.session_id or str(uuid.uuid4())

    @property
    def model_name(self) -> str:
        return self._config.model

    def generate_text(
        self,
        prompt: str,
        *,
        instructions: str | None = None,
        max_output_tokens: int | None = None,
    ) -> ModelResult:
        if not prompt.strip():
            raise ModelAdapterError("prompt must not be empty")

        payload: dict[str, Any] = {
            "model": self._config.model,
            "input": prompt,
            "max_output_tokens": max_output_tokens
            or self._config.max_output_tokens,
        }
        if instructions:
            payload["instructions"] = instructions

        response = self._post_json(self._responses_url(), payload)
        return self._parse_result(response)

    def _responses_url(self) -> str:
        return self._config.base_url.rstrip("/") + "/responses"

    def _post_json(
        self, url: str, payload: Mapping[str, Any]
    ) -> Mapping[str, Any]:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {
            "Authorization": f"Bearer {self._config.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "x-opencode-session": self._session_id,
            "User-Agent": "Phase0-Agent/0.1",
        }

        last_error: ModelAdapterError | None = None
        attempts = max(0, self._config.max_retries) + 1
        for attempt in range(attempts):
            request = urllib.request.Request(
                url, data=data, headers=headers, method="POST"
            )
            try:
                with urllib.request.urlopen(
                    request, timeout=self._config.timeout_seconds
                ) as response:
                    return self._decode_json(response.read())
            except urllib.error.HTTPError as exc:
                body = self._read_error_body(exc)
                last_error = ModelAdapterError(
                    f"OpenCode Go returned HTTP {exc.code}",
                    status_code=exc.code,
                    response_body=body,
                    retryable=exc.code in self._RETRYABLE_STATUS,
                )
            except urllib.error.URLError as exc:
                last_error = ModelAdapterError(
                    f"OpenCode Go connection failed: {exc.reason}",
                    retryable=True,
                )

            if last_error is None or not last_error.retryable or attempt == attempts - 1:
                break
            delay = min(4.0, 0.5 * (2**attempt)) + random.uniform(0, 0.2)
            time.sleep(delay)

        raise last_error or ModelAdapterError("OpenCode Go request failed")

    @staticmethod
    def _read_error_body(exc: urllib.error.HTTPError) -> str:
        try:
            return exc.read(4000).decode("utf-8", errors="replace")
        except Exception:
            return ""

    @staticmethod
    def _decode_json(raw: bytes) -> Mapping[str, Any]:
        try:
            value = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ModelAdapterError(
                "OpenCode Go returned a non-JSON response"
            ) from exc
        if not isinstance(value, dict):
            raise ModelAdapterError("OpenCode Go returned an unexpected JSON shape")
        return value

    def _parse_result(self, response: Mapping[str, Any]) -> ModelResult:
        texts: list[str] = []
        output = response.get("output")
        if isinstance(output, list):
            for item in output:
                if not isinstance(item, dict) or item.get("type") != "message":
                    continue
                content = item.get("content")
                if not isinstance(content, list):
                    continue
                for part in content:
                    if (
                        isinstance(part, dict)
                        and part.get("type") == "output_text"
                        and isinstance(part.get("text"), str)
                    ):
                        texts.append(part["text"])

        text = "\n".join(texts).strip()
        if not text and isinstance(response.get("output_text"), str):
            text = response["output_text"].strip()
        if not text:
            raise ModelAdapterError(
                "OpenCode Go response did not contain output text",
                response_body=json.dumps(response, ensure_ascii=False)[:4000],
                retryable=True,
            )

        usage = response.get("usage")
        return ModelResult(
            text=text,
            model=str(response.get("model") or self._config.model),
            response_id=(
                str(response["id"]) if response.get("id") is not None else None
            ),
            usage=usage if isinstance(usage, dict) else {},
            raw=response,
        )


class StaticModelAdapter(ModelAdapter):
    """Deterministic adapter used by the bridge health check and tests."""

    def __init__(
        self,
        text: str = "OK",
        model: str = "mock-model",
    ) -> None:
        self._text = text
        self._model = model

    def generate_text(
        self,
        prompt: str,
        *,
        instructions: str | None = None,
        max_output_tokens: int | None = None,
    ) -> ModelResult:
        del prompt, instructions, max_output_tokens
        return ModelResult(text=self._text, model=self._model)


def build_model_adapter(provider: str) -> ModelAdapter:
    normalized = provider.strip().lower()
    if normalized in {"mock", "static"}:
        return StaticModelAdapter()
    if normalized in {"opencode-go", "opencode", "opencode_go"}:
        return OpenCodeGoAdapter(OpenCodeGoConfig.from_env())
    raise ModelAdapterError(f"Unsupported model provider: {provider}")