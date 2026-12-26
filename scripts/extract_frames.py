#!/usr/bin/env python3
"""
extract_frames.py - extract slide-change keyframes from a YouTube video or
local video file for the youtube-to-skill visual pass.

Requires ffmpeg and ffprobe on PATH, plus yt-dlp for remote URLs.

The agent later Reads these frames as images and transcribes slides, on-screen
code, tables, and diagrams into the generated chapter files.

Outputs (in --workdir/frames_<video_id>/):
  f0001.jpg, f0002.jpg, ...   - one frame per detected scene change
  frames.json                 - [{file, t_seconds, ts, url}] mapping frames to timestamps

Usage:
  python3 extract_frames.py URL_OR_FILE [--workdir DIR] [--height 720]
                            [--start M:SS] [--end M:SS] [--scene 0.30]
                            [--max-frames 60] [--cookies-from-browser BROWSER]
                            [--keep-video] [--check]
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlencode, urlparse

PROBE_TIMEOUT_S = 60
DOWNLOAD_TIMEOUT_S = 600
FFMPEG_TIMEOUT_S = 600
HTTP_URL_RE = re.compile(r"^https?://", re.I)
YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be",
    "music.youtube.com",
}


def build_frame_url(source_url: str, vid_id: str, t_seconds: float, is_local: bool) -> str | None:
    if is_local:
        return None
    host = (urlparse(source_url).hostname or "").lower()
    if host in YOUTUBE_HOSTS:
        query = urlencode({"v": vid_id, "t": f"{int(t_seconds)}s"})
        return f"https://www.youtube.com/watch?{query}"
    base = source_url.split("#", 1)[0]
    return f"{base}#t={int(t_seconds)}s"


def _configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(errors="replace")
            except (OSError, ValueError):
                pass


def die(msg: str, code: int = 1):
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(code)


def is_http_url(value: str) -> bool:
    return bool(HTTP_URL_RE.match(value or ""))


def _run_cmd(cmd: list[str], timeout: int) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(
            cmd, 124, stdout="", stderr=f"command timed out after {timeout}s"
        )


def fmt_ts(seconds: float) -> str:
    s = int(seconds)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def timestamp(value: str) -> int:
    if not re.fullmatch(r"\d+(?::[0-5]\d){0,2}", value):
        raise argparse.ArgumentTypeError("use whole seconds, M:SS, or H:MM:SS")
    seconds = 0
    for part in value.split(":"):
        seconds = seconds * 60 + int(part)
    return seconds


def check_env():
    ok = True
    for tool, hint in (("yt-dlp", "brew install yt-dlp"), ("ffmpeg", "brew install ffmpeg"),
                       ("ffprobe", "brew install ffmpeg")):
        path = shutil.which(tool)
        if path:
            print(f"{tool} : OK at {path}")
        else:
            print(f"{tool} : MISSING -> install with: {hint}")
            ok = False
    sys.exit(0 if ok else 1)


def get_expected_duration(url: str, cookies_from_browser: str | None = None) -> float | None:
    """Ask yt-dlp for the video's reported duration (seconds) without downloading."""
    cookie_args = ["--cookies-from-browser", cookies_from_browser] if cookies_from_browser else []
    p = _run_cmd(
        ["yt-dlp", "--no-playlist", "--no-warnings", *cookie_args,
         "--print", "%(duration)s", "--", url],
        PROBE_TIMEOUT_S,
    )
    if p.returncode != 0:
        return None
    try:
        return float(p.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return None


def probe_duration(video: Path) -> float | None:
    """Read the actual duration (seconds) of a downloaded file via ffprobe."""
    p = _run_cmd(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(video)],
        PROBE_TIMEOUT_S,
    )
    try:
        return float(p.stdout.strip())
    except ValueError:
        return None


