# youtube-to-skill

[![CI](https://github.com/EftikharAzim/youtube-to-skill/actions/workflows/ci.yml/badge.svg)](https://github.com/EftikharAzim/youtube-to-skill/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/EftikharAzim/youtube-to-skill)](https://github.com/EftikharAzim/youtube-to-skill/releases/latest)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

An open [Agent Skills](https://agentskills.io) skill that turns YouTube videos, playlists, or local subtitle/video files into structured, reusable knowledge bases for Codex, Claude Code, Cursor, GitHub Copilot CLI, Antigravity, and other `SKILL.md`-compatible agents. It can also answer questions about a video in chat without saving any files.

It fetches transcripts with `yt-dlp` (manual subtitles preferred, auto-captions as fallback, `json3` then `vtt`/`srt`), reads local `.json3`/`.vtt`/`.srt` files offline, maps YouTube chapter markers to sections, and optionally extracts slide keyframes with `ffmpeg` from YouTube URLs or local video files.

## Why

A conference talk or lecture playlist you watched last month leaves working memory fast. Asking a chat assistant to summarize a video creates disposable prose you have to re-read, and pasting a full transcript burns tokens on every question.

A generated skill stays on disk as structured files your agent loads on demand. Ask about one concept and it reads the single chapter covering that concept, cites the timestamp, and links to that moment in the video.

```text
yt-speaker-topic/
├── SKILL.md          core frameworks, chapter index, topic index
├── chapters/         one file per video (playlists) or per chapter marker
├── glossary.md       terms with definitions, cited (ch N, H:MM:SS)
├── patterns.md       techniques with when-to-use, how, and trade-offs
└── cheatsheet.md     decision rules, thresholds, trade-off tables
```

The output matches [book-to-skill](https://github.com/virgiliojr94/book-to-skill) (MIT), so book-derived and video-derived skills share one layout.

## See a real output

Browse the complete sample built from Vladislav Shpilevoy's CC BY 4.0 FOSDEM 2026 talk, *An Efficient Git Workflow For High-Stakes Projects* (44:55):

- Entry file: [examples/yt-shpilevoy-atomic-git/SKILL.example.md](examples/yt-shpilevoy-atomic-git/SKILL.example.md)
- Details and licensing note: [examples/README.md](examples/README.md)

Excerpt from `chapters/ch01-context-and-atomic-commits.md`:

```markdown
- **Commits as functions** (13:50–14:29): Treat every commit like a well-designed
  function. Old codebase = input, diff = body, commit title and message = function
  name and contract, new codebase = output. Keep it small, single-purpose, and
  readable from its name.
```

Measured token footprint for that single 44:55 talk (using the same `words × 1.35` estimate as `scripts/fetch_transcript.py`):

| Loaded context | Words | Est. tokens | vs raw transcript |
|---|---:|---:|---:|
| Full raw VTT transcript (411 cues) | 7,235 | ~9,767 | 1.0× |
| `SKILL.example.md` + 1 average chapter | 1,312 | ~1,771 | **5.5× smaller** |
| `SKILL.example.md` + smallest / largest chapter | 1,240–1,399 | ~1,674–1,888 | 5.2×–5.8× smaller |
| All 8 generated files combined | 4,328 | ~5,842 | 1.7× smaller |

The 5.5× reduction comes from a single 45-minute talk. On multi-lecture playlists, answering one question still loads `SKILL.md` plus the matching chapter instead of hours of raw transcripts.

## Install

### 1. Add the skill

Quickest cross-agent install via the `skills` CLI:

```sh
npx skills add EftikharAzim/youtube-to-skill
```

Or clone directly into your agent's skills directory:

```sh
# Codex / cross-agent standard
git clone https://github.com/EftikharAzim/youtube-to-skill ~/.agents/skills/youtube-to-skill

# Claude Code
git clone https://github.com/EftikharAzim/youtube-to-skill ~/.claude/skills/youtube-to-skill

# GitHub Copilot CLI
git clone https://github.com/EftikharAzim/youtube-to-skill ~/.copilot/skills/youtube-to-skill
```

Cursor, Antigravity, and other Agent Skills hosts also read standard `SKILL.md` folders (`~/.agents/skills/` or their configured skill directory).

### 2. Install external tools

`scripts/` uses only the Python 3.8+ standard library. There is nothing to `pip install` for the skill itself, only the external media tools:

- **macOS:** `brew install yt-dlp ffmpeg`
- **Debian/Ubuntu:** `sudo apt install ffmpeg pipx && pipx install yt-dlp` (distro `yt-dlp` packages go stale quickly)
- **Fedora:** `sudo dnf install ffmpeg pipx && pipx install yt-dlp`
- **Arch:** `sudo pacman -S ffmpeg yt-dlp`
- **Windows (Git Bash / PowerShell):** `winget install yt-dlp.yt-dlp Gyan.FFmpeg`

`ffmpeg` is only required for the optional visual pass.

### 3. Verify setup

Restart your agent so it discovers the new skill, then run:

```sh
python3 ~/.agents/skills/youtube-to-skill/scripts/fetch_transcript.py --check
python3 ~/.agents/skills/youtube-to-skill/scripts/extract_frames.py --check
```

Replace `~/.agents/skills/` with `~/.claude/skills/` or `~/.copilot/skills/` if you cloned there. Developed on macOS; CI runs environment checks and offline tests on Linux, macOS, and Windows (plus Python 3.8 parser tests).

## Usage

Works with natural language in any supported agent, or via `/youtube-to-skill` in hosts that expose slash commands for skills.

| You ask | What happens |
|---|---|
| "What does this talk say about leader election? `<url>`" | Answers in chat with timestamps. Creates no files. |
| "What changed on screen around 18:40? `<url>`" | Samples that time range and links each frame to its original timestamp. |
| "Find videos about Raft consensus" | Searches YouTube and prints title, channel, duration, views, and URL. |
| "Watch videos about X" | Picks 2–3 talks and answers from their transcripts. |
| "Turn this video into a skill: `<url>`" (or `/youtube-to-skill <url>`) | Runs content-type check, shows token estimate, then generates the skill. |
| "Turn this playlist into a skill called `my-slug`: `<playlist-url>`" | Each playlist video becomes one chapter. |
| "Add this video to `yt-my-course`: `<url>`" | Appends new chapters and merges supporting files. |

Full conversions always show a token-cost estimate and wait for confirmation before writing files.

## How it works

1. **Transcript (`scripts/fetch_transcript.py`)** resolves a video, playlist, `--search "query"`, or local `.json3`/`.vtt`/`.srt` file. For YouTube URLs, it downloads captions with `yt-dlp` using `--sub-format json3/vtt/srt` (handling rolling auto-caption overlap in VTT/SRT), accepts `--cookies-from-browser <browser>` when rate-limited or sign-in gated, and writes `full_text.txt` plus `metadata.json` (`caption_language`, `caption_format`, `manual`/`auto`/`local`, word/token counts, and `caption_status`).
   If one source fails, the run records its status and continues with the rest:
   - `unavailable`: no matching caption track advertised
   - `download_failed`: an advertised track could not be downloaded or parsed
   - `metadata_failed`: the video is private, deleted, age-restricted, or unreadable
   - `parse_failed`: a local subtitle file could not be read or was empty
   The script exits non-zero only if zero transcripts succeed, after writing `metadata.json`.
2. **Optional visual pass (`scripts/extract_frames.py`)** reads a YouTube stream (720p video-only by default) or a local video file directly (without `yt-dlp`, leaving the source file untouched). It extracts scene-change keyframes via `ffmpeg`, verifies downloaded duration against `yt-dlp`, and falls back to uniform sampling if scene detection clusters near frame 0. Ranged mode (`--start` / `--end`) fetches or seeks only the requested interval.
3. **Generation and validation (`SKILL.md` + `scripts/validate_skill.py`)** maps playlist videos, YouTube chapters, or local transcripts to chapter files under explicit token budgets. `scripts/validate_skill.py` checks frontmatter rules, relative Markdown links, orphan chapters, timestamp citations, and token budgets.

All three scripts run standalone:

```sh
python3 scripts/fetch_transcript.py "https://youtube.com/watch?v=..." --lang en
python3 scripts/fetch_transcript.py ./internal-talk.vtt --title "Internal Talk"
python3 scripts/fetch_transcript.py "https://youtube.com/watch?v=..." --cookies-from-browser chrome
python3 scripts/fetch_transcript.py --search "raft consensus" --max-results 8
python3 scripts/extract_frames.py "https://youtube.com/watch?v=..." --max-frames 60
python3 scripts/extract_frames.py ./internal-talk.mp4 --start 18:35 --end 18:45 --max-frames 4
python3 scripts/validate_skill.py ~/.agents/skills/yt-my-course --strict
```

Other flags: `--max-videos` (default 25), `--scene` (default `0.30`), `--height` (default `720`), `--workdir`, `--keep-video`, `--entry`, and `--json`.

## Limitations

- **No captions, no transcript.** Videos without manual or auto captions are skipped. Whisper transcription is not bundled.
- **Auto-captions garble technical terms.** Obvious errors are corrected from context and ambiguous ones are marked `(sp?)`. Check `metadata.json` for `manual` vs `auto`.
- **Visuals cost tokens.** Reading each frame costs roughly 1.2K tokens (typically 30–60 frames per talk). It is opt-in and included in the pre-flight estimate.
- **Slide legibility varies.** Full-screen slides and screencasts read cleanly at 720p; tiny picture-in-picture insets may not.
- **`yt-dlp` needs updates.** YouTube changes break old releases periodically.
- **Scale.** Playlists default to 25 videos (`--max-videos` raises the cap). Very large runs can hit YouTube rate limiting; use update mode in batches.
- **Format matters.** Structured lectures and talks convert well. Podcasts, interviews, and vlogs yield thin skills. Private, members-only, and age-restricted videos are skipped as `metadata_failed`.

## Responsible use

This tool fetches captions and optional video streams from YouTube, which YouTube's Terms of Service restrict. Use it for personal study and research, and expect rate limits under heavy use. Generated skills are derivative works: keep them private unless the source video's license (for example, CC BY 4.0) permits sharing, and credit the speaker either way.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for offline test commands, Python 3.8 compatibility rules, and open contribution ideas. Release history lives in [CHANGELOG.md](CHANGELOG.md).

## Credits

Output format and generation workflow adapted from [book-to-skill](https://github.com/virgiliojr94/book-to-skill) by virgiliojr94 (MIT). See [NOTICE](NOTICE). This skill is self-contained and does not require `book-to-skill`.

## License

[MIT](LICENSE)
