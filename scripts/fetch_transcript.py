#!/usr/bin/env python3
"""
fetch_transcript.py - YouTube video(s)/playlist or local subtitle file ->
clean timestamped transcript for the youtube-to-skill converter.

Requires: yt-dlp on PATH for YouTube URLs/search (https://github.com/yt-dlp/yt-dlp).
Local .json3, .vtt, and .srt files work offline with no external dependencies.

Outputs (in --workdir, default unique <tempdir>/yt_skill_work.*):
  full_text.txt   - combined transcripts of all sources, with per-video headers,
                    YouTube chapter markers inlined as '## CHAPTER:' lines,
                    and [H:MM:SS] paragraph timestamps.
  metadata.json   - per-source metadata (title, channel, duration, chapters,
                    caption kind manual/auto/local, format, words) + totals.

Usage:
  python3 fetch_transcript.py URL_OR_FILE [URL_OR_FILE ...] [--lang en]
                              [--workdir DIR] [--max-videos N]
                              [--cookies-from-browser BROWSER] [--title TITLE]
                              [--check]
  python3 fetch_transcript.py --search "QUERY" [--max-results 8]
                              [--cookies-from-browser BROWSER]
      -> prints search results as JSON (no transcripts fetched); pick URLs,
        then run again with them.
"""

import argparse
import hashlib
import html
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
from bisect import bisect_right
from pathlib import Path
from typing import NamedTuple

PARA_GAP_S = 4.0      # start a new paragraph after a silence gap this long
PARA_MAX_S = 45.0     # or when the running paragraph exceeds this duration
CMD_TIMEOUT_S = 120   # per-command timeout for yt-dlp calls
WHISPER_TIMEOUT_S = 600
SUBTITLE_SUFFIXES = (".json3", ".vtt", ".srt")
HTTP_URL_RE = re.compile(r"^https?://", re.I)
WHISPER_MODEL_BAD_RE = re.compile(r"[\x00-\x1f\x7f]")
RATE_LIMIT_TOKENS = ("429", "too many requests", "sign in to confirm")
AUTO_FALLBACK_TRACK_LIMIT = 3
_FASTER_WHISPER_RUNNER = (
    "import json, sys\n"
    "from pathlib import Path\n"
    "from faster_whisper import WhisperModel\n"
    "model_name, audio_path, lang, out_path = sys.argv[1:5]\n"
    "wm = WhisperModel(model_name)\n"
    "kwargs = {'language': lang} if lang else {}\n"
    "segments, info = wm.transcribe(audio_path, **kwargs)\n"
    "events = [[float(s.start), s.text.strip()] for s in segments if s.text and s.text.strip()]\n"
    "detected = getattr(info, 'language', None)\n"
    "Path(out_path).write_text(json.dumps({'language': detected, 'events': events}), encoding='utf-8')\n"
)
DESC_CHAPTER_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?"
    r"(?:\[(\d{1,2}:[0-5]\d:[0-5]\d|\d{1,3}:[0-5]\d)\]"
    r"|\((\d{1,2}:[0-5]\d:[0-5]\d|\d{1,3}:[0-5]\d)\)"
    r"|(\d{1,2}:[0-5]\d:[0-5]\d|\d{1,3}:[0-5]\d))"
    r"(?:\s*[:|\-–—]\s*|\s+)(.+?)\s*$"
)
CAPTION_TAG_RE = re.compile(
    r"</?(?:c(?:\.[^>\s]+)?|v(?:\s+[^>]*)?|i|b|u|lang(?:\s+[^>]*)?|ruby|rt|font(?:\s+[^>]*)?)>"
    r"|<\d+:\d+(?::\d+)?\.\d+>",
    re.I,
)
INLINE_VTT_TS_RE = re.compile(r"<(\d+:\d+(?::\d+)?\.\d+)>")
BLOCK_SPLIT_RE = re.compile(r"(?:\r?\n[ \t]*){2,}")
VTT_LANG_RE = re.compile(r"^Language:\s*(\S+)", re.I)


def _configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(errors="replace")
            except (OSError, ValueError):
                pass


def _is_valid_whisper_model(value: str) -> bool:
    return (
        isinstance(value, str)
        and bool(value.strip())
        and not value.startswith("-")
        and not WHISPER_MODEL_BAD_RE.search(value)
    )


def _is_rate_limit_or_auth_error(stderr: str) -> bool:
    low = (stderr or "").lower()
    return any(token in low for token in RATE_LIMIT_TOKENS)


def die(msg: str, code: int = 1):
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(code)


def fmt_ts(seconds: float) -> str:
    s = int(seconds)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def run(cmd: list, timeout: int = CMD_TIMEOUT_S) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(
            cmd, 124, stdout="", stderr=f"command timed out after {timeout}s"
        )


def find_whisper_backend():
    """Return an installed local Whisper backend name, or None."""
    if shutil.which("whisper"):
        return "whisper"
    if shutil.which("whisper-cli"):
        return "whisper-cli"
    if importlib.util.find_spec("faster_whisper") is not None:
        return "faster_whisper"
    return None


