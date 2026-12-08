"""Exercise conversion directory isolation without network access."""

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_parse import FIXTURE, ft


class TestWorkdir(unittest.TestCase):
    def run_conversion(self, extra_args=()):
        output = io.StringIO()
        with patch.object(ft.sys, "argv", ["fetch_transcript.py", "https://example.test/video", *extra_args]), \
             patch.object(ft.shutil, "which", return_value="yt-dlp"), \
             patch.object(ft, "list_videos", return_value=["https://example.test/video"]), \
             patch.object(ft, "get_info", return_value={"id": "fixture", "title": "Fixture"}), \
             patch.object(ft, "download_captions", return_value=ft.CaptionTrack(
                 ft.parse_json3(FIXTURE), "manual", "en")), \
             contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
            ft.main()
        return Path(json.loads(output.getvalue())["workdir"])

    def test_default_runs_keep_separate_outputs(self):
        first = self.run_conversion()
        self.addCleanup(shutil.rmtree, first)
        original = (first / "full_text.txt").read_bytes()
        second = self.run_conversion()
        self.addCleanup(shutil.rmtree, second)
        self.assertNotEqual(first, second)
        self.assertEqual((first / "full_text.txt").read_bytes(), original)
        for directory in (first, second):
            metadata = json.loads((directory / "metadata.json").read_text())
            self.assertEqual(Path(metadata["full_text_path"]).parent, directory)

    def test_explicit_directory_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            actual = self.run_conversion(["--workdir", directory])
            self.assertEqual(actual, Path(directory))
            self.assertTrue((actual / "metadata.json").is_file())
