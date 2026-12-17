"""
DigiWebscape Python SDK — Unit Tests
"""

import unittest
import time
import hmac
import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from digiwebscape import DigiWebscape, DigiWebscapeError, __version__, verify_webhook_signature


class TestDigiWebscapeClient(unittest.TestCase):

    def test_client_initialization(self):
        client = DigiWebscape(
            api_key="dw_live_1234567890abcdef",
            organization_id="org_test_123",
            base_url="https://api.digiwebscape.com"
        )
        self.assertEqual(client.api_key, "dw_live_1234567890abcdef")
        self.assertEqual(client.organization_id, "org_test_123")
        self.assertEqual(client.base_url, "https://api.digiwebscape.com")

        # Verify namespaces exist
        self.assertTrue(hasattr(client, "visibility"))
        self.assertTrue(hasattr(client, "insights"))
        self.assertTrue(hasattr(client, "studio"))
        self.assertTrue(hasattr(client, "webhooks"))
        self.assertTrue(hasattr(client, "keys"))
        self.assertTrue(hasattr(client, "projects"))
        self.assertTrue(hasattr(client, "mcp"))

    def test_client_dynamic_configuration(self):
        client = DigiWebscape()
        self.assertIsNone(client.api_key)
        self.assertIsNone(client.organization_id)

        client.set_api_key("dw_live_new_key")
        client.set_organization_id("org_new_456")
        self.assertEqual(client.api_key, "dw_live_new_key")
        self.assertEqual(client.organization_id, "org_new_456")

    def test_mcp_config_cursor(self):
        client = DigiWebscape(
            api_key="dw_live_key_xyz",
            organization_id="org_cyberdyne"
        )
        mcp = client.mcp.get_config(client_type="cursor")
        self.assertEqual(mcp["client_type"], "cursor")
        self.assertIn(".cursor/mcp.json", mcp["instructions"])

        server_cfg = mcp["config"]["mcpServers"]["digiwebscape"]
        self.assertEqual(server_cfg["command"], "npx")
        self.assertEqual(server_cfg["args"], ["-y", "@digiwebscape/mcp"])
        self.assertEqual(server_cfg["env"]["DWS_API_KEY"], "dw_live_key_xyz")
        self.assertEqual(server_cfg["env"]["DWS_ORG_ID"], "org_cyberdyne")

    def test_mcp_config_claude(self):
        client = DigiWebscape(api_key="dw_live_key_xyz")
        mcp = client.mcp.get_config(client_type="claude")
        self.assertEqual(mcp["client_type"], "claude")
        self.assertIn("claude_desktop_config.json", mcp["instructions"])


class TestWebhookSecurity(unittest.TestCase):

    def setUp(self):
        self.secret = "whsec_abcdef1234567890abcdef1234567890"
        self.payload = json.dumps({"event": "atp.order.completed", "total_cents": 4900})

    def _generate_signature(self, payload: str, secret: str, timestamp: int) -> str:
        clean_secret = secret[6:] if secret.startswith("whsec_") else secret
        signed_bytes = f"{timestamp}.{payload}".encode("utf-8")
        sig = hmac.new(clean_secret.encode("utf-8"), signed_bytes, hashlib.sha256).hexdigest()
        return f"t={timestamp},v1={sig}"

    def test_valid_webhook_signature(self):
        now = int(time.time())
        sig_header = self._generate_signature(self.payload, self.secret, now)

        is_valid = verify_webhook_signature(self.payload, sig_header, self.secret)
        self.assertTrue(is_valid)

        # Also test via class static method
        self.assertTrue(DigiWebscape.verify_webhook_signature(self.payload, sig_header, self.secret))

    def test_tampered_payload_rejected(self):
        now = int(time.time())
        sig_header = self._generate_signature(self.payload, self.secret, now)
        tampered_payload = json.dumps({"event": "atp.order.completed", "total_cents": 100})

        is_valid = verify_webhook_signature(tampered_payload, sig_header, self.secret)
        self.assertFalse(is_valid)

    def test_expired_timestamp_rejected(self):
        # 400 seconds ago (tolerance is 300s)
        old_time = int(time.time()) - 400
        sig_header = self._generate_signature(self.payload, self.secret, old_time)

        is_valid = verify_webhook_signature(self.payload, sig_header, self.secret, tolerance_seconds=300)
        self.assertFalse(is_valid)

    def test_any_listed_signature_is_accepted(self):
        now = int(time.time())
        valid = self._generate_signature(self.payload, self.secret, now).split("v1=")[1]
        header = f"t={now},v1=deadbeef,v1={valid}"
        self.assertTrue(verify_webhook_signature(self.payload, header, self.secret))

    def test_malformed_timestamp_rejected(self):
        self.assertFalse(verify_webhook_signature(self.payload, "t=-5,v1=abc", self.secret))

    def test_invalid_secret_rejected(self):
        now = int(time.time())
        sig_header = self._generate_signature(self.payload, self.secret, now)

        is_valid = verify_webhook_signature(self.payload, sig_header, "whsec_wrongsecret")
        self.assertFalse(is_valid)


