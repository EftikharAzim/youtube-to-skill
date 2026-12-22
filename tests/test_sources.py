"""Regressions for chapter citations, caption provenance, and visual lookups."""

import argparse
import contextlib
import functools
import http.server
import io
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from test_parse import ROOT, ef, ft


class TestCaptions(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name)
        self.info = {"id": "sample", "title": "Practice", "subtitles": {"bn": []},
                     "automatic_captions": {"bn-BD": []},
                     "chapters": [{"start_time": 0, "title": "Before"},
                                  {"start_time": 60, "title": "After"}]}

    def convert(self, lang, downloader):
        argv = ["fetch_transcript.py", "sample", "--lang", lang, "--workdir", str(self.work)]
        with patch.object(sys, "argv", argv), patch.object(ft.shutil, "which", return_value="yt-dlp"), \
                patch.object(ft, "list_videos", return_value=["sample"]), \
                patch.object(ft, "get_info", return_value=self.info), \
                patch.object(ft, "run", side_effect=downloader), \
                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            ft.main()

    def source(self):
        return json.loads((self.work / "metadata.json").read_text())["sources"][0]

    def test_auto_track_and_chapter_boundary(self):
        def download(cmd):
            manual = "--write-subs" in cmd
            lang = "bn" if manual else "bn-BD"
            out = Path(cmd[cmd.index("-o") + 1]).parent / ("sample." + lang + ".json3")
            events = [{"tStartMs": t*1000, "segs": [{"utf8": text}]} for t, text in
                      [(58, "old topic"), (61, "new topic"), (63, "detail")]]
            out.write_text(json.dumps({"events": events}))
            return subprocess.CompletedProcess(cmd, 1 if manual else 0)

        self.convert("bn", download)
        src = self.source()
        self.assertEqual((src["caption_status"], src["captions"], src["caption_language"]),
                         ("ok", "auto", "bn-BD"))
        self.assertEqual(src["words"], 5)
        text = (self.work / "full_text.txt").read_text()
        before, after = text.split("## CHAPTER: After [1:00]")
        self.assertIn("[0:58] old topic", before)
        self.assertNotIn("new topic", before)
        self.assertIn("[1:01] new topic [1:03] detail", after)

    def test_failed_download_ignores_stale_files(self):
        old = self.work / "sample.en.json3"
        old.write_text('{"events":[]}')
        with self.assertRaises(SystemExit):
            self.convert("bn", lambda cmd: subprocess.CompletedProcess(cmd, 1))
        self.assertEqual(self.source()["caption_status"], "download_failed")
        self.assertIsNone(self.source()["captions"])
        self.assertTrue(old.exists())

    def test_timestamped_words_cross_chapter_inside_one_cue(self):
        path = self.work / "sample.json3"
        path.write_text(json.dumps({"events": [{"tStartMs": 59000, "segs": [
            {"utf8": "before"}, {"utf8": " after", "tOffsetMs": 1200},
            {"utf8": " the break"}]}]}))
        self.assertEqual(ft.parse_json3(path, [0, 60]), [(59, "before"), (60.2, "after the break")])

    def test_exact_manual_track_precedes_regional_tracks(self):
        self.info["subtitles"] = {"bn-BD": [], "bn": []}
        def download(cmd):
            self.assertIn("--write-subs", cmd)
            self.assertEqual(cmd[cmd.index("--sub-langs") + 1], "bn")
            raw = Path(cmd[cmd.index("-o") + 1]).parent / "sample.bn.json3"
            raw.write_text('{"events":[{"tStartMs":0,"segs":[{"utf8":"sample"}]}]}')
            return subprocess.CompletedProcess(cmd, 0)
        self.convert("bn", download)
        self.assertEqual(self.source()["captions"], "manual")
        self.assertEqual(self.source()["caption_language"], "bn")

    def test_unavailable_language(self):
        with self.assertRaises(SystemExit):
            self.convert("fr", lambda cmd: self.fail("no matching track to download"))
        self.assertEqual(self.source()["caption_status"], "unavailable")

    def test_playlist_skips_metadata_failure_and_keeps_valid_videos(self):
        def fake_info(url):
            if url == "bad":
                raise ft.MetadataFetchError("private video")
            return self.info

        def download(cmd):
            if "--write-subs" in cmd:
                out = Path(cmd[cmd.index("-o") + 1]).parent / "sample.bn.json3"
                out.write_text('{"events":[{"tStartMs":1000,"segs":[{"utf8":"kept transcript"}]}]}')
                return subprocess.CompletedProcess(cmd, 0)
            return subprocess.CompletedProcess(cmd, 1)

        stdout = io.StringIO()
        argv = ["fetch_transcript.py", "playlist", "--lang", "bn", "--workdir", str(self.work)]
        with patch.object(sys, "argv", argv), \
                patch.object(ft.shutil, "which", return_value="yt-dlp"), \
                patch.object(ft, "list_videos", return_value=["bad", "good"]), \
                patch.object(ft, "get_info", side_effect=fake_info), \
                patch.object(ft, "run", side_effect=download), \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(stdout):
            ft.main()

        meta = json.loads((self.work / "metadata.json").read_text())
        self.assertEqual(meta["total_sources"], 2)
        self.assertEqual(meta["skipped_sources"], 1)
        self.assertEqual(meta["sources"][0]["caption_status"], "metadata_failed")
        self.assertIn("private video", meta["sources"][0]["caption_error"])
        self.assertEqual(meta["sources"][1]["caption_status"], "ok")
        self.assertIn("kept transcript", (self.work / "full_text.txt").read_text())
        summary = json.loads(stdout.getvalue())
        self.assertEqual(summary["skipped"], 1)

    def test_single_video_metadata_failure_exits_after_writing_metadata(self):
        argv = ["fetch_transcript.py", "bad", "--lang", "en", "--workdir", str(self.work)]
        fail = subprocess.CompletedProcess(["yt-dlp"], 1, stdout="", stderr="ERROR: Private video")
        with patch.object(sys, "argv", argv), \
                patch.object(ft.shutil, "which", return_value="yt-dlp"), \
                patch.object(ft, "list_videos", return_value=["bad"]), \
                patch.object(ft, "run", return_value=fail), \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                ft.main()

        meta = json.loads((self.work / "metadata.json").read_text())
        self.assertEqual(meta["sources"][0]["caption_status"], "metadata_failed")
        self.assertIn("Private video", meta["sources"][0]["caption_error"])


