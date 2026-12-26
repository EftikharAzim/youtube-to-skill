# Contributing

Contributions, bug reports, and platform test reports are welcome.

## Local checks

Run the offline test suite (no network, `yt-dlp`, or `ffmpeg` required for most tests):

```sh
python3 -m unittest discover -s tests -v
```

If `yt-dlp`, `ffmpeg`, and `ffprobe` are installed on `PATH`, the suite also runs the local ranged-frame extraction test.

Check environment tooling and skill validity:

```sh
python3 scripts/fetch_transcript.py --check
python3 scripts/extract_frames.py --check
python3 scripts/validate_skill.py . --strict
python3 scripts/validate_skill.py examples/yt-shpilevoy-atomic-git --entry SKILL.example.md --strict
```

## Guidelines

- Keep `scripts/` standard-library-only Python so users do not need a virtual environment or `pip install`.
- Keep Python 3.8 compatibility. In `scripts/fetch_transcript.py`, avoid `X | Y` unions and built-in generic annotations (`list[str]`, `dict[str, Any]`) because that file does not use `from __future__ import annotations`.
- Keep `SKILL.md` concise. Every line costs context tokens when an agent loads the skill.
- Do not commit raw transcripts, copyrighted third-party skills, or downloaded videos. Any checked-in example must come from openly licensed material (such as CC BY 4.0) and include attribution.
- Add offline unit tests in `tests/` for script changes. Mock `yt-dlp` subprocess calls rather than hitting YouTube in CI.

## Helpful areas to contribute

- One visual-pass CC BY 4.0 example skill (with transcribed slide code and 1–2 saved diagram frames under `assets/`).
- End-to-end conversion reports on Windows (Git Bash / PowerShell) and Linux (#4).
