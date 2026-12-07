from __future__ import annotations

import json
import sys
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from phase0_agent import (  # noqa: E402
    ModelAdapterError,
    OpenCodeGoAdapter,
    OpenCodeGoConfig,
    StaticModelAdapter,
)


class _AdapterHandler(BaseHTTPRequestHandler):
    received: dict = {}
    response_status = 200
    response_payload = {
        "id": "resp_test",
        "model": "deepseek-v4.1-flash",
        "status": "completed",
        "output": [
            {
                "type": "message",
                "role": "assistant",
                "content": [{"type": "output_text", "text": "OK"}],
            }
        ],
        "usage": {"input_tokens": 3, "output_tokens": 1},
    }

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        type(self).received = {
            "path": self.path,
            "authorization": self.headers.get("Authorization"),
            "session": self.headers.get("x-opencode-session"),
            "body": json.loads(self.rfile.read(length)),
        }
        raw = json.dumps(type(self).response_payload).encode("utf-8")
        self.send_response(type(self).response_status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt: str, *args) -> None:
        del fmt, args


class OpenCodeGoAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        _AdapterHandler.response_status = 200
        _AdapterHandler.received = {}
        _AdapterHandler.response_payload = {
            "id": "resp_test",
            "model": "deepseek-v4.1-flash",
            "status": "completed",
            "output": [
                {
                    "type": "message",
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": "OK"}],
                }
            ],
            "usage": {"input_tokens": 3, "output_tokens": 1},
        }
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _AdapterHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        host, port = self.server.server_address
        self.config = OpenCodeGoConfig(
            api_key="secret-token",
            base_url=f"http://{host}:{port}",
            model="deepseek-v4.1-flash",
            timeout_seconds=5,
            max_retries=0,
            session_id="session-test",
        )

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def test_request_shape_and_text_extraction(self) -> None:
        result = OpenCodeGoAdapter(self.config).generate_text(
            "Only reply with OK", max_output_tokens=16
        )
        self.assertEqual("OK", result.text)
        self.assertEqual("resp_test", result.response_id)
        self.assertEqual("/responses", _AdapterHandler.received["path"])
        self.assertEqual(
            "Bearer secret-token", _AdapterHandler.received["authorization"]
        )
        self.assertEqual("session-test", _AdapterHandler.received["session"])
        self.assertEqual(
            "deepseek-v4.1-flash", _AdapterHandler.received["body"]["model"]
        )

    def test_http_error_is_sanitized_and_exposed(self) -> None:
        _AdapterHandler.response_status = 400
        _AdapterHandler.response_payload = {"error": {"message": "bad request"}}
        with self.assertRaises(ModelAdapterError) as raised:
            OpenCodeGoAdapter(self.config).generate_text("test")
        self.assertEqual(400, raised.exception.status_code)
        self.assertFalse(raised.exception.retryable)
        self.assertNotIn("secret-token", str(raised.exception))

    def test_empty_output_is_retryable(self) -> None:
        _AdapterHandler.response_payload = {
            "id": "resp_empty",
            "model": "deepseek-v4.1-flash",
            "status": "completed",
            "output": [],
        }
        with self.assertRaises(ModelAdapterError) as raised:
            OpenCodeGoAdapter(self.config).generate_text("test")
        self.assertTrue(raised.exception.retryable)
        self.assertIn("did not contain output text", str(raised.exception))

    def test_static_adapter_contract(self) -> None:
        result = StaticModelAdapter("mocked").generate_text("ignored")
        self.assertEqual("mocked", result.text)
        self.assertEqual("mock-model", result.model)


if __name__ == "__main__":
    unittest.main()