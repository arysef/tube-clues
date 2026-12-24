"""Offline checks for the deployed Streamlit app."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest


ROOT = Path(__file__).resolve().parents[1]
VIDEO_ID = "abcdefghijk"


class HostingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(patch.object(sys, "path", [*sys.path, str(ROOT)]))
        # The backend opens one cache per process, shared across app sessions.
        cls.cache_dir = cls.enterClassContext(tempfile.TemporaryDirectory())

    def setUp(self):
        self.enterContext(patch.dict(os.environ, {
            "FLY_APP_NAME": "tubeclues-test",
            "TUBECLUES_PUBLIC": "0",
            "TUBECLUES_PASSWORD": "test-only",
            "TUBECLUES_CACHE_DIR": self.cache_dir,
            "GEMINI_API_KEY": "fake",
            "GEMINI_MODEL": "gemini-4-hydrogen",
        }))
        self.enterContext(patch("gemini_backend.dotenv_values", return_value={}))
        self.client = self.enterContext(patch("google.genai.Client"))
        self.request = self.enterContext(patch("requests.get"))
        self.request.return_value.text = (
            'var ytInitialPlayerResponse = {"videoDetails":{"videoId":"abcdefghijk",'
            '"title":"Test video","lengthSeconds":"30"}};'
        )
        self.app = AppTest.from_file(str(ROOT / "streamlit.py"), default_timeout=10)

    def login(self, password="test-only"):
        self.app.text_input[0].input(password)
        self.app.button[0].click().run()
        self.assertFalse(self.app.exception)

    def test_hosted_links_cannot_run_analysis_or_skip_password(self):
        self.app.query_params.update(vid=VIDEO_ID, flow="custom", prompt="private")
        self.app.run()
        self.assertEqual(self.app.text_input[0].label, "Access password")
        self.login("wrong")
        self.assertTrue(self.app.error)
        self.login()
        self.assertFalse(self.app.error)
        self.assertIn(VIDEO_ID, self.app.text_input(key="video_url").value)
        self.assertEqual(self.app.text_input(key="custom_prompt").value, "")
        self.assertNotIn("prompt", self.app.query_params)
        self.assertNotIn("flow", self.app.query_params)
        self.request.assert_not_called()
        self.client.assert_not_called()
        visitor = AppTest.from_file(str(ROOT / "streamlit.py")).run()
        self.assertEqual(visitor.text_input[0].label, "Access password")

    def test_public_site_checks_videos_without_login_and_reuses_cache(self):
        os.environ["TUBECLUES_PUBLIC"] = "1"
        del os.environ["TUBECLUES_PASSWORD"]
        self.app.query_params.update(vid=VIDEO_ID, flow="custom", prompt="private")
        self.app.run()
        self.assertFalse(self.app.exception)
        self.assertFalse(self.app.error)
        self.assertIn(VIDEO_ID, self.app.text_input(key="video_url").value)
        self.assertEqual(self.app.text_input(key="custom_prompt").value, "")
        self.assertNotIn("prompt", self.app.query_params)
        self.assertNotIn("flow", self.app.query_params)
        self.request.assert_not_called()
        self.client.assert_not_called()
        generate = self.client.return_value.__enter__.return_value.models.generate_content_stream
        generate.return_value = [SimpleNamespace(text=t, candidates=[]) for t in ("Hello ", "world")]
        self.app.text_input(key="custom_prompt").input("Analyze this").run()
        self.assertFalse(self.app.error)
        self.assertIn("Hello world", [item.value for item in self.app.markdown])
        self.assertNotIn("prompt", self.app.query_params)
        self.app.run()
        self.assertIn("Hello world", [item.value for item in self.app.markdown])
        generate.assert_called_once()
        self.assertEqual(generate.call_args.kwargs["model"], "gemini-4-hydrogen")

    def test_homepage_keeps_mascot_and_drops_obsolete_caption_preference(self):
        os.environ["TUBECLUES_PUBLIC"] = "1"
        del os.environ["TUBECLUES_PASSWORD"]
        self.app.query_params.update(vid=VIDEO_ID, captions="false")
        self.app.run()
        self.assertFalse(self.app.exception)
        self.assertFalse(self.app.checkbox)
        self.assertNotIn("captions", self.app.query_params)
        self.assertIn("vid", self.app.query_params)
        self.assertIn(VIDEO_ID, self.app.text_input(key="video_url").value)
        self.assertTrue((ROOT / "static" / "amigo.png").is_file())
        self.assertIn("app/static/amigo.png", self.app.get("html")[0].proto.body)
        self.assertEqual([button.label for button in self.app.button],
                         ["Clickbait", "Custom Prompt", "Provide Context"])
        self.client.assert_not_called()
        self.request.assert_not_called()

    def test_unconfigured_host_is_closed(self):
        del os.environ["TUBECLUES_PASSWORD"]
        self.app.run()
        self.assertTrue(self.app.error)
        self.assertFalse(self.app.text_input)
        self.client.assert_not_called()
        self.request.assert_not_called()

    def test_local_use_still_works_without_hosted_secrets(self):
        for key in ("FLY_APP_NAME", "RENDER", "TUBECLUES_PASSWORD", "HOST"):
            os.environ.pop(key, None)
        self.app.run()
        self.assertFalse(self.app.error)
        self.assertEqual(self.app.text_input(key="video_url").value, "")

    def test_public_entrypoint_still_requires_gemini(self):
        env = dict(os.environ, TUBECLUES_PUBLIC="1")
        del env["GEMINI_API_KEY"], env["TUBECLUES_PASSWORD"]
        result = subprocess.run(["bash", "entrypoint.sh"], cwd=ROOT, env=env,
                                capture_output=True, text=True, timeout=5)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("GEMINI_API_KEY", result.stderr)

    def test_entrypoint_rejects_missing_secrets(self):
        for missing in ("GEMINI_API_KEY", "TUBECLUES_PASSWORD"):
            with self.subTest(missing=missing):
                env = os.environ.copy()
                del env[missing]
                result = subprocess.run(["bash", "entrypoint.sh"], cwd=ROOT, env=env,
                                        capture_output=True, text=True, timeout=5)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(missing, result.stderr)