def download_video(url: str, height: int, workdir: Path, start=0, end=None,
                   cookies_from_browser: str | None = None) -> Path:
    """Download video-only stream capped at `height` (no audio needed for frames).

    Verifies the download against yt-dlp's own reported duration and retries once
    on a truncated/corrupt result - long-lecture downloads over a real network
    intermittently truncate, which silently produces garbage/wrong-looking frames
    downstream if left unchecked (observed in production: a 66min video yielding
    6 frames of unrelated content).
    """
    if not is_http_url(url):
        die(f"unsupported or unsafe URL: {url}")
    cookie_args = ["--cookies-from-browser", cookies_from_browser] if cookies_from_browser else []
    expected = get_expected_duration(url, cookies_from_browser)
    section = []
    if start or end is not None:
        if expected is not None and start >= expected:
            die("requested range starts beyond the video")
        section = ["--download-sections", f"*{start}-{end if end is not None else 'inf'}",
                   "--force-keyframes-at-cuts"]
        if expected is not None:
            expected = min(end, expected) - start if end is not None else expected - start
    fmt = f"bv*[height<={height}]/b[height<={height}]/bv*/b"
    out_tpl = str(workdir / "video_%(id)s.%(ext)s")

    for attempt in (1, 2):
        p = _run_cmd(
            ["yt-dlp", "-f", fmt, "--no-playlist", "--no-warnings", *cookie_args, *section,
             "--retries", "5", "--fragment-retries", "5",
             "-o", out_tpl, "--print", "after_move:filepath", "--no-simulate", "--", url],
            DOWNLOAD_TIMEOUT_S,
        )
        if p.returncode != 0:
            if attempt == 1:
                continue
            die(f"video download failed:\n{p.stderr.strip()[-800:]}")
        path = Path(p.stdout.strip().splitlines()[-1])
        if not path.exists():
            if attempt == 1:
                continue
            die(f"yt-dlp reported {path} but it does not exist")

        actual = probe_duration(path)
        if expected and actual and actual < 0.8 * expected:
            print(f"WARNING: downloaded duration {actual:.0f}s is far short of expected "
                  f"{expected:.0f}s (attempt {attempt}) - likely a truncated download.",
                  file=sys.stderr)
            if attempt == 1:
                path.unlink(missing_ok=True)
                continue
            die(f"download truncated after retry: got {actual:.0f}s, expected ~{expected:.0f}s. "
                f"Re-run, or investigate network/yt-dlp - do NOT trust frames extracted from this file.")
        return path

    die("download failed after retry")


def select_frames(video: Path, frames_dir: Path, selector: str,
                  input_args: list[str] | None = None,
                  normalize_pts: bool = False) -> list:
    """Pair every selected image with its decoded presentation timestamp."""
    frames_dir.mkdir(parents=True, exist_ok=True)
    for stale in frames_dir.glob("f*.jpg"):
        stale.unlink()
    vf_prefix = "setpts=PTS-STARTPTS," if normalize_pts else ""
    p = _run_cmd(
        ["ffmpeg", "-hide_banner", "-nostdin", *(input_args or []), "-i", str(video),
         "-vf", f"{vf_prefix}select='{selector}',showinfo",
         "-fps_mode", "vfr", "-q:v", "3", str(frames_dir / "f%04d.jpg")],
        FFMPEG_TIMEOUT_S,
    )
    if p.returncode != 0:
        die(f"ffmpeg failed:\n{p.stderr.strip()[-800:]}")
    times = [float(m) for m in re.findall(r"\bpts_time:\s*([^\s]+)", p.stderr)]
    files = sorted(frames_dir.glob("f*.jpg"))
    if len(times) != len(files):
        die(f"ffmpeg wrote {len(files)} frames but showinfo reported {len(times)} timestamps - "
            f"frame-to-timestamp alignment cannot be trusted, so slide citations would be wrong. "
            f"Try a different --scene value, or report this with the video URL.")
    return list(zip(files, times))


def uniform_sample(video: Path, frames_dir: Path, duration: float, count: int,
                   input_args: list[str] | None = None,
                   normalize_pts: bool = False) -> list:
    """Select the first available frame in each time bucket, keeping its actual PTS."""
    interval = duration / count
    selector = (f"lt(t,{duration})*(isnan(prev_selected_t)"
                f"+gt(floor(t/{interval}),floor(prev_selected_t/{interval})))")
    return select_frames(video, frames_dir, selector, input_args=input_args,
                         normalize_pts=normalize_pts)


def subsample(frames: list, max_frames: int) -> list:
    """Evenly subsample to max_frames, always keeping first and last; delete the rest."""
    if len(frames) <= max_frames:
        return frames
    n = len(frames)
    keep_idx = ([0] if max_frames == 1 else
                sorted({round(i * (n - 1) / (max_frames - 1)) for i in range(max_frames)}))
    keep = [frames[i] for i in keep_idx]
    kept_files = {f for f, _ in keep}
    for f, _ in frames:
        if f not in kept_files:
            f.unlink(missing_ok=True)
    return keep