def check_env():
    ytdlp = shutil.which("yt-dlp")
    if not ytdlp:
        print("yt-dlp : MISSING  -> install with: brew install yt-dlp  (or: pipx install yt-dlp)")
        sys.exit(1)
    ver = run(["yt-dlp", "--version"]).stdout.strip()
    print(f"yt-dlp : OK ({ver}) at {ytdlp}")
    whisper = find_whisper_backend()
    if whisper:
        print(f"whisper: OK ({whisper})")
    else:
        print("whisper: not installed (optional; only needed for --whisper)")
    print("network: not tested - first real fetch will tell")


def is_http_url(value: str) -> bool:
    return bool(HTTP_URL_RE.match(value or ""))


def _require_http_url(url: str) -> str:
    if not is_http_url(url):
        raise MetadataFetchError(f"unsupported or unsafe URL: {url}")
    return url


def _call_with_cookies(fn, *args, cookies=None):
    return fn(*args, cookies) if cookies else fn(*args)


def _cookie_args(cookies_from_browser) -> list:
    return ["--cookies-from-browser", cookies_from_browser] if cookies_from_browser else []


def _format_ytdlp_error(stderr: str) -> str:
    msg = (stderr or "").strip()[-800:]
    if _is_rate_limit_or_auth_error(msg):
        msg += " (Tip: retry with --cookies-from-browser <browser> or update yt-dlp)"
    return msg


def search_videos(query: str, max_results: int, cookies_from_browser=None) -> list:
    """YouTube search via yt-dlp's ytsearch pseudo-URL; returns result dicts."""
    p = run(["yt-dlp", "--flat-playlist", "-J", "--no-warnings",
             *_cookie_args(cookies_from_browser), "--", f"ytsearch{max_results}:{query}"])
    if p.returncode != 0:
        die(f"search failed:\n{_format_ytdlp_error(p.stderr)}")
    try:
        payload = json.loads(p.stdout)
    except json.JSONDecodeError as exc:
        die(f"search returned invalid JSON: {exc}")
    entries = [e for e in (payload.get("entries") or []) if e]
    return [{
        "title": e.get("title"),
        "channel": e.get("channel") or e.get("uploader"),
        "duration": fmt_ts(e["duration"]) if e.get("duration") else None,
        "views": e.get("view_count"),
        "url": e.get("url") or f"https://www.youtube.com/watch?v={e['id']}",
    } for e in entries]


def list_videos(url: str, max_videos: int, cookies_from_browser=None) -> list:
    """Expand a URL (single video or playlist) into a list of video URLs."""
    _require_http_url(url)
    p = run(["yt-dlp", "--flat-playlist", "-J", "--no-warnings",
             *_cookie_args(cookies_from_browser), "--", url])
    if p.returncode != 0:
        raise MetadataFetchError(
            f"yt-dlp could not read {url}: {_format_ytdlp_error(p.stderr)}"
        )
    try:
        info = json.loads(p.stdout)
    except json.JSONDecodeError as exc:
        raise MetadataFetchError(f"yt-dlp returned invalid JSON for {url}: {exc}")
    if info.get("_type") == "playlist":
        entries = [e for e in info.get("entries") or [] if e]
        urls = [e.get("url") or f"https://www.youtube.com/watch?v={e['id']}" for e in entries]
        if len(urls) > max_videos:
            print(f"NOTE: playlist has {len(urls)} videos; capping at {max_videos} "
                  f"(raise with --max-videos)", file=sys.stderr)
            urls = urls[:max_videos]
        return urls
    return [url]


def get_info(url: str, cookies_from_browser=None) -> dict:
    _require_http_url(url)
    p = run(["yt-dlp", "-J", "--no-playlist", "--no-warnings",
             *_cookie_args(cookies_from_browser), "--", url])
    if p.returncode != 0:
        raise MetadataFetchError(
            f"yt-dlp could not fetch metadata for {url}: {_format_ytdlp_error(p.stderr)}"
        )
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError as exc:
        raise MetadataFetchError(f"yt-dlp returned invalid JSON for {url}: {exc}")


class CaptionTrack(NamedTuple):
    events: list
    kind: str
    language: str
    fmt: str = "json3"


class MetadataFetchError(Exception):
    pass


class CaptionDownloadError(Exception):
    pass


def chapters_from_description(description, duration=None) -> list:
    """Extract a valid contiguous chapter block from a video description."""
    blocks = []
    current = []
    current_valid = True

    def flush():
        nonlocal current, current_valid
        if current_valid and len(current) >= 2:
            blocks.append(current)
        current = []
        current_valid = True

    for line in (description or "").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        m = DESC_CHAPTER_RE.match(line)
        if not m:
            flush()
            continue
        ts_str = m.group(1) or m.group(2) or m.group(3)
        title = m.group(4).strip()
        if not title:
            flush()
            continue
        parts = [int(p) for p in ts_str.split(":")]
        start = (parts[0] * 3600 + parts[1] * 60 + parts[2]
                 if len(parts) == 3 else parts[0] * 60 + parts[1])
        if duration is not None and duration > 0 and start >= duration:
            current_valid = False
        if current and start <= current[-1]["start_time"]:
            current_valid = False
        current.append({"start_time": start, "title": title})
    flush()

    if not blocks:
        return []
    for block in blocks:
        if block[0]["start_time"] == 0:
            return block
    return blocks[0]


