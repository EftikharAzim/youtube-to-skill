# Contributing

Contributions, bug reports, and platform test reports are welcome.

## Local checks

Run the offline test suite (no network, `yt-dlp`, or `ffmpeg` required for most tests):

```sh
python3 -m unittest discover -s tests -v
```

If `yt-dlp`, `ffmpeg`, and `ffprobe` are installed on `PATH`, the suite also runs the local ranged-frame extraction test.

Check environment tooling:

```sh
python3 scripts/fetch_transcript.py --check
python3 scripts/extract_frames.py --check
```

## Guidelines

- Keep `scripts/` standard-library-only Python so users do not need a virtual environment or `pip install`.
- Keep Python 3.8 compatibility. In `scripts/fetch_transcript.py`, avoid `X | Y` unions and built-in generic annotations (`list[str]`, `dict[str, Any]`) because that file does not use `from __future__ import annotations`.
- Keep `SKILL.md` concise. Every line costs context tokens when an agent loads the skill.
- Do not commit raw transcripts, copyrighted third-party skills, or downloaded videos. Any checked-in example must come from openly licensed material (such as CC BY 4.0) and include attribution.
- Add offline unit tests in `tests/` for script changes. Mock `yt-dlp` subprocess calls rather than hitting YouTube in CI.

## Helpful areas to contribute

- VTT and SRT subtitle fallback when `json3` is missing or malformed.
- Local video and subtitle input (`.mp4`/`.mkv` with `.vtt`/`.srt`) for internal talks without touching YouTube.
- A deterministic validator (`scripts/validate_skill.py`) checking chapter links, timestamp citations, frontmatter rules across hosts, and token budgets.
- Opt-in local Whisper fallback for videos without captions (default install stays zero-dependency).
- End-to-end conversion reports on Windows and Linux.
