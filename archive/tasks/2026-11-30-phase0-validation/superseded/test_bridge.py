from __future__ import annotations

import json
import sys
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from phase0_agent import StaticModelAdapter  # noqa: E402
from phase0_agent.bridge import make_server  # noqa: E402


class BridgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.server = make_server(
            host="127.0.0.1",
            port=0,
            adapter=StaticModelAdapter("摘要结果", model="mock-model"),
            auth_token="bridge-secret",
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        host, port = self.server.server_address
        self.base_url = f"http://{host}:{port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def _request(self, path: str, *, data=None, headers=None):
        request = urllib.request.Request(
            self.base_url + path, data=data, headers=headers or {}, method="POST"
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read())

    def test_health(self) -> None:
        with urllib.request.urlopen(self.base_url + "/health", timeout=5) as response:
            body = json.loads(response.read())
        self.assertEqual(200, response.status)
        self.assertTrue(body["ok"])

    def test_json_summarize_requires_and_accepts_bearer_token(self) -> None:
        data = json.dumps({"text": "需要总结的内容"}).encode("utf-8")
        status, body = self._request(
            "/v1/summarize",
            data=data,
            headers={
                "Authorization": "Bearer bridge-secret",
                "Content-Type": "application/json",
            },
        )
        self.assertEqual(200, status)
        self.assertEqual("摘要结果", body["text"])

    def test_form_urlencoded_is_accepted_for_feishu_http_action(self) -> None:
        data = urllib.parse.urlencode({"text": "表单请求"}).encode("utf-8")
        status, body = self._request(
            "/v1/summarize",
            data=data,
            headers={
                "Authorization": "Bearer bridge-secret",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        self.assertEqual(200, status)
        self.assertTrue(body["ok"])

    def test_missing_token_is_rejected(self) -> None:
        data = json.dumps({"text": "blocked"}).encode("utf-8")
        with self.assertRaises(urllib.error.HTTPError) as raised:
            self._request(
                "/v1/summarize",
                data=data,
                headers={"Content-Type": "application/json"},
            )
        self.assertEqual(401, raised.exception.code)


if __name__ == "__main__":
    unittest.main()