# app/tests/test_profile_api.py

import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

# Patch start_ollama_engine in main before lifespan runs
with patch("app.main.start_ollama_engine", return_value=None):
    from fastapi.testclient import TestClient
    from app.main import app

    class TestProfileAPI(unittest.TestCase):

        @classmethod
        def setUpClass(cls):
            with patch("app.main.start_ollama_engine", return_value=None):
                cls.client = TestClient(app)

        def test_health_check(self):
            response = self.client.get("/")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["status"], "ok")

        def test_get_current_profile_me(self):
            response = self.client.get("/profile/me")
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertIn("id", data)
            self.assertIn("profile_uuid", data)
            self.assertIn("app_version", data)

        def test_get_and_update_profile_settings(self):
            get_res = self.client.get("/profile/settings")
            self.assertEqual(get_res.status_code, 200)
            settings_data = get_res.json()
            self.assertIn("theme", settings_data)

            put_res = self.client.put(
                "/profile/settings",
                json={
                    "theme": "dark",
                    "default_persona": "technical",
                }
            )
            self.assertEqual(put_res.status_code, 200)
            updated_data = put_res.json()["settings"]
            self.assertEqual(updated_data["theme"], "dark")
            self.assertEqual(updated_data["default_persona"], "technical")


if __name__ == "__main__":
    unittest.main()
