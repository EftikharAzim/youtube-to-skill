"""Regressions for chapter citations, caption provenance, and visual lookups."""

import argparse
import contextlib
import functools
import http.server
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from test_parse import ROOT, ef, ft


class TestDescriptionChapters(unittest.TestCase):
    def test_parses_common_chapter_formats(self):
        desc = "\n".join([
            "Intro paragraph",
            "",
            "00:00 Intro",
            "(00:05) Setup",
            "[01:20] - Demo",
            "12:34: Architecture",
            "1:02:03 Deep dive",
            "",
            "Follow me on GitHub",
            "Meeting at 02:00 UTC",
        ])
        chapters = ft.chapters_from_description(desc)
        self.assertEqual(
            chapters,
            [
                {"start_time": 0, "title": "Intro"},
                {"start_time": 5, "title": "Setup"},
                {"start_time": 80, "title": "Demo"},
                {"start_time": 754, "title": "Architecture"},
                {"start_time": 3723, "title": "Deep dive"},
            ],
        )

    def test_rejects_bad_seconds_single_entry_and_out_of_order(self):
        self.assertEqual(ft.chapters_from_description("1:2 foo\n2:3 bar"), [])
        self.assertEqual(ft.chapters_from_description("00:00 Only"), [])
        self.assertEqual(ft.chapters_from_description("01:00 Later\n00:30 Earlier"), [])

    def test_prefers_existing_chapters(self):
        existing = [{"start_time": 0, "title": "Official"}]
        info = {"chapters": existing, "description": "00:00 Intro\n01:00 Next"}
        self.assertEqual(ft.resolve_chapters(info), existing)

    def test_rejects_chapters_beyond_video_duration(self):
        desc_only_schedule = "10:00 Doors open\n11:00 Keynote"
        self.assertEqual(ft.chapters_from_description(desc_only_schedule, duration=300), [])

        mixed = "\n".join([
            "10:00 Doors open",
            "11:00 Keynote",
            "",
            "Chapters:",
            "00:00 Intro",
            "02:00 Demo",
        ])
        expected = [
            {"start_time": 0, "title": "Intro"},
            {"start_time": 120, "title": "Demo"},
        ]
        self.assertEqual(ft.chapters_from_description(mixed, duration=300), expected)
        info = {"description": desc_only_schedule, "duration": 300}
        self.assertEqual(ft.resolve_chapters(info), [])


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
        url = "https://example.test/sample"
        argv = ["fetch_transcript.py", url, "--lang", lang, "--workdir", str(self.work)]
        with patch.object(sys, "argv", argv), patch.object(ft.shutil, "which", return_value="yt-dlp"), \
                patch.object(ft, "list_videos", return_value=[url]), \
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
        bad_url = "https://example.test/bad"
        good_url = "https://example.test/good"

        def fake_info(url):
            if url == bad_url:
                raise ft.MetadataFetchError("private video")
            return self.info

        def download(cmd):
            if "--write-subs" in cmd:
                out = Path(cmd[cmd.index("-o") + 1]).parent / "sample.bn.json3"
                out.write_text('{"events":[{"tStartMs":1000,"segs":[{"utf8":"kept transcript"}]}]}')
                return subprocess.CompletedProcess(cmd, 0)
            return subprocess.CompletedProcess(cmd, 1)

        stdout = io.StringIO()
        argv = ["fetch_transcript.py", "https://example.test/playlist", "--lang", "bn", "--workdir", str(self.work)]
        with patch.object(sys, "argv", argv), \
                patch.object(ft.shutil, "which", return_value="yt-dlp"), \
                patch.object(ft, "list_videos", return_value=[bad_url, good_url]), \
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
        argv = ["fetch_transcript.py", "https://example.test/bad", "--lang", "en", "--workdir", str(self.work)]
        fail = subprocess.CompletedProcess(["yt-dlp"], 1, stdout="", stderr="ERROR: Private video")
        with patch.object(sys, "argv", argv), \
                patch.object(ft.shutil, "which", return_value="yt-dlp"), \
                patch.object(ft, "list_videos", return_value=["https://example.test/bad"]), \
                patch.object(ft, "run", return_value=fail), \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                ft.main()

        meta = json.loads((self.work / "metadata.json").read_text())
        self.assertEqual(meta["sources"][0]["caption_status"], "metadata_failed")
        self.assertIn("Private video", meta["sources"][0]["caption_error"])

    def test_parse_vtt_dedupes_rolling_lines_and_strips_tags(self):
        vtt = self.work / "rolling.vtt"
        vtt.write_text(
            "WEBVTT\n\n"
            "NOTE speaker intro\n\n"
            "00:00.000 --> 00:02.000\n"
            "Hello <c>world</c> &amp; friends\n\n"
            "00:02.000 --> 00:04.000\n"
            "Hello world & friends\n"
            "<00:02.500>Second line\n\n"
            "00:04.000 --> 00:05.000\n"
            "Second line\n"
            "Third line\n",
            encoding="utf-8",
        )
        events = ft.parse_vtt(vtt)
        self.assertEqual(
            events,
            [(0.0, "Hello world & friends"), (2.0, "Second line"), (4.0, "Third line")],
        )

    def test_parse_srt_basic(self):
        srt = self.work / "talk.srt"
        srt.write_text(
            "1\n00:00:01,500 --> 00:00:03,000\n<i>First</i> line\n\n"
            "2\n00:01:02,250 --> 00:01:04,000\nSecond line\n",
            encoding="utf-8",
        )
        self.assertEqual(ft.parse_srt(srt), [(1.5, "First line"), (62.25, "Second line")])

    def test_vtt_fallback_when_json3_absent(self):
        def download(cmd):
            self.assertEqual(cmd[cmd.index("--sub-format") + 1], "json3/vtt/srt")
            if "--write-subs" in cmd:
                out = Path(cmd[cmd.index("-o") + 1]).parent / "sample.bn.vtt"
                out.write_text("WEBVTT\n\n00:01.000 --> 00:02.000\nfallback caption\n")
                return subprocess.CompletedProcess(cmd, 0)
            return subprocess.CompletedProcess(cmd, 1)

        self.convert("bn", download)
        src = self.source()
        self.assertEqual((src["caption_status"], src["caption_format"]), ("ok", "vtt"))
        self.assertIn("fallback caption", (self.work / "full_text.txt").read_text())

    def test_local_vtt_works_without_ytdlp(self):
        vtt = self.work / "local_talk.vtt"
        vtt.write_text("WEBVTT\n\n00:00.500 --> 00:02.000\noffline talk text\n", encoding="utf-8")
        argv = ["fetch_transcript.py", str(vtt), "--title", "Local Talk", "--workdir", str(self.work)]
        with patch.object(sys, "argv", argv), \
                patch.object(ft.shutil, "which", return_value=None), \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            ft.main()

        src = self.source()
        self.assertEqual((src["caption_status"], src["captions"], src["caption_format"]),
                         ("ok", "local", "vtt"))
        self.assertEqual(src["title"], "Local Talk")
        text = (self.work / "full_text.txt").read_text()
        self.assertIn("=== VIDEO: Local Talk", text)
        self.assertIn("offline talk text", text)

    def test_cookies_from_browser_forwarded_to_ytdlp(self):
        seen_cmds = []

        def fake_run(cmd):
            seen_cmds.append(cmd)
            if "--flat-playlist" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps({"_type": "video"}), stderr="")
            if "-J" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(self.info), stderr="")
            out = Path(cmd[cmd.index("-o") + 1]).parent / "sample.bn.json3"
            out.write_text('{"events":[{"tStartMs":0,"segs":[{"utf8":"authed"}]}]}')
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        argv = ["fetch_transcript.py", "https://example.test/video", "--lang", "bn",
                "--cookies-from-browser", "chrome", "--workdir", str(self.work)]
        with patch.object(sys, "argv", argv), \
                patch.object(ft.shutil, "which", return_value="yt-dlp"), \
                patch.object(ft, "run", side_effect=fake_run), \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            ft.main()

        self.assertEqual(len(seen_cmds), 3)
        for cmd in seen_cmds:
            idx = cmd.index("--cookies-from-browser")
            self.assertEqual(cmd[idx + 1], "chrome")

    def test_flag_like_url_rejected_and_ytdlp_uses_double_dash(self):
        argv = ["fetch_transcript.py", "--workdir", str(self.work), "--", "--exec=echo pwned"]
        with patch.object(sys, "argv", argv), \
                patch.object(ft.shutil, "which", return_value="yt-dlp"), \
                patch.object(ft, "run", side_effect=AssertionError("yt-dlp must not run")), \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                ft.main()
        meta = json.loads((self.work / "metadata.json").read_text())
        self.assertEqual(meta["sources"][0]["caption_status"], "parse_failed")
        self.assertIn("local file not found", meta["sources"][0]["caption_error"])

        seen_cmds = []
        url = "https://example.test/sample"

        def fake_run(cmd):
            seen_cmds.append(cmd)
            if "--flat-playlist" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps({"_type": "video"}), stderr="")
            if "-J" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(self.info), stderr="")
            out = Path(cmd[cmd.index("-o") + 1]).parent / "renamed_id.bn.vtt"
            out.write_text("WEBVTT\n\n00:01.000 --> 00:02.000\nhello\n", encoding="utf-8")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        argv2 = ["fetch_transcript.py", url, "--lang", "bn", "--workdir", str(self.work)]
        with patch.object(sys, "argv", argv2), \
                patch.object(ft.shutil, "which", return_value="yt-dlp"), \
                patch.object(ft, "run", side_effect=fake_run), \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            ft.main()
        self.assertEqual(len(seen_cmds), 3)
        for cmd in seen_cmds:
            self.assertEqual(cmd[-2:], ["--", url])

    def test_vtt_preserves_generics_handles_spaced_blank_lines_and_splits_chapters(self):
        vtt = self.work / "tech.vtt"
        vtt.write_text(
            "WEBVTT\n"
            "Language: fr\n"
            "   \n"
            "00:00.000 --> 00:03.000\n"
            "Use std::vector<int> when if (a < b && c > d)\n"
            "\t  \n"
            "00:59.000 --> 01:02.000\n"
            "before <00:01:00.200><c>after the break</c>\n",
            encoding="utf-8",
        )
        self.assertEqual(ft.extract_vtt_language(vtt), "fr")
        events = ft.parse_vtt(vtt, chapter_starts=[0, 60])
        self.assertEqual(
            events,
            [
                (0.0, "Use std::vector<int> when if (a < b && c > d)"),
                (59.0, "before"),
                (60.2, "after the break"),
            ],
        )

    def test_local_vtt_without_lang_uses_vtt_header_or_none(self):
        vtt = self.work / "fr_talk.vtt"
        vtt.write_text(
            "WEBVTT\nLanguage: fr\n\n00:00.000 --> 00:01.000\nbonjour\n",
            encoding="utf-8",
        )
        srt = self.work / "unknown.srt"
        srt.write_text(
            "1\n00:00:00,000 --> 00:00:01,000\nsalut\n",
            encoding="utf-8",
        )
        argv = ["fetch_transcript.py", str(vtt), str(srt), "--workdir", str(self.work)]
        with patch.object(sys, "argv", argv), \
                patch.object(ft.shutil, "which", return_value=None), \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            ft.main()
        meta = json.loads((self.work / "metadata.json").read_text())
        self.assertEqual(meta["sources"][0]["caption_language"], "fr")
        self.assertIsNone(meta["sources"][1]["caption_language"])

    def test_missing_local_file_does_not_call_ytdlp(self):
        missing = self.work / "does_not_exist.vtt"
        argv = ["fetch_transcript.py", str(missing), "--workdir", str(self.work)]
        with patch.object(sys, "argv", argv), \
                patch.object(ft.shutil, "which", return_value=None), \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                ft.main()
        meta = json.loads((self.work / "metadata.json").read_text())
        self.assertEqual(meta["sources"][0]["caption_status"], "parse_failed")
        self.assertIn("local file not found", meta["sources"][0]["caption_error"])

    def test_multi_url_list_videos_failure_continues_to_next_url(self):
        bad_url = "https://example.test/broken"
        good_url = "https://example.test/ok"

        def fake_list(url, max_videos):
            if url == bad_url:
                raise ft.MetadataFetchError("404 not found")
            return [good_url]

        def download(cmd):
            if "--write-subs" in cmd:
                out = Path(cmd[cmd.index("-o") + 1]).parent / "sample.bn.json3"
                out.write_text('{"events":[{"tStartMs":1000,"segs":[{"utf8":"second survived"}]}]}')
                return subprocess.CompletedProcess(cmd, 0)
            return subprocess.CompletedProcess(cmd, 1)

        argv = ["fetch_transcript.py", bad_url, good_url, "--lang", "bn", "--workdir", str(self.work)]
        with patch.object(sys, "argv", argv), \
                patch.object(ft.shutil, "which", return_value="yt-dlp"), \
                patch.object(ft, "list_videos", side_effect=fake_list), \
                patch.object(ft, "get_info", return_value=self.info), \
                patch.object(ft, "run", side_effect=download), \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            ft.main()
        meta = json.loads((self.work / "metadata.json").read_text())
        self.assertEqual(meta["total_sources"], 2)
        self.assertEqual(meta["sources"][0]["caption_status"], "metadata_failed")
        self.assertEqual(meta["sources"][1]["caption_status"], "ok")
        self.assertIn("second survived", (self.work / "full_text.txt").read_text())

    def test_subprocess_timeout_converted_to_exit_124(self):
        with patch.object(ft.subprocess, "run", side_effect=subprocess.TimeoutExpired(["yt-dlp"], 120)):
            proc = ft.run(["yt-dlp", "https://example.test/slow"])
        self.assertEqual(proc.returncode, 124)
        self.assertIn("timed out", proc.stderr)

    def test_multilang_fallback_and_auto(self):
        def download(cmd):
            lang_code = cmd[cmd.index("--sub-langs") + 1]
            if lang_code == "bn":
                out = Path(cmd[cmd.index("-o") + 1]).parent / "sample.bn.json3"
                out.write_text('{"events":[{"tStartMs":0,"segs":[{"utf8":"bn fallback"}]}]}')
                return subprocess.CompletedProcess(cmd, 0)
            return subprocess.CompletedProcess(cmd, 1)

        self.convert("fr,bn", download)
        src = self.source()
        self.assertEqual((src["caption_status"], src["caption_language"]), ("ok", "bn"))
        self.assertIn("bn fallback", (self.work / "full_text.txt").read_text())

        self.info["subtitles"] = {"es": [], "en-US": []}
        self.info["automatic_captions"] = {"es-orig": []}
        self.info["language"] = "es"

        def download_auto(cmd):
            lang_code = cmd[cmd.index("--sub-langs") + 1]
            self.assertEqual(lang_code, "es")
            out = Path(cmd[cmd.index("-o") + 1]).parent / "sample.es.json3"
            out.write_text('{"events":[{"tStartMs":0,"segs":[{"utf8":"hola"}]}]}')
            return subprocess.CompletedProcess(cmd, 0)

        self.convert("auto", download_auto)
        self.assertEqual(self.source()["caption_language"], "es")

    def test_min_duration_skips_short_videos(self):
        short_info = dict(self.info, id="short1", title="Short Clip", duration=45)
        argv = ["fetch_transcript.py", "https://example.test/short", "--min-duration", "60",
                "--workdir", str(self.work)]
        with patch.object(sys, "argv", argv), \
                patch.object(ft.shutil, "which", return_value="yt-dlp"), \
                patch.object(ft, "list_videos", return_value=["https://example.test/short"]), \
                patch.object(ft, "get_info", return_value=short_info), \
                patch.object(ft, "download_captions", side_effect=AssertionError("should skip")), \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                ft.main()
        src = self.source()
        self.assertEqual(src["caption_status"], "skipped_short")
        self.assertIn("45s", src["caption_error"])

    def test_resume_reuses_cached_videos_and_retries_failures(self):
        url1 = "https://example.test/one"
        url2 = "https://example.test/two"
        info1 = dict(self.info, id="one", title="First", subtitles={"en": []}, automatic_captions={})
        info2 = dict(self.info, id="two", title="Second", subtitles={"en": []}, automatic_captions={})

        def download(cmd):
            out = Path(cmd[cmd.index("-o") + 1]).parent / "track.en.json3"
            if url1 in cmd:
                out.write_text('{"events":[{"tStartMs":0,"segs":[{"utf8":"first body"}]}]}')
            else:
                out.write_text('{"events":[{"tStartMs":0,"segs":[{"utf8":"second body"}]}]}')
            return subprocess.CompletedProcess(cmd, 0)

        def info_run1(url):
            if url == url2:
                raise ft.MetadataFetchError("temporary 429")
            return info1

        argv = ["fetch_transcript.py", url1, url2, "--lang", "en", "--workdir", str(self.work)]
        with patch.object(sys, "argv", argv), \
                patch.object(ft.shutil, "which", return_value="yt-dlp"), \
                patch.object(ft, "list_videos", side_effect=lambda u, m: [u]), \
                patch.object(ft, "get_info", side_effect=info_run1), \
                patch.object(ft, "run", side_effect=download), \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            ft.main()

        calls_run2 = []

        def info_run2(url):
            calls_run2.append(url)
            return info2

        argv2 = argv + ["--resume"]
        with patch.object(sys, "argv", argv2), \
                patch.object(ft.shutil, "which", return_value="yt-dlp"), \
                patch.object(ft, "list_videos", side_effect=lambda u, m: [u]), \
                patch.object(ft, "get_info", side_effect=info_run2), \
                patch.object(ft, "run", side_effect=download), \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            ft.main()

        self.assertEqual(calls_run2, [url2])
        text = (self.work / "full_text.txt").read_text()
        self.assertIn("first body", text)
        self.assertIn("second body", text)

    def test_whisper_opt_in_and_missing_backend(self):
        no_caps = {"id": "nocaps", "title": "Silent", "subtitles": {}, "automatic_captions": {}}
        fake_track = ft.CaptionTrack([(0.0, "whispered line")], "whisper", "en", "vtt")
        argv = ["fetch_transcript.py", "https://example.test/nocaps", "--whisper",
                "--workdir", str(self.work)]
        with patch.object(sys, "argv", argv), \
                patch.object(ft.shutil, "which", return_value="yt-dlp"), \
                patch.object(ft, "list_videos", return_value=["https://example.test/nocaps"]), \
                patch.object(ft, "get_info", return_value=no_caps), \
                patch.object(ft, "transcribe_with_whisper", return_value=fake_track), \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            ft.main()
        src = self.source()
        self.assertEqual((src["caption_status"], src["captions"], src["whisper_model"]),
                         ("ok", "whisper", "base"))
        self.assertIn("whispered line", (self.work / "full_text.txt").read_text())

        with patch.object(sys, "argv", argv), \
                patch.object(ft.shutil, "which", return_value="yt-dlp"), \
                patch.object(ft, "list_videos", return_value=["https://example.test/nocaps"]), \
                patch.object(ft, "get_info", return_value=no_caps), \
                patch.object(ft, "find_whisper_backend", return_value=None), \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                ft.main()
        self.assertEqual(self.source()["caption_status"], "whisper_failed")
        self.assertIn("no local Whisper backend", self.source()["caption_error"])

    def test_invalid_whisper_model_rejected(self):
        argv = ["fetch_transcript.py", "https://example.test/v", "--whisper-model", "--exec=id"]
        with patch.object(sys, "argv", argv), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                ft.main()

    def test_auto_lang_caps_fallback_and_aborts_on_429(self):
        many_tracks = {f"lang{i:02d}": [] for i in range(50)}
        info_no_lang = {
            "id": "many",
            "title": "Many",
            "language": None,
            "subtitles": {},
            "automatic_captions": many_tracks,
        }
        seen = []

        def fail_download(cmd):
            seen.append(cmd[cmd.index("--sub-langs") + 1])
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="not available")

        with patch.object(ft, "run", side_effect=fail_download):
            with self.assertRaises(ft.CaptionDownloadError):
                ft.download_captions("https://example.test/many", info_no_lang, "auto", self.work)
        self.assertEqual(len(seen), ft.AUTO_FALLBACK_TRACK_LIMIT)

        with_orig = dict(many_tracks)
        with_orig["ja-orig"] = []
        info_orig = dict(info_no_lang, automatic_captions=with_orig)
        seen_orig = []

        def download_orig(cmd):
            code = cmd[cmd.index("--sub-langs") + 1]
            seen_orig.append(code)
            raw_code = code.replace("\\", "")
            out = Path(cmd[cmd.index("-o") + 1]).parent / f"many.{raw_code}.json3"
            out.write_text('{"events":[{"tStartMs":0,"segs":[{"utf8":"orig"}]}]}', encoding="utf-8")
            return subprocess.CompletedProcess(cmd, 0)

        with patch.object(ft, "run", side_effect=download_orig):
            track = ft.download_captions("https://example.test/many", info_orig, "auto", self.work)
        self.assertEqual(seen_orig, ["ja\\-orig"])
        self.assertEqual(track.language, "ja-orig")

        info_es = {
            "id": "esvid",
            "title": "Spanish",
            "language": "es",
            "subtitles": {"fr": []},
            "automatic_captions": {"es-orig": [], "fr": []},
        }
        seen_es = []

        def download_es(cmd):
            code = cmd[cmd.index("--sub-langs") + 1]
            seen_es.append(code)
            raw_code = code.replace("\\", "")
            out = Path(cmd[cmd.index("-o") + 1]).parent / f"esvid.{raw_code}.json3"
            out.write_text('{"events":[{"tStartMs":0,"segs":[{"utf8":"hola"}]}]}', encoding="utf-8")
            return subprocess.CompletedProcess(cmd, 0)

        with patch.object(ft, "run", side_effect=download_es):
            track_es = ft.download_captions("https://example.test/es", info_es, "auto", self.work)
        self.assertEqual(seen_es, ["es\\-orig"])
        self.assertEqual((track_es.kind, track_es.language), ("auto", "es-orig"))

        info_429 = {
            "id": "rl",
            "title": "Rate Limited",
            "subtitles": {"en": [], "es": [], "fr": []},
            "automatic_captions": {},
        }
        seen_429 = []

        def fail_429(cmd):
            seen_429.append(cmd[cmd.index("--sub-langs") + 1])
            return subprocess.CompletedProcess(
                cmd, 1, stdout="", stderr="ERROR: HTTP Error 429: Too Many Requests"
            )

        with patch.object(ft, "run", side_effect=fail_429):
            with self.assertRaises(ft.CaptionDownloadError) as ctx:
                ft.download_captions("https://example.test/rl", info_429, "en,es,fr", self.work)
        self.assertEqual(len(seen_429), 1)
        self.assertIn("429", str(ctx.exception))

    def test_resume_invalidates_edited_local_file_and_cleans_cache_tmp(self):
        vtt = self.work / "notes.vtt"
        vtt.write_text("WEBVTT\n\n00:00.000 --> 00:01.000\nversion one\n", encoding="utf-8")
        argv = ["fetch_transcript.py", str(vtt), "--workdir", str(self.work)]
        with patch.object(sys, "argv", argv), \
                patch.object(ft.shutil, "which", return_value=None), \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            ft.main()
        self.assertIn("version one", (self.work / "full_text.txt").read_text(encoding="utf-8"))

        vtt.write_text(
            "WEBVTT\n\n00:00.000 --> 00:01.000\nversion two updated content\n",
            encoding="utf-8",
        )
        with patch.object(sys, "argv", argv + ["--resume"]), \
                patch.object(ft.shutil, "which", return_value=None), \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            ft.main()
        self.assertIn(
            "version two updated content",
            (self.work / "full_text.txt").read_text(encoding="utf-8"),
        )

        cache_dir = self.work / "cache"
        with self.assertRaises(TypeError):
            ft._save_cache(cache_dir / "bad.json", {"bad": object()}, "section")
        self.assertEqual(list(cache_dir.glob("*.tmp")), [])

    def test_transcribe_with_whisper_backends_and_lang_passthrough(self):
        self.assertTrue(ft._is_valid_whisper_model(r"C:\Users\me\My Models\ggml-base.bin"))
        self.assertTrue(ft._is_valid_whisper_model("base"))
        for bad in ("--exec=id", "", "   ", "base\n--bad"):
            self.assertFalse(ft._is_valid_whisper_model(bad))

        url = "https://example.test/nocaps"
        no_caps = {"id": "nocaps", "title": "Silent", "subtitles": {}, "automatic_captions": {}}
        seen_whisper_cmds = []

        def fake_whisper_run(cmd, timeout=ft.CMD_TIMEOUT_S):
            seen_whisper_cmds.append((cmd, timeout))
            if cmd[0] == "yt-dlp":
                self.assertEqual(cmd[-2:], ["--", url])
                self.assertEqual(timeout, ft.WHISPER_TIMEOUT_S)
                out_tpl = Path(cmd[cmd.index("-o") + 1])
                (out_tpl.parent / "audio.webm").write_bytes(b"audio")
                return subprocess.CompletedProcess(cmd, 0)
            self.assertEqual(cmd[0], "whisper")
            self.assertEqual(timeout, ft.WHISPER_TIMEOUT_S)
            out_dir = Path(cmd[cmd.index("--output_dir") + 1])
            (out_dir / "audio.vtt").write_text(
                "WEBVTT\nLanguage: de\n\n00:00.000 --> 00:01.000\nhallo welt\n",
                encoding="utf-8",
            )
            return subprocess.CompletedProcess(cmd, 0)

        argv_auto = ["fetch_transcript.py", url, "--whisper", "--workdir", str(self.work)]
        with patch.object(sys, "argv", argv_auto), \
                patch.object(ft.shutil, "which", return_value="yt-dlp"), \
                patch.object(ft, "list_videos", return_value=[url]), \
                patch.object(ft, "get_info", return_value=no_caps), \
                patch.object(ft, "find_whisper_backend", return_value="whisper"), \
                patch.object(ft, "run", side_effect=fake_whisper_run), \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            ft.main()
        whisper_auto_cmd = [cmd for cmd, _ in seen_whisper_cmds if cmd[0] == "whisper"][0]
        self.assertNotIn("--language", whisper_auto_cmd)
        self.assertEqual(self.source()["caption_language"], "de")
        self.assertIn("hallo welt", (self.work / "full_text.txt").read_text(encoding="utf-8"))

        seen_whisper_cmds.clear()
        argv_es = ["fetch_transcript.py", url, "--whisper", "--lang", "es", "--workdir", str(self.work)]
        with patch.object(sys, "argv", argv_es), \
                patch.object(ft.shutil, "which", return_value="yt-dlp"), \
                patch.object(ft, "list_videos", return_value=[url]), \
                patch.object(ft, "get_info", return_value=no_caps), \
                patch.object(ft, "find_whisper_backend", return_value="whisper"), \
                patch.object(ft, "run", side_effect=fake_whisper_run), \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            ft.main()
        whisper_es_cmd = [cmd for cmd, _ in seen_whisper_cmds if cmd[0] == "whisper"][0]
        self.assertEqual(whisper_es_cmd[whisper_es_cmd.index("--language") + 1], "es")

        local_audio = self.work / "sample.wav"
        local_audio.write_bytes(b"wav")
        with patch.object(ft, "find_whisper_backend", return_value="whisper-cli"), \
                patch.object(ft, "run", side_effect=AssertionError("must not run")):
            with self.assertRaises(ft.WhisperTranscriptionError) as ctx_cli:
                ft.transcribe_with_whisper(str(local_audio), no_caps, self.work, model="base")
        self.assertIn("local ggml model file path", str(ctx_cli.exception))

        model_file = self.work / "ggml-base.bin"
        model_file.write_bytes(b"bin")
        seen_cli = []

        def fake_cli_run(cmd, timeout=ft.CMD_TIMEOUT_S):
            seen_cli.append((cmd, timeout))
            prefix = Path(cmd[cmd.index("-of") + 1])
            prefix.with_suffix(".vtt").write_text(
                "WEBVTT\n\n00:00.000 --> 00:01.000\ncli line\n",
                encoding="utf-8",
            )
            return subprocess.CompletedProcess(cmd, 0)

        with patch.object(ft, "find_whisper_backend", return_value="whisper-cli"), \
                patch.object(ft, "run", side_effect=fake_cli_run):
            cli_track = ft.transcribe_with_whisper(
                str(local_audio), no_caps, self.work, model=str(model_file)
            )
        self.assertEqual(seen_cli[0][0][:3], ["whisper-cli", "-m", str(model_file)])
        self.assertIn("-ovtt", seen_cli[0][0])
        self.assertEqual(cli_track.events, [(0.0, "cli line")])

        seen_fw = []

        def fake_fw_run(cmd, timeout=ft.CMD_TIMEOUT_S):
            seen_fw.append((cmd, timeout))
            out_json = Path(cmd[6])
            out_json.write_text(
                json.dumps({"language": "ja", "events": [[1.5, "konnichiwa"]]}),
                encoding="utf-8",
            )
            return subprocess.CompletedProcess(cmd, 0)

        with patch.object(ft, "find_whisper_backend", return_value="faster_whisper"), \
                patch.object(ft, "run", side_effect=fake_fw_run):
            fw_track = ft.transcribe_with_whisper(str(local_audio), no_caps, self.work, model="base")
        self.assertEqual(seen_fw[0][0][:2], [sys.executable, "-c"])
        self.assertEqual(seen_fw[0][1], ft.WHISPER_TIMEOUT_S)
        self.assertEqual(fw_track, ft.CaptionTrack([(1.5, "konnichiwa")], "whisper", "ja", "json"))

        def fake_fw_timeout(cmd, timeout=ft.CMD_TIMEOUT_S):
            return subprocess.CompletedProcess(cmd, 124, stdout="", stderr="command timed out after 600s")

        with patch.object(ft, "find_whisper_backend", return_value="faster_whisper"), \
                patch.object(ft, "run", side_effect=fake_fw_timeout):
            with self.assertRaises(ft.WhisperTranscriptionError) as ctx_fw:
                ft.transcribe_with_whisper(str(local_audio), no_caps, self.work, model="base")
        self.assertIn("timed out", str(ctx_fw.exception))

    def test_windows_cp1252_help_and_unicode_title(self):
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        for script in ("fetch_transcript.py", "extract_frames.py", "validate_skill.py"):
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / script), "--help"],
                capture_output=True, text=True, encoding="cp1252", env=env,
            )
            self.assertEqual(proc.returncode, 0, f"{script}: {proc.stderr}")
            if script == "fetch_transcript.py":
                self.assertIn("->", proc.stdout)

        vtt = self.work / "unicode.vtt"
        vtt.write_text("WEBVTT\n\n00:00.000 --> 00:01.000\nhello\n", encoding="utf-8")
        title = "日本語 → demo"
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "fetch_transcript.py"),
             str(vtt), "--title", title, "--workdir", str(self.work)],
            capture_output=True, text=True, encoding="cp1252", env=env,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        meta = json.loads((self.work / "metadata.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["sources"][0]["title"], title)


class TestFrameRange(unittest.TestCase):
    def test_timestamp_formats(self):
        for value in ("1120", "18:40", "0:18:40"):
            self.assertEqual(ef.timestamp(value), 1120)
        for bad in ("-1", "1:60", "nan"):
            with self.assertRaises(argparse.ArgumentTypeError):
                ef.timestamp(bad)

    def test_build_frame_url(self):
        self.assertEqual(
            ef.build_frame_url("https://www.youtube.com/watch?v=abc", "abc", 65.9, False),
            "https://www.youtube.com/watch?v=abc&t=65s",
        )
        self.assertEqual(
            ef.build_frame_url("https://youtu.be/abc", "abc", 10, False),
            "https://www.youtube.com/watch?v=abc&t=10s",
        )
        self.assertEqual(
            ef.build_frame_url("https://video.fosdem.org/2026/talk.av1.webm", "talk", 125.2, False),
            "https://video.fosdem.org/2026/talk.av1.webm#t=125s",
        )
        self.assertEqual(
            ef.build_frame_url("https://vimeo.com/123456#t=5s", "123456", 42, False),
            "https://vimeo.com/123456#t=42s",
        )
        self.assertIsNone(ef.build_frame_url("./local.mp4", "local", 5, True))

    def test_extract_frames_rejects_flag_and_missing_local_file(self):
        flag_proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts/extract_frames.py"), "--", "--exec=id"],
            capture_output=True, text=True,
        )
        self.assertNotEqual(flag_proc.returncode, 0)
        self.assertIn("starts with '-'", flag_proc.stderr)

        missing_proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts/extract_frames.py"), "./no_such_video.mp4"],
            capture_output=True, text=True,
        )
        self.assertNotEqual(missing_proc.returncode, 0)
        self.assertIn("local video file not found", missing_proc.stderr)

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
                self.assertEqual(frame["url"], f"{url}#t={int(frame['t_seconds'])}s")

    @unittest.skipUnless(all(shutil.which(x) for x in ("ffmpeg", "ffprobe")),
                         "ffmpeg and ffprobe required for local video test")
    def test_local_video_range_preserves_source_and_sets_null_url(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            local_video = work / "lecture.mp4"
            colors = ("drawbox=color=blue:t=fill:enable='gte(t,2)',"
                      "drawbox=color=red:t=fill:enable='gte(t,4)'")
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "color=black:s=96x64:r=4:d=7", "-vf", colors,
                            "-c:v", "mpeg4", "-movflags", "+faststart", str(local_video)],
                           check=True, timeout=30)
            cmd = [sys.executable, str(ROOT / "scripts/extract_frames.py"), str(local_video),
                   "--workdir", temp, "--start", "0:02", "--end", "6", "--max-frames", "2"]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(local_video.is_file(), "local input video must not be deleted")
            index = json.loads(Path(json.loads(result.stdout)["index"]).read_text())
            self.assertEqual([int(round(f["t_seconds"])) for f in index], [2, 4])
            for frame, expected_channel in zip(index, [2, 0]):
                self.assertIsNone(frame["url"])
                rgb = subprocess.check_output(["ffmpeg", "-v", "error", "-i", frame["file"],
                                               "-vf", "scale=1:1", "-pix_fmt", "rgb24",
                                               "-f", "rawvideo", "-"], timeout=10)
                self.assertGreater(rgb[expected_channel], 200)

            stale_dir = work / "frames_lecture"
            stale_dir.mkdir(parents=True, exist_ok=True)
            stale_file = stale_dir / "f0099.jpg"
            stale_file.write_bytes(b"stale")
            rerun = subprocess.run(
                [sys.executable, str(ROOT / "scripts/extract_frames.py"), str(local_video),
                 "--workdir", temp, "--max-frames", "5"],
                capture_output=True, text=True, timeout=45,
            )
            self.assertEqual(rerun.returncode, 0, rerun.stderr)
            self.assertFalse(stale_file.exists(), "select_frames must clear stale f*.jpg files")
