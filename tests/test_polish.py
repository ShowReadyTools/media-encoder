"""Saved presets and the update check (no network: urlopen is mocked)."""
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from encoder import userpresets, update  # noqa: E402


class UserPresetsTest(unittest.TestCase):
    def test_save_load_delete(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"MEDIA_ENCODER_HOME": home}):
            self.assertEqual(userpresets.load(), {})
            userpresets.save("disguise HAP Q", {"preset": "hap_q", "audio_mode": "strip_wav"})
            self.assertEqual(userpresets.load()["disguise HAP Q"]["preset"], "hap_q")
            userpresets.delete("disguise HAP Q")
            self.assertEqual(userpresets.load(), {})

    def test_rejects_empty(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"MEDIA_ENCODER_HOME": home}):
            with self.assertRaises(ValueError):
                userpresets.save("  ", {"preset": "hap"})
            with self.assertRaises(ValueError):
                userpresets.save("x", {})


class UpdateTest(unittest.TestCase):
    def setUp(self):
        update._CACHE.update(at=0.0, result=None)

    def test_versions(self):
        self.assertTrue(update.is_newer("v1.2.0", "v1.1.9"))
        self.assertTrue(update.is_newer("v1.2.0", "v1.2.0-beta.1"))
        self.assertFalse(update.is_newer("v1.2.0", "v1.2.0"))
        self.assertFalse(update.is_newer("v1.2.0", "dev"))

    def _fake(self, tag):
        body = io.BytesIO(json.dumps({"tag_name": tag, "html_url": "https://github.com/x"}).encode())
        cm = mock.MagicMock()
        cm.__enter__.return_value = body
        return cm

    def test_available(self):
        with mock.patch("urllib.request.urlopen", return_value=self._fake("v2.0.0")):
            r = update.check("v1.0.0")
        self.assertTrue(r["available"])
        self.assertEqual(r["latest"], "v2.0.0")

    def test_dev_build_never_checks(self):
        with mock.patch("urllib.request.urlopen") as u:
            r = update.check("dev")
        u.assert_not_called()
        self.assertFalse(r["available"])

    def test_offline_is_silent(self):
        with mock.patch("urllib.request.urlopen", side_effect=OSError("offline")):
            r = update.check("v1.0.0")
        self.assertFalse(r["available"])


if __name__ == "__main__":
    unittest.main()