def resolve_chapters(info: dict) -> list:
    """Prefer yt-dlp chapter metadata; fall back to description timestamps."""
    return info.get("chapters") or chapters_from_description(
        info.get("description"), duration=info.get("duration")
    )


def parse_lang_prefs(lang_arg) -> list:
    """Parse comma-separated language preferences while preserving order."""
    prefs = []
    for part in (lang_arg or "en").split(","):
        code = part.strip()
        if code and code not in prefs:
            prefs.append(code)
    return prefs or ["en"]


def _lang_matches(keys: list, target: str) -> list:
    return sorted(
        [c for c in keys if c == target or c.startswith(target + "-")],
        key=lambda c: (c != target, c),
    )


def _matching_tracks(track_map: dict, pref: str, info: dict) -> list:
    keys = list((track_map or {}).keys())
    if not keys:
        return []
    if pref.lower() == "auto":
        orig = info.get("language")
        if isinstance(orig, str) and orig.strip():
            target = orig.strip()
            matches = _lang_matches(keys, target)
            if matches:
                return matches[:AUTO_FALLBACK_TRACK_LIMIT]
            if any(_lang_matches(list((info.get(k) or {}).keys()), target)
                   for k in ("subtitles", "automatic_captions")):
                return []
        orig_keys = sorted(c for c in keys if c.endswith("-orig"))
        if orig_keys:
            return orig_keys[:AUTO_FALLBACK_TRACK_LIMIT]
        return sorted(keys)[:AUTO_FALLBACK_TRACK_LIMIT]
    return _lang_matches(keys, pref)


class WhisperUnavailableError(Exception):
    pass


class WhisperTranscriptionError(Exception):
    pass


def transcribe_with_whisper(url, info, workdir, model="base", lang=None,
                            cookies_from_browser=None):
    """Opt-in local Whisper transcription fallback for captionless videos."""
    backend = find_whisper_backend()
    if backend is None:
        raise WhisperUnavailableError(
            "no local Whisper backend found. Install one of: "
            "pipx install openai-whisper, pip install faster-whisper, or brew install whisper-cpp"
        )
    if not _is_valid_whisper_model(model):
        raise WhisperTranscriptionError(f"invalid whisper model: {model}")
    if backend == "whisper-cli" and not Path(model).is_file():
        raise WhisperTranscriptionError(
            f"whisper-cli requires a local ggml model file path, not '{model}' "
            "(pass --whisper-model /path/to/ggml-base.bin)"
        )
    if is_http_url(url):
        _require_http_url(url)
    prefs = parse_lang_prefs(lang) if lang else []
    explicit_lang = prefs[0] if len(prefs) == 1 and prefs[0].lower() != "auto" else None
    chapters = info.get("chapters") or []
    chapter_starts = sorted(ch["start_time"] for ch in chapters)
    detected_from_backend = None
    caption_fmt = "vtt"

    with tempfile.TemporaryDirectory(dir=workdir) as tmpdir:
        tmp = Path(tmpdir)
        if is_http_url(url):
            dl = run(
                ["yt-dlp", "-f", "ba/b", "--no-playlist", "--no-warnings",
                 *_cookie_args(cookies_from_browser),
                 "-o", str(tmp / "audio.%(ext)s"), "--", url],
                timeout=WHISPER_TIMEOUT_S,
            )
            if dl.returncode != 0:
                raise WhisperTranscriptionError(
                    f"audio download failed: {_format_ytdlp_error(dl.stderr)}"
                )
            audio_candidates = sorted(tmp.glob("audio.*"))
            if not audio_candidates:
                raise WhisperTranscriptionError("yt-dlp did not write an audio file")
            audio_path = audio_candidates[0]
        else:
            audio_path = Path(url)
            if not audio_path.is_file():
                raise WhisperTranscriptionError(f"local media file not found: {audio_path}")

        if backend == "whisper":
            cmd = ["whisper", str(audio_path), "--model", model,
                   "--output_format", "vtt", "--output_dir", str(tmp)]
            if explicit_lang:
                cmd.extend(["--language", explicit_lang])
            res = run(cmd, timeout=WHISPER_TIMEOUT_S)
            if res.returncode != 0:
                raise WhisperTranscriptionError(
                    f"whisper failed: {res.stderr.strip()[-600:]}"
                )
            vtts = sorted(tmp.glob("*.vtt"))
            if not vtts:
                raise WhisperTranscriptionError("whisper produced no VTT file")
            events = parse_vtt(vtts[0], chapter_starts)
            detected_from_backend = extract_vtt_language(vtts[0])
        elif backend == "whisper-cli":
            out_prefix = tmp / "transcript"
            cmd = ["whisper-cli", "-m", model, "-f", str(audio_path),
                   "-ovtt", "-of", str(out_prefix)]
            if explicit_lang:
                cmd.extend(["-l", explicit_lang])
            res = run(cmd, timeout=WHISPER_TIMEOUT_S)
            if res.returncode != 0:
                raise WhisperTranscriptionError(
                    f"whisper-cli failed: {res.stderr.strip()[-600:]}"
                )
            vtt_path = tmp / "transcript.vtt"
            if not vtt_path.is_file():
                raise WhisperTranscriptionError("whisper-cli produced no transcript.vtt")
            events = parse_vtt(vtt_path, chapter_starts)
            detected_from_backend = extract_vtt_language(vtt_path)
        else:
            out_json = tmp / "faster_whisper.json"
            cmd = [sys.executable, "-c", _FASTER_WHISPER_RUNNER, model,
                   str(audio_path), explicit_lang or "", str(out_json)]
            res = run(cmd, timeout=WHISPER_TIMEOUT_S)
            if res.returncode != 0:
                raise WhisperTranscriptionError(
                    f"faster-whisper failed: {(res.stderr or '').strip()[-600:]}"
                )
            if not out_json.is_file():
                raise WhisperTranscriptionError("faster-whisper produced no output")
            try:
                payload = json.loads(out_json.read_text(encoding="utf-8"))
                raw_events = payload.get("events") or []
                events = [(float(start), str(text).strip())
                          for start, text in raw_events if str(text).strip()]
                detected_from_backend = payload.get("language") or None
                caption_fmt = "json"
            except (OSError, ValueError, TypeError, AttributeError) as exc:
                raise WhisperTranscriptionError(f"faster-whisper failed: {exc}")

    if not events:
        raise WhisperTranscriptionError("whisper produced an empty transcript")
    detected_lang = explicit_lang or detected_from_backend or info.get("language") or "unknown"
    return CaptionTrack(events, "whisper", detected_lang, caption_fmt)


