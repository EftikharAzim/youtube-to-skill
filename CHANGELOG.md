# Changelog

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), with semantic versioning.

## [1.2.1] - 2026-12-26

### Fixed
- Windows `cp1252` console crash when running `yt-skill-fetch --help` (and non-ASCII output across `fetch_transcript.py`, `extract_frames.py`, and `validate_skill.py`): replaced non-ASCII arrows/dashes/ellipses in docstrings and status strings with ASCII, reconfigured stdio streams with `errors="replace"`, and emitted ASCII-safe JSON escapes for `--search` output on stdout.
- Whisper now leaves `--language` unset so it auto-detects language when `--lang` is omitted (passing `--lang` explicitly still forwards `--language`).
- `whisper-cli` now fails before downloading audio when `--whisper-model` is not an existing local ggml model file path, and model validation accepts Windows paths containing `:`, `\`, and spaces while rejecting empty strings, leading `-`, and control characters.
- `faster-whisper` now runs in a subprocess bounded by `WHISPER_TIMEOUT_S` (600s) instead of running unbounded in-process, and records the language returned by `faster-whisper`.
- `--lang auto` now caps fallback caption attempts to 3 tracks when `info["language"]` is missing (preferring `*-orig`), avoids unrelated manual tracks when the video's reported language exists on another track list, and stops retrying immediately on HTTP 429 or bot-gate errors.
- `--resume` now includes resolved path, file size, and mtime in the cache key for local subtitle files so edits invalidate stale cache entries, and includes `--lang` for Whisper runs.
- `_save_cache()` now removes temporary `.tmp` files on any exception (not only `OSError`).
- `chapters_from_description()` now rejects chapter blocks with timestamps at or after the video's `duration` when `duration` is known.
- `validate_skill.py` now anchors `**Watch**:` checks to the start of a line so inline prose mentions do not trigger false URL errors.

## [1.2.0] - 2026-12-26

### Added
- Optional standalone installation with `pipx` or `uv`, exposing `yt-skill-fetch`, `yt-skill-frames`, and `yt-skill-validate` (#6, closes #3).
- Description timestamp chapter extraction when `yt-dlp` chapter metadata is empty (closes #2): handles `(00:00)`, `[01:20]`, and `00:00:` wrappers, requires two-digit seconds/minutes, and extracts contiguous blocks so stray footer times do not discard valid chapters.
- Multi-language caption fallback (`--lang en,es`) and original-language matching (`--lang auto`) in `fetch_transcript.py`.
- Resumable playlist fetches (`--resume` with `--workdir`) via atomic per-source caching in `<workdir>/cache/`.
- Short-clip filtering (`--min-duration N`) recording `skipped_short` in `metadata.json`.
- Opt-in local Whisper fallback (`--whisper`, `--whisper-model`) for captionless videos supporting `whisper`, `whisper-cli`, or `faster-whisper` without adding default dependencies (closes #1).
- Non-YouTube `yt-dlp` URL support in `extract_frames.py` emitting W3C `#t=Ns` links instead of hardcoding `youtube.com`.
- `validate_skill.py` checks for valid `http(s)` `**Watch**:` URLs and unreferenced images under `assets/`.
- CI checks installing `pyproject.toml` (`pip install --no-deps .`) and running `--help` on all three entry points across Linux, macOS, and Windows.

### Changed
- `SKILL.md` documents multi-language/resume/min-duration/Whisper options, keeping 2–5 dense diagram frames in `assets/`, and listing skipped playlist items under `Scope & Limits`.
- `README.md` documents Codex `$youtube-to-skill`, `v1.2.0` flags, and standalone CLI verification.

## [1.1.1] - 2026-12-23

### Fixed
- **Security:** Added `--` option terminator and `http://`/`https://` URL validation before every `yt-dlp` call in `fetch_transcript.py` and `extract_frames.py`, and rejected flag-like positional inputs.
- **Security:** Enforced skill-directory containment on `--entry` and relative Markdown links in `validate_skill.py`, preventing path traversal escapes outside the skill folder.
- **Correctness:** Replaced greedy `<[^>]+>` tag stripping in VTT/SRT parsing with an explicit cue-tag and inline-timestamp regex so C++ generics (`std::vector<int>`) and comparisons (`a < b && c > d`) survive intact.
- **Correctness:** Split VTT/SRT blocks on whitespace-only separator lines, added VTT inline-timestamp chapter-boundary splitting (`chapter_starts`), and read WebVTT `Language:` headers instead of defaulting local files to `en`.
- **Reliability:** Added subprocess timeouts (`120s` in `fetch_transcript.py`; `60s`/`600s` in `extract_frames.py`), routed non-`http(s)` inputs strictly as local paths (failing clearly when missing), isolated `list_videos` failures across multi-URL runs, probed downloaded subtitle files by extension in temp dirs, and cleared stale `f*.jpg` files in `select_frames` (plus `setpts=PTS-STARTPTS` normalization for local ranged seeks).
- **Validator:** Switched orphan chapter detection to parsed Markdown links from `entry_path` and handled unreadable/non-UTF-8 Markdown files as structured errors.

### Changed
- Shared block parsing between `parse_vtt` and `parse_srt` and replaced repeated `cookies_from_browser` branches with `_call_with_cookies`.

## [1.1.0] - 2026-12-23

### Added
- WebVTT (`.vtt`) and SRT (`.srt`) standard-library parsers with rolling auto-caption overlap deduplication, HTML entity unescaping, and tag stripping in `scripts/fetch_transcript.py`.
- Automatic subtitle format fallback (`--sub-format json3/vtt/srt`) plus `caption_format` in `metadata.json`.
- Offline local subtitle input (`.json3`, `.vtt`, `.srt`) with `--title` and `parse_failed` status in `scripts/fetch_transcript.py` (no `yt-dlp` required).
- Local video file input in `scripts/extract_frames.py` (requires only `ffmpeg`/`ffprobe`, preserves source video, supports `--start`/`--end`, sets `url: null` in `frames.json`).
- `--cookies-from-browser` flag in both `fetch_transcript.py` and `extract_frames.py`, plus actionable rate-limit / sign-in hints in `yt-dlp` error messages.
- Deterministic generated-skill validator in `scripts/validate_skill.py` (`--entry`, `--strict`, `--json`) checking frontmatter, broken relative links, orphan chapters, timestamp citations, and token budgets.
- Offline tests for VTT/SRT parsing, fallback, local subtitles, cookie forwarding, validator rules, and a local video range extraction test.

### Changed
- Tightened `SKILL.md` frontmatter description under 450 characters and wired `scripts/validate_skill.py` into Step 10.
- Upgraded GitHub Actions CI to `actions/checkout@v7` and `actions/setup-python@v7` (Node 24 native), added concurrency cancellation, scoped `push` triggers to `main` to avoid duplicate tag-push runner contention, and ran `validate_skill.py` in CI.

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