class TestDigiWebscapeError(unittest.TestCase):

    def test_error_properties(self):
        err = DigiWebscapeError(
            code="RATE_LIMITED",
            message="Too many requests",
            status_code=429,
            request_id="req_12345"
        )
        self.assertEqual(err.code, "RATE_LIMITED")
        self.assertEqual(err.status_code, 429)
        self.assertEqual(err.request_id, "req_12345")
        self.assertIn("RATE_LIMITED", str(err))


class _RecordingHandler(BaseHTTPRequestHandler):
    """Answers every request and remembers what was asked."""
    requests = []
    response_status = 200
    response_body = b'{"projects": [{"id": "prj_1"}]}'
    delay = 0.0

    def _answer(self):
        type(self).requests.append((self.command, self.path, dict(self.headers)))
        time.sleep(type(self).delay)
        self.send_response(type(self).response_status)
        self.end_headers()
        if type(self).response_status != 204:
            self.wfile.write(type(self).response_body)

    do_GET = do_POST = do_DELETE = do_PATCH = _answer

    def log_message(self, *args):
        pass


class TestRequests(unittest.TestCase):

    def setUp(self):
        _RecordingHandler.requests = []
        _RecordingHandler.response_status = 200
        _RecordingHandler.response_body = b'{"projects": [{"id": "prj_1"}]}'
        _RecordingHandler.delay = 0.0
        self.server = HTTPServer(("127.0.0.1", 0), _RecordingHandler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.client = DigiWebscape(
            api_key="dw_live_test",
            organization_id="org/1",
            base_url=f"http://127.0.0.1:{self.server.server_port}",
            timeout=2
        )

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_sends_credentials_and_version(self):
        self.assertEqual(self.client.projects.list(), [{"id": "prj_1"}])
        _, path, headers = _RecordingHandler.requests[0]
        self.assertEqual(path, "/v1/projects")
        self.assertEqual(headers["Authorization"], "Bearer dw_live_test")
        self.assertEqual(headers["User-Agent"], f"DigiWebscape-Python-SDK/{__version__}")

    def test_encodes_query_values_and_path_segments(self):
        self.client.visibility.list_prompts("prj 1&x=2", category=None)
        self.client.webhooks.delete("wh/../2")
        self.assertEqual(_RecordingHandler.requests[0][1], "/v1/ai/prompts?project_id=prj+1%26x%3D2")
        self.assertEqual(_RecordingHandler.requests[1][1], "/v1/organizations/org%2F1/webhooks/wh%2F..%2F2")

    def test_empty_response_returns_defaults(self):
        _RecordingHandler.response_status = 204
        self.assertEqual(self.client.projects.list(), [])

    def test_api_errors_are_raised_with_details(self):
        _RecordingHandler.response_status = 403
        _RecordingHandler.response_body = b'{"error": {"code": "UPGRADE_REQUIRED", "message": "Upgrade"}}'
        with self.assertRaises(DigiWebscapeError) as caught:
            self.client.projects.list()
        self.assertEqual(caught.exception.code, "UPGRADE_REQUIRED")
        self.assertEqual(caught.exception.status_code, 403)

    def test_slow_responses_raise_a_timeout(self):
        _RecordingHandler.delay = 1.5
        self.client.timeout = 0.3
        with self.assertRaises(DigiWebscapeError) as caught:
            self.client.projects.list()
        self.assertIn(caught.exception.code, ("TIMEOUT", "NETWORK_ERROR"))


if __name__ == "__main__":
    unittest.main()
