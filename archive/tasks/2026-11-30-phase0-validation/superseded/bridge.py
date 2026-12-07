from __future__ import annotations

import argparse
import hmac
import json
import os
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .adapter import ModelAdapter, ModelAdapterError, build_model_adapter

MAX_REQUEST_BYTES = 1_000_000
DEFAULT_SUMMARY_INSTRUCTION = "请用简体中文总结以下内容，保留关键事实和结论。"


class AgentBridgeServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        adapter: ModelAdapter,
        auth_token: str | None,
    ) -> None:
        super().__init__(server_address, AgentBridgeHandler)
        self.adapter = adapter
        self.auth_token = auth_token


class AgentBridgeHandler(BaseHTTPRequestHandler):
    server: AgentBridgeServer

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        if self.path.rstrip("/") == "/health":
            self._send_json(
                HTTPStatus.OK,
                {"ok": True, "provider": type(self.server.adapter).__name__},
            )
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not found"})

    def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        if self.path.rstrip("/") not in {"/v1/generate", "/v1/summarize"}:
            self._send_json(
                HTTPStatus.NOT_FOUND, {"ok": False, "error": "not found"}
            )
            return

        if not self._authorized():
            self._send_json(
                HTTPStatus.UNAUTHORIZED,
                {"ok": False, "error": "unauthorized"},
            )
            return

        try:
            body = self._read_body()
        except ValueError as exc:
            self._send_json(
                HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)}
            )
            return
        except OverflowError as exc:
            self._send_json(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                {"ok": False, "error": str(exc)},
            )
            return

        try:
            if self.path.rstrip("/") == "/v1/summarize":
                text = self._required_string(body, "text")
                instruction = str(
                    body.get("instructions") or DEFAULT_SUMMARY_INSTRUCTION
                )
                prompt = f"{instruction}\n\n{text}"
            else:
                prompt = self._required_string(body, "prompt")
                instruction = body.get("instructions")

            raw_max_tokens = body.get("max_output_tokens")
            max_output_tokens = (
                int(raw_max_tokens) if raw_max_tokens not in (None, "") else None
            )
            result = self.server.adapter.generate_text(
                prompt,
                instructions=str(instruction) if instruction else None,
                max_output_tokens=max_output_tokens,
            )
        except ValueError as exc:
            self._send_json(
                HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)}
            )
            return
        except ModelAdapterError as exc:
            status = (
                HTTPStatus.TOO_MANY_REQUESTS
                if exc.status_code == 429
                else HTTPStatus.BAD_GATEWAY
            )
            self._send_json(
                status,
                {
                    "ok": False,
                    "error": str(exc),
                    "upstream_status": exc.status_code,
                },
            )
            return
        except Exception:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": "internal bridge error"},
            )
            return

        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "text": result.text,
                "model": result.model,
                "response_id": result.response_id,
                "usage": dict(result.usage),
            },
        )

    def _authorized(self) -> bool:
        expected = self.server.auth_token
        if not expected:
            return True
        supplied = self.headers.get("Authorization", "")
        return hmac.compare_digest(supplied, f"Bearer {expected}")

    def _read_body(self) -> dict[str, Any]:
        raw_length = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_length)
        except ValueError as exc:
            raise ValueError("invalid Content-Length") from exc
        if length <= 0:
            raise ValueError("request body is required")
        if length > MAX_REQUEST_BYTES:
            raise OverflowError("request body exceeds 1 MB")

        raw = self.rfile.read(length)
        content_type = self.headers.get_content_type()
        if content_type == "application/x-www-form-urlencoded":
            parsed = urllib.parse.parse_qs(
                raw.decode("utf-8", errors="strict"), keep_blank_values=True
            )
            return {key: values[-1] for key, values in parsed.items()}
        if content_type != "application/json":
            raise ValueError("Content-Type must be application/json or form-urlencoded")

        try:
            value = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("request body is not valid JSON") from exc
        if not isinstance(value, dict):
            raise ValueError("request body must be a JSON object")
        return value

    @staticmethod
    def _required_string(body: dict[str, Any], key: str) -> str:
        value = body.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{key} must be a non-empty string")
        return value

    def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt: str, *args: Any) -> None:
        # Keep request logs free of prompts, model output, and credentials.
        super().log_message(fmt, *args)


def make_server(
    *,
    host: str,
    port: int,
    adapter: ModelAdapter,
    auth_token: str | None,
) -> AgentBridgeServer:
    return AgentBridgeServer((host, port), adapter, auth_token)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Local Agent bridge for Feishu Base HTTP workflow actions"
    )
    parser.add_argument(
        "--provider",
        default=os.environ.get("LOCAL_AGENT_MODEL_PROVIDER", "opencode-go"),
        help="opencode-go or mock",
    )
    parser.add_argument(
        "--host", default=os.environ.get("LOCAL_AGENT_BRIDGE_HOST", "127.0.0.1")
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("LOCAL_AGENT_BRIDGE_PORT", "8787")),
    )
    parser.add_argument(
        "--auth-token",
        default=os.environ.get("LOCAL_AGENT_BRIDGE_TOKEN"),
        help="Bearer token required on inbound workflow calls",
    )
    args = parser.parse_args()

    adapter = build_model_adapter(args.provider)
    server = make_server(
        host=args.host,
        port=args.port,
        adapter=adapter,
        auth_token=args.auth_token,
    )
    print(
        f"Local Agent bridge listening on http://{args.host}:{args.port} "
        f"with {type(adapter).__name__}",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()