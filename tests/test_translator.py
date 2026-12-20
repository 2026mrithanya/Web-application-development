"""Unit and integration tests for ErrPlain — Error Message Translator."""

import json
import threading
import unittest
import urllib.error
import urllib.request

from app import create_server
from translator import ErrorTranslatorEngine, ValidationError, validate_translate_request
from translator.parser import detect_language, extract_stack_info


class TestValidator(unittest.TestCase):
    def test_valid_payload(self) -> None:
        result = validate_translate_request(
            {"error": "  KeyError: 'id'  ", "audience": "developer", "language": "python"}
        )
        self.assertEqual(result["error"], "KeyError: 'id'")
        self.assertEqual(result["audience"], "developer")
        self.assertEqual(result["language"], "python")
        self.assertFalse(result["use_ai"])

    def test_rejects_empty_error(self) -> None:
        with self.assertRaises(ValidationError):
            validate_translate_request({"error": "   "})

    def test_rejects_too_short(self) -> None:
        with self.assertRaises(ValidationError):
            validate_translate_request({"error": "ab"})

    def test_rejects_oversized_error(self) -> None:
        with self.assertRaises(ValidationError):
            validate_translate_request({"error": "x" * 101}, max_length=100)

    def test_rejects_invalid_audience(self) -> None:
        with self.assertRaises(ValidationError):
            validate_translate_request({"error": "TypeError: foo", "audience": "pirate"})


class TestParser(unittest.TestCase):
    def test_python_traceback_extraction(self) -> None:
        tb = (
            "Traceback (most recent call last):\n"
            '  File "app.py", line 14, in main\n'
            '  File "utils.py", line 9, in load_cfg\n'
            "FileNotFoundError: [Errno 2] No such file or directory: 'config.json'"
        )
        info = extract_stack_info(tb)
        self.assertTrue(info["has_stack_trace"])
        self.assertEqual(info["frame_count"], 2)
        self.assertEqual(info["primary_frame"]["file"], "utils.py")
        self.assertEqual(info["primary_frame"]["line"], 9)
        self.assertIn("FileNotFoundError", info["root_message"])

    def test_js_stack_trace_extraction(self) -> None:
        tb = (
            "TypeError: Cannot read properties of undefined (reading 'email')\n"
            "    at ProfileCard (src/Profile.jsx:42:18)\n"
            "    at render (src/App.jsx:10:5)"
        )
        info = extract_stack_info(tb)
        self.assertTrue(info["has_stack_trace"])
        self.assertEqual(info["primary_frame"]["file"], "src/Profile.jsx")
        self.assertEqual(info["primary_frame"]["line"], 42)
        self.assertEqual(info["primary_frame"]["column"], 18)

    def test_language_detection(self) -> None:
        self.assertEqual(detect_language("ModuleNotFoundError: No module named 'flask'"), "python")
        self.assertEqual(detect_language("fatal: not a git repository"), "git")
        self.assertEqual(detect_language("UNIQUE constraint failed: users.email"), "sql")
        self.assertEqual(detect_language("HTTP 404 Not Found"), "http")
        self.assertEqual(detect_language("Error: listen EADDRINUSE :::3000"), "node")


class TestEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = ErrorTranslatorEngine()

    def test_matches_js_undefined_with_placeholder(self) -> None:
        res = self.engine.translate(
            "TypeError: Cannot read properties of undefined (reading 'avatar')",
            audience="beginner",
        )
        self.assertEqual(res["pattern_id"], "js-undefined-property")
        self.assertIn("avatar", res["explanation"])
        self.assertGreaterEqual(res["confidence"], 0.88)

    def test_matches_python_module_not_found(self) -> None:
        res = self.engine.translate(
            "ModuleNotFoundError: No module named 'fastapi'",
            audience="tldr",
        )
        self.assertEqual(res["pattern_id"], "py-module-not-found")
        self.assertIn("fastapi", res["summary"])

    def test_matches_git_non_fast_forward(self) -> None:
        res = self.engine.translate(
            "! [rejected] main -> main (non-fast-forward)\nerror: failed to push some refs"
        )
        self.assertEqual(res["pattern_id"], "git-non-fast-forward")

    def test_matches_http_401(self) -> None:
        res = self.engine.translate("HTTP 401 Unauthorized: invalid token")
        self.assertEqual(res["pattern_id"], "http-401")

    def test_unknown_error_uses_analyzer_gracefully(self) -> None:
        res = self.engine.translate(
            "QuantumFluxError: warp drive phase mismatch in sector 7",
            use_ai=True,
        )
        self.assertEqual(res["source"], "analyzer")
        self.assertEqual(res["error_type"], "QuantumFluxError")
        self.assertTrue(res["steps"])


class TestHTTPAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = create_server("127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def test_health_endpoint(self) -> None:
        with urllib.request.urlopen(f"{self.base}/api/health") as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(data["status"], "ok")
            self.assertGreater(data["pattern_count"], 20)

    def test_translate_endpoint_success(self) -> None:
        body = json.dumps({"error": "KeyError: 'username'", "audience": "beginner"}).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base}/api/translate",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(data["pattern_id"], "py-key-error")

    def test_translate_endpoint_validation_error(self) -> None:
        body = json.dumps({"error": ""}).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base}/api/translate",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req)
        self.assertEqual(ctx.exception.code, 400)

    def test_static_index_served(self) -> None:
        with urllib.request.urlopen(f"{self.base}/") as resp:
            self.assertEqual(resp.status, 200)
            html = resp.read().decode("utf-8")
            self.assertIn("ErrPlain", html)


if __name__ == "__main__":
    unittest.main()