class TestFrameRange(unittest.TestCase):
    def test_timestamp_formats(self):
        for value in ("1120", "18:40", "0:18:40"):
            self.assertEqual(ef.timestamp(value), 1120)
        for bad in ("-1", "1:60", "nan"):
            with self.assertRaises(argparse.ArgumentTypeError):
                ef.timestamp(bad)

    @unittest.skipUnless(all(shutil.which(x) for x in ("yt-dlp", "ffmpeg", "ffprobe")),
                         "media tools required for the local recording")
    def test_range_pixels_and_original_timestamps(self):
        class QuietHandler(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *args):
                pass

        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            # The uncut source is black before 2s, blue from 2s, and red from 4s.
            colors = ("drawbox=color=blue:t=fill:enable='gte(t,2)',"
                      "drawbox=color=red:t=fill:enable='gte(t,4)'")
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "color=black:s=96x64:r=4:d=7", "-vf", colors,
                            "-c:v", "mpeg4", "-movflags", "+faststart", str(work / "lecture.mp4")],
                           check=True, timeout=30)
            handler = functools.partial(QuietHandler, directory=temp)
            with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    url = f"http://127.0.0.1:{server.server_port}/lecture.mp4"
                    cmd = [sys.executable, str(ROOT / "scripts/extract_frames.py"), url,
                           "--workdir", temp, "--start", "0:02", "--end", "6", "--max-frames", "2"]
                    result = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
                finally:
                    server.shutdown()
            self.assertEqual(result.returncode, 0, result.stderr)
            index = json.loads(Path(json.loads(result.stdout)["index"]).read_text())
            self.assertEqual([f["t_seconds"] for f in index], [2, 4])
            for frame, expected_channel in zip(index, [2, 0]):
                rgb = subprocess.check_output(["ffmpeg", "-v", "error", "-i", frame["file"],
                                               "-vf", "scale=1:1", "-pix_fmt", "rgb24",
                                               "-f", "rawvideo", "-"], timeout=10)
                self.assertGreater(rgb[expected_channel], 200)
                self.assertTrue(frame["url"].endswith(f"&t={int(frame['t_seconds'])}s"))
