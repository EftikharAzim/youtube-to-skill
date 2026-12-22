<div align="center">

# youtube-to-skill

**Turn YouTube videos, playlists, or local subtitle/video files into structured, timestamped Agent Skills for Codex, Claude Code, Cursor, GitHub Copilot CLI, and Antigravity.**

[![CI](https://github.com/EftikharAzim/youtube-to-skill/actions/workflows/ci.yml/badge.svg)](https://github.com/EftikharAzim/youtube-to-skill/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/EftikharAzim/youtube-to-skill)](https://github.com/EftikharAzim/youtube-to-skill/releases/latest)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

[Quick start](#quick-start) ·
[Real output](#real-output) ·
[Beyond YouTube](#beyond-youtube) ·
[Usage](#usage) ·
[How it works](#how-it-works) ·
[FAQ](#faq)

</div>

![youtube-to-skill pipeline and measured token savings](docs/assets/overview.svg)

A conference talk or lecture playlist leaves working memory fast. Pasting a full transcript into chat burns tokens on every follow-up, and summaries disappear in chat history. `youtube-to-skill` writes structured files once so your agent loads only the chapter matching your question, cites the timestamp, and links to that moment in the video. It also answers one-off questions in chat without creating any files.

The generated folder follows the same layout as [book-to-skill](https://github.com/virgiliojr94/book-to-skill) (MIT), so book-derived and video-derived skills behave identically.

## Quick start

### 1. Install the skill

```sh
npx skills add EftikharAzim/youtube-to-skill
```

<details>
<summary>Manual git clone paths</summary>

```sh
# Codex / cross-agent standard
git clone https://github.com/EftikharAzim/youtube-to-skill ~/.agents/skills/youtube-to-skill

# Claude Code
git clone https://github.com/EftikharAzim/youtube-to-skill ~/.claude/skills/youtube-to-skill

# GitHub Copilot CLI
git clone https://github.com/EftikharAzim/youtube-to-skill ~/.copilot/skills/youtube-to-skill
```

Cursor, Antigravity, and other [Agent Skills](https://agentskills.io) hosts read `SKILL.md` directories directly from `~/.agents/skills/` or their configured skill path.

</details>

### 2. Install external tools

The scripts use only the Python 3.8+ standard library (`pip install` is not needed). Install `yt-dlp` for YouTube URLs, and `ffmpeg` only if you want the optional slide-capture pass. Local `.vtt`, `.srt`, and `.json3` files need neither.

| Platform | Command |
|---|---|
| macOS | `brew install yt-dlp ffmpeg` |
| Debian / Ubuntu | `sudo apt install ffmpeg pipx && pipx install yt-dlp` |
| Fedora | `sudo dnf install ffmpeg pipx && pipx install yt-dlp` |
| Arch | `sudo pacman -S ffmpeg yt-dlp` |
| Windows (Git Bash / PowerShell) | `winget install yt-dlp.yt-dlp Gyan.FFmpeg` |

*(Distro `yt-dlp` packages go stale quickly on Debian/Ubuntu/Fedora, which is why `pipx` is recommended.)*

### 3. Verify and use

Restart your agent so it discovers the skill, then check your tools:

```sh
python3 ~/.agents/skills/youtube-to-skill/scripts/fetch_transcript.py --check
python3 ~/.agents/skills/youtube-to-skill/scripts/extract_frames.py --check
```

Replace `~/.agents/skills/` with `~/.claude/skills/` or `~/.copilot/skills/` if you cloned there. Then ask in plain language:

```text
What does this talk say about atomic commits? <youtube-url>
Turn this playlist into a skill called yt-distributed-systems: <playlist-url>
```

## Real output

```text
yt-speaker-topic/
├── SKILL.md          core frameworks, chapter index, topic index
├── chapters/         one file per video (playlists) or per chapter marker
├── glossary.md       terms with definitions, cited (ch N, H:MM:SS)
├── patterns.md       techniques with when-to-use, how, and trade-offs
└── cheatsheet.md     decision rules, thresholds, trade-off tables
```

Browse a full generated example built from Vladislav Shpilevoy's CC BY 4.0 FOSDEM 2026 talk, *An Efficient Git Workflow For High-Stakes Projects* (44:55):

- Entry file: [examples/yt-shpilevoy-atomic-git/SKILL.example.md](examples/yt-shpilevoy-atomic-git/SKILL.example.md)
- Licensing and naming note: [examples/README.md](examples/README.md)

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

Savings scale further on multi-lecture playlists because a question still loads `SKILL.md` plus one chapter instead of hours of raw transcripts.

## Beyond YouTube

Both media scripts work directly on local files for internal engineering talks, recorded demos, and downloaded lectures without touching YouTube:

```sh
# Offline subtitle file (.vtt, .srt, or .json3) — no yt-dlp required
python3 scripts/fetch_transcript.py ./internal-talk.vtt --title "Internal Talk"

# Local video recording — ffmpeg/ffprobe only; source file is never deleted
python3 scripts/extract_frames.py ./internal-talk.mp4 --start 18:35 --end 18:45 --max-frames 4
```

For local `.vtt` files, the parser strips only WebVTT/SRT cue tags and inline timestamps (preserving code like `std::vector<int>` and comparisons like `a < b && c > d`), handles rolling auto-caption overlap, and reads an optional `Language:` header.

## Usage

Works with natural language in any supported agent, or via `/youtube-to-skill` where slash commands are enabled.

| You ask | What happens |
|---|---|
| "What does this talk say about leader election? `<url>`" | Answers in chat with timestamps. Creates no files. |
| "What changed on screen around 18:40? `<url>`" | Samples that range and links each frame to its original timestamp. |
| "Find videos about Raft consensus" | Searches YouTube and prints title, channel, duration, views, and URL. |
| "Watch videos about X" | Picks 2–3 talks and answers from their transcripts. |
| "Turn this video into a skill: `<url>`" | Checks content type, shows token estimate, then generates the skill. |
| "Turn this playlist into a skill called `my-slug`: `<playlist-url>`" | Each playlist video becomes one chapter. |
| "Add this video to `yt-my-course`: `<url>`" | Appends new chapters and merges supporting files. |

Full conversions show a token estimate and wait for confirmation before writing files.

## How it works

1. **Transcript (`scripts/fetch_transcript.py`)** accepts YouTube URLs, playlists, `--search "query"`, or local `.json3`/`.vtt`/`.srt` files. For YouTube URLs, it fetches captions via `yt-dlp` with `--sub-format json3/vtt/srt` (preferring manual tracks over auto-captions), enforces `http://`/`https://` checks and `--` option termination, uses a 120s per-command timeout, and supports `--cookies-from-browser <browser>`. Each source logs its status in `metadata.json`:
   - `ok`: transcript parsed (includes `caption_language`, `caption_format`, and `manual`/`auto`/`local`)
   - `unavailable`: no matching caption track advertised
   - `download_failed`: an advertised track could not be downloaded or parsed
   - `metadata_failed`: video is private, deleted, age-restricted, or unreadable
   - `parse_failed`: local subtitle file is missing, unreadable, or empty
   One broken video in a playlist or multi-URL run does not abort the rest; the script exits non-zero only if zero transcripts succeed.
2. **Optional visual pass (`scripts/extract_frames.py`)** captures scene-change keyframes (720p video-only by default for YouTube, untouched local path for files) via `ffmpeg`, verifies downloaded duration against `yt-dlp`, clears stale frames on `--workdir` reuse, and falls back to uniform sampling if scene detection clusters near frame 0. Ranged mode (`--start` / `--end`) fetches or seeks only the requested interval.
3. **Generation and validation (`SKILL.md` + `scripts/validate_skill.py`)** generates chapter files under token budgets and probes long transcripts with `grep` and `sed` instead of reading them whole. `validate_skill.py` checks frontmatter rules, relative link containment, broken links, orphan chapters, timestamp citations, and token budgets.

<details>
<summary>Standalone CLI examples and flags</summary>

```sh
python3 scripts/fetch_transcript.py "https://youtube.com/watch?v=..." --lang en
python3 scripts/fetch_transcript.py ./internal-talk.vtt --title "Internal Talk"
python3 scripts/fetch_transcript.py "https://youtube.com/watch?v=..." --cookies-from-browser chrome
python3 scripts/fetch_transcript.py --search "raft consensus" --max-results 8
python3 scripts/extract_frames.py "https://youtube.com/watch?v=..." --max-frames 60
python3 scripts/extract_frames.py ./internal-talk.mp4 --start 18:35 --end 18:45 --max-frames 4
python3 scripts/validate_skill.py ~/.agents/skills/yt-my-course --strict
```

Flags: `--max-videos` (default `25`), `--scene` (default `0.30`), `--height` (default `720`), `--workdir`, `--keep-video`, `--entry`, and `--json`.

</details>

### Optional: install the standalone commands

From the repository root, choose either:

```sh
pipx install .
# Or, with uv:
uv tool install .
```

The same scripts are then available on your PATH:

```sh
yt-skill-fetch --help
yt-skill-frames --help
yt-skill-validate --help
```

The package supports Python 3.8+ and adds no Python runtime dependencies. It
does not install the agent skill or the external tools: YouTube inputs still
need `yt-dlp`, and frame extraction needs `ffmpeg` and `ffprobe`. You can still
run `python3 scripts/<script>.py` directly from the checkout without installing
the package.

## FAQ

**Why not paste the transcript straight into chat?**
Pasting works for one question. Once you revisit a talk or playlist across sessions, reloading raw speech repeats filler tokens every turn and drops timestamp links. A generated skill pays the structuring cost once.

**Does it work without YouTube?**
Yes. Pass local `.vtt`, `.srt`, or `.json3` subtitle files to `fetch_transcript.py` without `yt-dlp`, and local video files to `extract_frames.py` with only `ffmpeg`/`ffprobe`.

**How much does the visual slide pass cost?**
Reading each extracted frame costs roughly 1.2K tokens, typically 30–60 frames for a full talk. It is opt-in and priced into the pre-flight estimate. For a single moment on screen, use ranged mode (`--start` / `--end`) instead of scanning the whole video.

**Can I publish generated skills publicly?**
Only when the source material's license allows redistribution (for example, CC BY 4.0, like the FOSDEM example in `examples/`). Keep skills generated from copyrighted videos private and credit the speaker.

## Limitations

- **No captions, no transcript.** Videos without manual or auto captions are skipped. Whisper transcription is not bundled (tracked in [#1](https://github.com/EftikharAzim/youtube-to-skill/issues/1)).
- **Auto-captions garble technical terms.** Obvious errors are fixed from context and ambiguous ones are marked `(sp?)`. Check `metadata.json` for `manual` vs `auto`.
- **Slide legibility varies.** Full-screen slides and screencasts read cleanly at 720p; small picture-in-picture insets may not.
- **`yt-dlp` needs updates.** YouTube changes break older releases periodically.
- **Scale and format.** Playlists default to 25 videos (`--max-videos` raises the cap; heavy runs can hit rate limits). Structured talks and courses convert well; podcasts and vlogs yield thin skills.
- **Platform testing.** Developed on macOS; CI runs validator, parser, and local media tests on Linux, macOS, and Windows. Real YouTube end-to-end conversions have only been run on macOS so far (see [#4](https://github.com/EftikharAzim/youtube-to-skill/issues/4)).

## Responsible use

Fetching captions and optional video streams from YouTube is restricted by YouTube's Terms of Service. Use this tool for personal study and research, and expect rate limits under heavy use. Treat generated skills as derivative works of the source video.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for offline test commands, Python 3.8 rules, and open issues. Release history lives in [CHANGELOG.md](CHANGELOG.md).

## Credits

Output format and generation workflow adapted from [book-to-skill](https://github.com/virgiliojr94/book-to-skill) by virgiliojr94 (MIT). See [NOTICE](NOTICE). This skill is self-contained and does not require `book-to-skill`.

## License

[MIT](LICENSE)
