# Changelog

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), with semantic versioning.

## [1.0.0] - 2026-12-23

### Added
- Transcript, playlist, and YouTube search fetching through `yt-dlp` in `scripts/fetch_transcript.py`.
- Per-cue timestamps and YouTube chapter marker mapping in `full_text.txt`.
- Caption provenance in `metadata.json` (`manual` vs `auto`, `caption_language`, and `caption_status` values `ok`, `unavailable`, `download_failed`, and `metadata_failed`).
- `skipped_sources` in `metadata.json` and `skipped` in the CLI summary JSON.
- Optional `ffmpeg` visual pass in `scripts/extract_frames.py` for whole-video scene-change keyframes and ranged interval lookups (`--start` / `--end`), with duration checks and uniform-sampling fallback.
- Isolated per-run temporary work directories when `--workdir` is omitted.
- CC BY 4.0 sample output under `examples/yt-shpilevoy-atomic-git/` (stored as `SKILL.example.md` so loaders do not register it as a live skill).
- Cross-agent `README.md` covering `npx skills add`, Codex, Claude Code, Cursor, GitHub Copilot CLI, and Antigravity.
- `NOTICE`, `CONTRIBUTING.md`, and GitHub issue templates.
- Offline unit tests in `tests/` and GitHub Actions CI across Linux, macOS, Windows, and Python 3.8.

### Fixed
- A single private, deleted, age-restricted, or unreadable video no longer aborts an entire playlist run. `fetch_transcript.py` records `metadata_failed` in `metadata.json` and continues with remaining videos, exiting non-zero only if zero transcripts succeed.
- Moved upstream `book-to-skill` attribution from `LICENSE` to `NOTICE` so GitHub detects the repository license cleanly as `MIT`.