def main():
    _configure_stdio()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("url", nargs="?", help="YouTube video URL or local video file path")
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--height", type=int, default=720,
                    help="max video height; 720 keeps on-screen code legible (default: 720)")
    ap.add_argument("--scene", type=float, default=0.30,
                    help="whole-video scene-change threshold (default: 0.30)")
    ap.add_argument("--max-frames", type=int, help="frame cap (default: 6 for a range, 60 otherwise)")
    ap.add_argument("--start", type=timestamp, help="first source time, in seconds, M:SS or H:MM:SS")
    ap.add_argument("--end", type=timestamp, help="exclusive end time in the same formats")
    ap.add_argument("--cookies-from-browser", default=None,
                    help="browser for yt-dlp cookie auth (e.g. chrome, firefox, safari)")
    ap.add_argument("--keep-video", action="store_true",
                    help="keep the downloaded video file after extraction")
    ap.add_argument("--check", action="store_true", help="verify environment and exit")
    args = ap.parse_args()

    if args.check:
        check_env()
    if not args.url:
        ap.error("a video URL or local file path is required (or use --check)")
    ranged = args.start is not None or args.end is not None
    start = args.start or 0
    if args.end is not None and args.end <= start:
        ap.error("--end must be later than --start")
    if args.max_frames is None:
        args.max_frames = 6 if ranged else 60
    if args.max_frames < 1:
        ap.error("--max-frames must be at least 1")

    if args.url.startswith("-"):
        die(f"invalid video path or URL (starts with '-'): {args.url}")
    is_local = not is_http_url(args.url)
    local_path = Path(args.url)
    if is_local and not local_path.is_file():
        die(f"local video file not found: {args.url}")
    required_tools = ("ffmpeg", "ffprobe") if is_local else ("yt-dlp", "ffmpeg", "ffprobe")
    for tool in required_tools:
        if not shutil.which(tool):
            die(f"{tool} not found on PATH (run with --check for install hints)")

    workdir = Path(args.workdir) if args.workdir else Path(tempfile.mkdtemp(prefix="yt_skill_work."))
    workdir.mkdir(parents=True, exist_ok=True)
    if ranged:
        workdir = Path(tempfile.mkdtemp(prefix="clip-", dir=workdir))

    if is_local:
        video = local_path.resolve()
        vid_id = re.sub(r"[^A-Za-z0-9._-]+", "_", video.stem).strip("_") or "local"
        frames_dir = workdir / f"frames_{vid_id}"
        duration = probe_duration(video) or 0.0
        if ranged:
            if duration > 0 and start >= duration:
                die("requested range starts beyond the video")
            if args.end is not None and duration > 0:
                clip_duration = min(args.end, duration) - start
            elif args.end is not None:
                clip_duration = float(args.end - start)
            else:
                clip_duration = max(0.0, duration - start)
            if clip_duration <= 0:
                die("could not measure the requested range")
            seek_args = ["-ss", str(start)]
            if args.end is not None:
                seek_args.extend(["-t", str(clip_duration)])
            frames = uniform_sample(video, frames_dir, clip_duration, args.max_frames,
                                    input_args=seek_args, normalize_pts=True)
            duration = clip_duration
        else:
            print("Detecting scene changes...", file=sys.stderr)
            frames = select_frames(video, frames_dir, f"eq(n,0)+gt(scene,{args.scene})")
    else:
        print("Downloading video stream...", file=sys.stderr)
        video = download_video(args.url, args.height, workdir, start, args.end,
                               cookies_from_browser=args.cookies_from_browser)
        vid_id = re.sub(r"^video_|\.[^.]+$", "", video.name)
        frames_dir = workdir / f"frames_{vid_id}"

        duration = probe_duration(video) or 0.0

        if ranged:
            if duration <= 0:
                die("could not measure the downloaded clip")
            if args.end is not None:
                duration = min(duration, args.end - start)
            frames = uniform_sample(video, frames_dir, duration, args.max_frames)
        else:
            print("Detecting scene changes...", file=sys.stderr)
            frames = select_frames(video, frames_dir, f"eq(n,0)+gt(scene,{args.scene})")
    total_detected = len(frames)
    fallback_used = False

    # Known ffmpeg failure mode: the scene filter fires a handful of times near
    # frame 0 then goes silent for the rest of a long video, leaving scene
    # detection silently useless rather than loudly broken. Detect that and
    # fall back to evenly-spaced sampling across the full duration instead.
    last_t = max((t for _, t in frames), default=0.0)
    coverage_ratio = (last_t / duration) if duration else 1.0
    too_sparse = duration > 300 and len(frames) < max(3, round(duration / 600))
    if not ranged and duration > 60 and (too_sparse or coverage_ratio < 0.5):
        print(f"WARNING: scene detection only found {total_detected} frame(s) covering "
              f"{coverage_ratio:.0%} of the {duration:.0f}s video - falling back to uniform "
              f"time-sampling instead of trusting sparse/clustered scene-change output.",
              file=sys.stderr)
        target = min(args.max_frames, max(10, round(duration / 90)))
        frames = uniform_sample(video, frames_dir, duration, target)
        fallback_used = True

    frames = subsample(frames, args.max_frames)

    if not frames:
        die("no decodable frames in the requested interval")
    index = []
    for path, relative in frames:
        t = start + relative
        url = build_frame_url(args.url, vid_id, t, is_local)
        index.append({"file": str(path), "t_seconds": t, "ts": fmt_ts(t), "url": url})
    (frames_dir / "frames.json").write_text(json.dumps(index, indent=2), encoding="utf-8")

    if not is_local and not args.keep_video:
        video.unlink(missing_ok=True)

    print(json.dumps({"frames_dir": str(frames_dir), "frames": len(index),
                      "detected": total_detected, "fallback_uniform_sampling": fallback_used,
                      "index": str(frames_dir / "frames.json")}))


if __name__ == "__main__":
    main()
