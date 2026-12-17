"""Unit tests for the cross-platform helpers, error hints and system check.
They run on a clean Linux runner without ffmpeg."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from encoder import sysutil, errors, doctor, tools  # noqa: E402


class DataDirTest(unittest.TestCase):
    def test_override_and_legacy_move(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as old:
            legacy = os.path.join(old, "watch_state.json")
            with open(legacy, "w") as f:
                f.write("{}")
            with mock.patch.dict(os.environ, {"MEDIA_ENCODER_HOME": home}):
                self.assertEqual(sysutil.data_dir(), home)
                p = sysutil.data_file("watch_state.json", legacy=legacy)
                self.assertEqual(p, os.path.join(home, "watch_state.json"))
                self.assertTrue(os.path.isfile(p))
                self.assertFalse(os.path.exists(legacy))
                self.assertTrue(os.path.isdir(sysutil.logs_dir()))

    def test_exe_name(self):
        with mock.patch.object(sysutil, "IS_WINDOWS", True):
            self.assertEqual(sysutil.exe("ffmpeg"), "ffmpeg.exe")
            self.assertEqual(sysutil.exe("ffmpeg.exe"), "ffmpeg.exe")
        with mock.patch.object(sysutil, "IS_WINDOWS", False):
            self.assertEqual(sysutil.exe("ffmpeg"), "ffmpeg")

    def test_app_root_is_repo(self):
        self.assertTrue(os.path.isdir(os.path.join(sysutil.app_root(), "ui")))


class ErrorHintTest(unittest.TestCase):
    def test_known(self):
        self.assertIn("full", errors.explain("av_interleaved_write_frame(): No space left on device"))
        self.assertIn("damaged", errors.explain("[mov,mp4] moov atom not found\nclip.mp4: Invalid data"))
        self.assertIn("memory", errors.explain("Cannot allocate memory"))

    def test_unknown(self):
        self.assertEqual(errors.explain("something odd"), "")
        self.assertEqual(errors.explain(None), "")


class DoctorTest(unittest.TestCase):
    def _caps(self, **kw):
        base = {"ffmpeg": "/x/ffmpeg", "version": "7.1", "hap": True, "prores_ks": True,
                "videotoolbox_works": False, "zscale": True, "notchlc": False, "bundled": True}
        base.update(kw)
        return base

    def test_ready(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"MEDIA_ENCODER_HOME": home}), \
                mock.patch.object(doctor, "capabilities", return_value=self._caps()):
            r = doctor.run_checks("/usr/bin/mpv")
        self.assertTrue(r["ready"])
        ids = {c["id"]: c["status"] for c in r["checks"]}
        self.assertEqual(ids["ffmpeg"], "ok")
        self.assertEqual(ids["hap"], "ok")

    def test_no_ffmpeg_blocks(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"MEDIA_ENCODER_HOME": home}), \
                mock.patch.object(doctor, "capabilities", return_value=self._caps(ffmpeg=None)):
            r = doctor.run_checks(None)
        self.assertFalse(r["ready"])
        self.assertTrue(r["checks"][0]["fix"])

    def test_no_hap_is_a_problem_not_a_block(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"MEDIA_ENCODER_HOME": home}), \
                mock.patch.object(doctor, "capabilities", return_value=self._caps(hap=False)):
            r = doctor.run_checks(None)
        self.assertTrue(r["ready"])
        self.assertGreaterEqual(r["problems"], 1)


class ToolsTest(unittest.TestCase):
    def test_bundled_dir_first(self):
        self.assertEqual(tools.CANDIDATE_DIRS[0], tools.BUNDLED_DIR)

    def test_install_hint(self):
        self.assertTrue(tools.install_hint())


if __name__ == "__main__":
    unittest.main()