def _cache_path(workdir: Path, key: str) -> Path:
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
    return workdir / "cache" / f"{digest}.json"


def _load_cache(path: Path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        source = data.get("source")
        section = data.get("section")
        if (isinstance(source, dict) and source.get("caption_status") == "ok"
                and isinstance(section, str)):
            return source, section
    except (OSError, ValueError, KeyError, AttributeError):
        return None
    return None


def _cache_item_identity(item_kind: str, target):
    if item_kind != "local":
        return str(target)
    resolved = target.resolve()
    try:
        st = resolved.stat()
        return [str(resolved), st.st_size, st.st_mtime_ns]
    except OSError:
        return [str(resolved), None, None]


def _save_cache(path: Path, source: dict, section: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    tmp_path = Path(tmp_name)
    replaced = False
    try:
        with open(fd, "w", encoding="utf-8") as fh:
            json.dump({"source": source, "section": section}, fh, ensure_ascii=False)
        tmp_path.replace(path)
        replaced = True
    except OSError:
        return
    finally:
        if not replaced:
            tmp_path.unlink(missing_ok=True)


def download_captions(url, info, lang, workdir, cookies_from_browser=None):
    """Try advertised tracks across language preferences (manual before auto)."""
    _require_http_url(url)
    failures = []
    attempted = set()
    cookie_flags = _cookie_args(cookies_from_browser)
    for pref in parse_lang_prefs(lang):
        for key, flag, kind in (("subtitles", "--write-subs", "manual"),
                                ("automatic_captions", "--write-auto-subs", "auto")):
            tracks = _matching_tracks(info.get(key) or {}, pref, info)
            for code in tracks:
                if (kind, code) in attempted:
                    continue
                attempted.add((kind, code))
                with tempfile.TemporaryDirectory(dir=workdir) as attempt:
                    dest = Path(attempt)
                    other_off = "--no-write-auto-subs" if kind == "manual" else "--no-write-subs"
                    result = run(["yt-dlp", "--skip-download", "--no-playlist", other_off, flag,
                                  *cookie_flags, "--sub-langs", re.escape(code),
                                  "--sub-format", "json3/vtt/srt",
                                  "-o", str(dest / "%(id)s.%(ext)s"), "--", url])
                    path = None
                    ext = None
                    if result.returncode == 0:
                        for candidate in ("json3", "vtt", "srt"):
                            exact = dest / f"{info['id']}.{code}.{candidate}"
                            if exact.is_file():
                                path, ext = exact, candidate
                                break
                            matches = sorted(dest.glob(f"*.{candidate}"))
                            if matches:
                                path, ext = matches[0], candidate
                                break
                    if path is not None:
                        try:
                            chapters = info.get("chapters") or []
                            events = parse_subtitle_file(
                                path, sorted(ch["start_time"] for ch in chapters)
                            )
                            if not events:
                                raise ValueError("empty transcript")
                        except (ValueError, TypeError, KeyError, AttributeError,
                                OSError, UnicodeDecodeError) as exc:
                            failures.append(f"{kind}/{code}: invalid captions ({exc})")
                            continue
                        path.replace(workdir / path.name)
                        return CaptionTrack(events, kind, code, ext)
                    err_detail = _format_ytdlp_error(result.stderr)
                    suffix = f" ({err_detail})" if err_detail else ""
                    failures.append(
                        f"{kind}/{code}: download returned {result.returncode}, "
                        f"no usable subtitle file{suffix}"
                    )
                    if _is_rate_limit_or_auth_error(result.stderr):
                        raise CaptionDownloadError("; ".join(failures))
    if failures:
        raise CaptionDownloadError("; ".join(failures))
    return None


def parse_ts(value: str) -> float:
    """Parse MM:SS.mmm, HH:MM:SS.mmm, or HH:MM:SS,mmm into seconds."""
    norm = value.strip().replace(",", ".")
    parts = norm.split(":")
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    raise ValueError(f"invalid timestamp: {value}")


def _clean_caption_text(raw: str) -> str:
    text = CAPTION_TAG_RE.sub("", raw)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def extract_vtt_language(path: Path):
    """Read an optional WebVTT header 'Language:' value."""
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None
    first_block = BLOCK_SPLIT_RE.split(raw.strip(), maxsplit=1)[0]
    for line in first_block.splitlines():
        m = VTT_LANG_RE.match(line.strip())
        if m:
            return m.group(1)
    return None


def _read_subtitle_blocks(path: Path, timing_re, skip_vtt_headers: bool = False) -> list:
    raw = path.read_text(encoding="utf-8-sig")
    raw_cues = []
    for block in BLOCK_SPLIT_RE.split(raw.strip()):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        if skip_vtt_headers:
            head = lines[0].upper()
            if (head.startswith("WEBVTT") or head.startswith("NOTE")
                    or head.startswith("STYLE") or head.startswith("REGION")):
                continue
        m = timing_re.match(lines[0])
        text_idx = 1
        if not m and len(lines) > 1:
            m = timing_re.match(lines[1])
            text_idx = 2
        if not m:
            continue
        raw_cues.append((parse_ts(m.group(1)), lines[text_idx:]))
    return raw_cues


def _dedupe_rolling_lines(raw_cues: list) -> list:
    """Collapse rolling auto-caption overlap while keeping raw lines for new content."""
    kept = []
    prev_cleaned = []
    for start_s, lines in raw_cues:
        pairs = [(ln, _clean_caption_text(ln)) for ln in lines]
        pairs = [(raw_ln, clean_ln) for raw_ln, clean_ln in pairs if clean_ln]
        if not pairs:
            continue
        cleaned = [clean_ln for _, clean_ln in pairs]
        overlap = 0
        max_ov = min(len(prev_cleaned), len(cleaned))
        for k in range(max_ov, 0, -1):
            if prev_cleaned[-k:] == cleaned[:k]:
                overlap = k
                break
        prev_cleaned = cleaned
        new_raw = [raw_ln for raw_ln, _ in pairs[overlap:]]
        if new_raw:
            kept.append((start_s, new_raw))
    return kept


def _dedupe_rolling_cues(raw_cues: list) -> list:
    """Collapse rolling auto-caption overlap while keeping each new line's start time."""
    events = []
    last_text = None
    for start_s, new_raw in _dedupe_rolling_lines(raw_cues):
        text = " ".join(_clean_caption_text(ln) for ln in new_raw).strip()
        if text and text != last_text:
            events.append((start_s, text))
            last_text = text
    return events


def parse_vtt(path: Path, chapter_starts=()) -> list:
    """WebVTT -> list of (start_seconds, text) caption events."""
    timing_re = re.compile(
        r"(\d+:\d+(?::\d+)?\.\d+)\s*-->\s*(\d+:\d+(?::\d+)?\.\d+)"
    )
    raw_cues = _read_subtitle_blocks(path, timing_re, skip_vtt_headers=True)
    if not chapter_starts:
        return _dedupe_rolling_cues(raw_cues)

    events = []
    last_text = None
    for start_s, new_raw in _dedupe_rolling_lines(raw_cues):
        joined = " ".join(new_raw)
        if not INLINE_VTT_TS_RE.search(joined):
            text = _clean_caption_text(joined)
            if text and text != last_text:
                events.append((start_s, text))
                last_text = text
            continue
        parts = INLINE_VTT_TS_RE.split(joined)
        segments = [(start_s, parts[0])]
        for idx in range(1, len(parts), 2):
            segments.append((parse_ts(parts[idx]), parts[idx + 1]))
        groups = []
        previous_chapter = None
        for seg_ts, seg_text in segments:
            cleaned = _clean_caption_text(seg_text)
            if not cleaned:
                continue
            chapter = bisect_right(chapter_starts, seg_ts)
            if chapter != previous_chapter:
                groups.append((seg_ts, []))
                previous_chapter = chapter
            groups[-1][1].append(cleaned)
        for group_start, group_parts in groups:
            text = " ".join(group_parts).strip()
            if text and text != last_text:
                events.append((group_start, text))
                last_text = text
    return events


def parse_srt(path: Path, chapter_starts=()) -> list:
    """SRT -> list of (start_seconds, text) caption events."""
    timing_re = re.compile(
        r"(\d+:\d+:\d+[,.]\d+)\s*-->\s*(\d+:\d+:\d+[,.]\d+)"
    )
    raw_cues = _read_subtitle_blocks(path, timing_re, skip_vtt_headers=False)
    return _dedupe_rolling_cues(raw_cues)


def parse_subtitle_file(path: Path, chapter_starts=()) -> list:
    """Dispatch subtitle parsing by file extension (.json3, .vtt, .srt)."""
    suffix = path.suffix.lower()
    if suffix == ".json3":
        return parse_json3(path, chapter_starts)
    if suffix == ".vtt":
        return parse_vtt(path, chapter_starts)
    if suffix == ".srt":
        return parse_srt(path, chapter_starts)
    raise ValueError(f"unsupported subtitle format: {path.suffix}")


def parse_json3(path: Path, chapter_starts=()) -> list:
    """json3 -> list of (start_seconds, text) caption events."""
    data = json.loads(path.read_text(encoding="utf-8"))
    events = []
    for ev in data.get("events", []):
        segs = ev.get("segs")
        if not segs or "tStartMs" not in ev:
            continue
        base = ev["tStartMs"] / 1000.0
        timestamp = base
        groups = []
        previous_chapter = None
        for segment in segs:
            if "tOffsetMs" in segment:
                timestamp = base + segment["tOffsetMs"] / 1000.0
            chapter = bisect_right(chapter_starts, timestamp)
            if chapter != previous_chapter:
                groups.append((timestamp, []))
                previous_chapter = chapter
            groups[-1][1].append(segment.get("utf8", ""))
        for start, parts in groups:
            text = re.sub(r"\s+", " ", "".join(parts)).strip()
            if text:
                events.append((start, text))
    return events


def events_to_paragraphs(events: list, chapter_starts=(), mark_cues=False) -> list:
    """Group caption events into (start_ts, paragraph_text) chunks."""
    paras = []
    cur_start, cur_parts, last_t = None, [], None
    last_chapter = None
    for t, text in events:
        chapter = bisect_right(chapter_starts, t)
        if cur_start is None:
            cur_start, cur_parts = t, [text]
        elif chapter != last_chapter or (t - last_t) > PARA_GAP_S or (t - cur_start) > PARA_MAX_S:
            paras.append((cur_start, " ".join(cur_parts)))
            cur_start, cur_parts = t, [text]
        else:
            cur_parts.append(f"[{fmt_ts(t)}] {text}" if mark_cues else text)
        last_t = t
        last_chapter = chapter
    if cur_parts:
        paras.append((cur_start, " ".join(cur_parts)))
    return paras


def render_video(info: dict, paras: list, kind: str) -> str:
    """One video's section of full_text.txt, with chapter markers inlined."""
    title = info.get("title", "Untitled")
    chapters = info.get("chapters") or []
    lines = [
        "=" * 78,
        f"=== VIDEO: {title}",
        f"=== Channel: {info.get('uploader') or info.get('channel', '?')}"
        f" | Duration: {fmt_ts(info.get('duration') or 0)}"
        f" | Captions: {kind}",
        f"=== URL: {info.get('webpage_url', '')}",
        "=" * 78,
        "",
    ]
    if chapters:
        lines.append("--- YouTube chapter map ---")
        for ch in chapters:
            lines.append(f"  [{fmt_ts(ch['start_time'])}] {ch.get('title', '')}")
        lines.append("")

    ch_iter = iter(chapters)
    next_ch = next(ch_iter, None)
    for start, text in paras:
        while next_ch and start >= next_ch["start_time"]:
            lines.append("")
            lines.append(f"## CHAPTER: {next_ch.get('title', '')} [{fmt_ts(next_ch['start_time'])}]")
            lines.append("")
            next_ch = next(ch_iter, None)
        lines.append(f"[{fmt_ts(start)}] {text}")
    while next_ch:
        lines.extend(["", f"## CHAPTER: {next_ch.get('title', '')} [{fmt_ts(next_ch['start_time'])}]"])
        next_ch = next(ch_iter, None)
    lines.append("")
    return "\n".join(lines)


def main():
    _configure_stdio()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("urls", nargs="*", help="YouTube URLs or local subtitle files (.json3, .vtt, .srt)")
    ap.add_argument("--lang", default=None,
                    help="caption language code(s), comma-separated or 'auto' (default: en for YouTube; header/unspecified for local files)")
    ap.add_argument("--workdir", default=None, help="output work directory")
    ap.add_argument("--max-videos", type=int, default=25, help="playlist cap (default: 25)")
    ap.add_argument("--min-duration", type=int, default=0,
                    help="skip remote videos shorter than N seconds (e.g. 60 to skip Shorts)")
    ap.add_argument("--resume", action="store_true",
                    help="reuse cached per-source results in --workdir when retrying a playlist")
    ap.add_argument("--whisper", action="store_true",
                    help="opt-in local Whisper fallback when no caption track exists")
    ap.add_argument("--whisper-model", default="base",
                    help="Whisper model name or local ggml model path (default: base)")
    ap.add_argument("--cookies-from-browser", default=None,
                    help="browser for yt-dlp cookie auth (e.g. chrome, firefox, safari)")
    ap.add_argument("--title", default=None,
                    help="override title when reading a local subtitle file")
    ap.add_argument("--search", default=None, metavar="QUERY",
                    help="search YouTube and print results as JSON (no transcript fetch)")
    ap.add_argument("--max-results", type=int, default=8, help="search result count (default: 8)")
    ap.add_argument("--check", action="store_true", help="verify environment and exit")
    args = ap.parse_args()

    if args.min_duration < 0:
        ap.error("--min-duration must be >= 0")
    if args.resume and not args.workdir:
        ap.error("--resume requires --workdir")
    if not _is_valid_whisper_model(args.whisper_model):
        ap.error("invalid --whisper-model value")

    if args.check:
        check_env()
        return
    if args.search:
        if not shutil.which("yt-dlp"):
            die("yt-dlp not found on PATH. Install: brew install yt-dlp")
        results = _call_with_cookies(
            search_videos, args.search, args.max_results, cookies=args.cookies_from_browser
        )
        print(json.dumps(results, indent=2))
        return
    if not args.urls:
        ap.error("at least one URL or subtitle file is required (or use --search / --check)")

    remote_lang = args.lang or "en"
    items = [("remote", u) if is_http_url(u) else ("local", Path(u)) for u in args.urls]
    has_remote = any(kind == "remote" for kind, _ in items)
    if has_remote and not shutil.which("yt-dlp"):
        die("yt-dlp not found on PATH. Install: brew install yt-dlp")

    workdir = Path(args.workdir) if args.workdir else Path(tempfile.mkdtemp(prefix="yt_skill_work."))
    workdir.mkdir(parents=True, exist_ok=True)

    sections, sources, work_items = [], [], []
    for idx, (kind, target) in enumerate(items, 1):
        if kind == "local":
            work_items.append(("local", target))
            continue
        try:
            expanded = _call_with_cookies(
                list_videos, target, args.max_videos, cookies=args.cookies_from_browser
            )
        except MetadataFetchError as exc:
            sources.append({
                "id": f"u{idx}",
                "title": None,
                "url": target,
                "channel": None,
                "duration_s": None,
                "captions": None,
                "caption_language": None,
                "caption_status": "metadata_failed",
                "caption_error": str(exc),
                "words": 0,
                "chapters": [],
            })
            print(f"[expand {idx}/{len(items)}] SKIPPED ({target}): {exc}", file=sys.stderr)
            continue
        for u in expanded:
            work_items.append(("remote", u))
    print(f"Videos to process: {len(work_items)}", file=sys.stderr)

    for i, (item_kind, target) in enumerate(work_items, 1):
        cache_key = json.dumps([
            item_kind,
            _cache_item_identity(item_kind, target),
            remote_lang if item_kind == "remote" else (args.lang or ""),
            bool(args.whisper),
            args.whisper_model if args.whisper else "",
            (args.lang or "") if args.whisper else "",
            args.min_duration,
            args.title or "",
        ])
        cache_file = _cache_path(workdir, cache_key)
        if args.resume:
            cached = _load_cache(cache_file)
            if cached is not None:
                c_source, c_section = cached
                sources.append(c_source)
                sections.append(c_section)
                print(f"[{i}/{len(work_items)}] CACHED: {c_source.get('title') or target}",
                      file=sys.stderr)
                continue

        if item_kind == "local":
            local_path = target
            title = args.title or local_path.stem
            print(f"[{i}/{len(work_items)}] {title} (local)", file=sys.stderr)
            source = {
                "id": local_path.stem,
                "title": title,
                "url": str(local_path.resolve()),
                "channel": "local",
                "duration_s": None,
                "captions": None,
                "caption_language": None,
                "caption_format": local_path.suffix.lstrip(".").lower() or None,
                "words": 0,
                "chapters": [],
            }
            sources.append(source)
            if not local_path.is_file():
                msg = f"local file not found: {local_path}"
                source.update(caption_status="parse_failed", caption_error=msg)
                print(f"  WARNING: {msg}", file=sys.stderr)
                continue
            try:
                events = parse_subtitle_file(local_path)
                if not events:
                    raise ValueError("empty transcript")
            except (ValueError, OSError, UnicodeDecodeError) as exc:
                source.update(caption_status="parse_failed", caption_error=str(exc))
                print(f"  WARNING: {exc}", file=sys.stderr)
                continue
            local_lang = args.lang or (
                extract_vtt_language(local_path) if local_path.suffix.lower() == ".vtt" else None
            )
            duration_s = int(events[-1][0])
            info = {
                "id": local_path.stem,
                "title": title,
                "uploader": "local",
                "duration": duration_s,
                "webpage_url": str(local_path.resolve()),
                "chapters": [],
            }
            paras = events_to_paragraphs(events, mark_cues=True)
            section = render_video(info, paras, "local")
            sections.append(section)
            source.update(
                duration_s=duration_s,
                captions="local",
                caption_language=local_lang,
                caption_status="ok",
                words=sum(len(text.split()) for _, text in events),
            )
            if args.workdir:
                _save_cache(cache_file, source, section)
            continue

        vurl = target
        try:
            info = _call_with_cookies(get_info, vurl, cookies=args.cookies_from_browser)
        except MetadataFetchError as exc:
            sources.append({
                "id": f"v{i}",
                "title": None,
                "url": vurl,
                "channel": None,
                "duration_s": None,
                "captions": None,
                "caption_language": None,
                "caption_status": "metadata_failed",
                "caption_error": str(exc),
                "words": 0,
                "chapters": [],
            })
            print(f"[{i}/{len(work_items)}] SKIPPED ({vurl}): {exc}", file=sys.stderr)
            continue
        vid, title = info.get("id", f"v{i}"), info.get("title", "Untitled")
        duration = info.get("duration")
        if args.min_duration > 0 and duration is not None and duration < args.min_duration:
            sources.append({
                "id": vid,
                "title": title,
                "url": info.get("webpage_url", vurl),
                "channel": info.get("uploader"),
                "duration_s": duration,
                "captions": None,
                "caption_language": None,
                "caption_status": "skipped_short",
                "caption_error": f"duration {duration}s < --min-duration {args.min_duration}s",
                "words": 0,
                "chapters": [],
            })
            print(f"[{i}/{len(work_items)}] SKIPPED (short {duration}s): {title}", file=sys.stderr)
            continue

        print(f"[{i}/{len(work_items)}] {title}", file=sys.stderr)
        chapters = resolve_chapters(info)
        if chapters and not info.get("chapters"):
            info = dict(info, chapters=chapters)
        source = {"id": vid, "title": title, "url": info.get("webpage_url", vurl),
                  "channel": info.get("uploader"), "duration_s": duration,
                  "captions": None, "caption_language": None, "words": 0,
                  "chapters": [c.get("title") for c in chapters]}
        sources.append(source)
        try:
            track = _call_with_cookies(
                download_captions, vurl, info, remote_lang, workdir,
                cookies=args.cookies_from_browser,
            )
        except CaptionDownloadError as exc:
            source.update(caption_status="download_failed", caption_error=str(exc))
            print(f"  WARNING: {exc}", file=sys.stderr)
            continue
        if track is None:
            if args.whisper:
                try:
                    track = transcribe_with_whisper(
                        vurl, info, workdir, model=args.whisper_model,
                        lang=args.lang, cookies_from_browser=args.cookies_from_browser,
                    )
                except (WhisperUnavailableError, WhisperTranscriptionError) as exc:
                    source.update(caption_status="whisper_failed", caption_error=str(exc))
                    print(f"  WARNING: {exc}", file=sys.stderr)
                    continue
                source["whisper_model"] = args.whisper_model
            else:
                source["caption_status"] = "unavailable"
                print(f"  No '{remote_lang}' caption track advertised for {title}", file=sys.stderr)
                continue
        starts = sorted(ch["start_time"] for ch in chapters)
        paras = events_to_paragraphs(track.events, starts, mark_cues=True)
        section = render_video(info, paras, track.kind)
        sections.append(section)
        source.update(captions=track.kind, caption_language=track.language,
                      caption_format=track.fmt, caption_status="ok",
                      words=sum(len(text.split()) for _, text in track.events))
        if args.workdir:
            _save_cache(cache_file, source, section)

    full_text = workdir / "full_text.txt"
    full_text.write_text("\n".join(sections), encoding="utf-8")

    total_words = sum(s["words"] for s in sources)
    skipped_sources = sum(1 for s in sources if s.get("caption_status") != "ok")
    meta = {
        "total_sources": len(sources),
        "skipped_sources": skipped_sources,
        "total_words": total_words,
        "estimated_tokens": int(total_words * 1.35),
        "total_duration_s": sum(s.get("duration_s") or 0 for s in sources),
        "lang": remote_lang,
        "sources": sources,
        "full_text_path": str(full_text),
    }
    (workdir / "metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False),
                                           encoding="utf-8")
    if not sections:
        die(f"no transcripts fetched; per-video results: {workdir / 'metadata.json'}")

    print(json.dumps({"workdir": str(workdir), "videos": len(sources),
                      "skipped": skipped_sources, "words": total_words,
                      "estimated_tokens": meta["estimated_tokens"]}))


if __name__ == "__main__":
    main()
