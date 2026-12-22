#!/usr/bin/env python3
"""
fetch_transcript.py — YouTube video(s)/playlist or local subtitle file →
clean timestamped transcript for the youtube-to-skill converter.

Requires: yt-dlp on PATH for YouTube URLs/search (https://github.com/yt-dlp/yt-dlp).
Local .json3, .vtt, and .srt files work offline with no external dependencies.

Outputs (in --workdir, default unique <tempdir>/yt_skill_work.*):
  full_text.txt   — combined transcripts of all sources, with per-video headers,
                    YouTube chapter markers inlined as '## CHAPTER:' lines,
                    and [H:MM:SS] paragraph timestamps.
  metadata.json   — per-source metadata (title, channel, duration, chapters,
                    caption kind manual/auto/local, format, words) + totals.

Usage:
  python3 fetch_transcript.py URL_OR_FILE [URL_OR_FILE ...] [--lang en]
                              [--workdir DIR] [--max-videos N]
                              [--cookies-from-browser BROWSER] [--title TITLE]
                              [--check]
  python3 fetch_transcript.py --search "QUERY" [--max-results 8]
                              [--cookies-from-browser BROWSER]
      → prints search results as JSON (no transcripts fetched); pick URLs,
        then run again with them.
"""

import argparse
import html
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
SUBTITLE_SUFFIXES = (".json3", ".vtt", ".srt")
HTTP_URL_RE = re.compile(r"^https?://", re.I)
CAPTION_TAG_RE = re.compile(
    r"</?(?:c(?:\.[^>\s]+)?|v(?:\s+[^>]*)?|i|b|u|lang(?:\s+[^>]*)?|ruby|rt|font(?:\s+[^>]*)?)>"
    r"|<\d+:\d+(?::\d+)?\.\d+>",
    re.I,
)
INLINE_VTT_TS_RE = re.compile(r"<(\d+:\d+(?::\d+)?\.\d+)>")
BLOCK_SPLIT_RE = re.compile(r"(?:\r?\n[ \t]*){2,}")
VTT_LANG_RE = re.compile(r"^Language:\s*(\S+)", re.I)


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


def check_env():
    ytdlp = shutil.which("yt-dlp")
    if not ytdlp:
        print("yt-dlp : MISSING  → install with: brew install yt-dlp  (or: pipx install yt-dlp)")
        sys.exit(1)
    ver = run(["yt-dlp", "--version"]).stdout.strip()
    print(f"yt-dlp : OK ({ver}) at {ytdlp}")
    print("network: not tested — first real fetch will tell")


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
    low = msg.lower()
    if any(token in low for token in ("429", "too many requests", "sign in to confirm")):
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


def download_captions(url, info, lang, workdir, cookies_from_browser=None):
    """Try advertised tracks, preferring manual captions and exact language matches."""
    _require_http_url(url)
    failures = []
    cookie_flags = _cookie_args(cookies_from_browser)
    for key, flag, kind in (("subtitles", "--write-subs", "manual"),
                            ("automatic_captions", "--write-auto-subs", "auto")):
        tracks = [code for code in (info.get(key) or {})
                  if code == lang or code.startswith(lang + "-")]
        for code in sorted(tracks, key=lambda c: (c != lang, c)):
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
    """WebVTT → list of (start_seconds, text) caption events."""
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
    """SRT → list of (start_seconds, text) caption events."""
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
    """json3 → list of (start_seconds, text) caption events."""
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
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("urls", nargs="*", help="YouTube URLs or local subtitle files (.json3, .vtt, .srt)")
    ap.add_argument("--lang", default=None,
                    help="caption language code (default: en for YouTube; header/unspecified for local files)")
    ap.add_argument("--workdir", default=None, help="output work directory")
    ap.add_argument("--max-videos", type=int, default=25, help="playlist cap (default: 25)")
    ap.add_argument("--cookies-from-browser", default=None,
                    help="browser for yt-dlp cookie auth (e.g. chrome, firefox, safari)")
    ap.add_argument("--title", default=None,
                    help="override title when reading a local subtitle file")
    ap.add_argument("--search", default=None, metavar="QUERY",
                    help="search YouTube and print results as JSON (no transcript fetch)")
    ap.add_argument("--max-results", type=int, default=8, help="search result count (default: 8)")
    ap.add_argument("--check", action="store_true", help="verify environment and exit")
    args = ap.parse_args()

    if args.check:
        check_env()
        return
    if args.search:
        if not shutil.which("yt-dlp"):
            die("yt-dlp not found on PATH. Install: brew install yt-dlp")
        results = _call_with_cookies(
            search_videos, args.search, args.max_results, cookies=args.cookies_from_browser
        )
        print(json.dumps(results, indent=2, ensure_ascii=False))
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
            sections.append(render_video(info, paras, "local"))
            source.update(
                duration_s=duration_s,
                captions="local",
                caption_language=local_lang,
                caption_status="ok",
                words=sum(len(text.split()) for _, text in events),
            )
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
        print(f"[{i}/{len(work_items)}] {title}", file=sys.stderr)

        chapters = info.get("chapters") or []
        source = {"id": vid, "title": title, "url": info.get("webpage_url", vurl),
                  "channel": info.get("uploader"), "duration_s": info.get("duration"),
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
            source["caption_status"] = "unavailable"
            print(f"  No '{remote_lang}' caption track advertised for {title}", file=sys.stderr)
            continue
        starts = sorted(ch["start_time"] for ch in chapters)
        paras = events_to_paragraphs(track.events, starts, mark_cues=True)
        sections.append(render_video(info, paras, track.kind))
        source.update(captions=track.kind, caption_language=track.language,
                      caption_format=track.fmt, caption_status="ok",
                      words=sum(len(text.split()) for _, text in track.events))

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
