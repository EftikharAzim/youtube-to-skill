<div align="center">

# youtube-to-skill

**Turn YouTube videos, playlists, or local subtitle/video files into structured, timestamped Agent Skills for Codex, Claude Code, Cursor, GitHub Copilot CLI, and Antigravity.**

[![CI](https://github.com/EftikharAzim/youtube-to-skill/actions/workflows/ci.yml/badge.svg)](https://github.com/EftikharAzim/youtube-to-skill/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/EftikharAzim/youtube-to-skill)](https://github.com/EftikharAzim/youtube-to-skill/releases/latest)
[![Agent Skills](https://img.shields.io/badge/Agent_Skills-Open_Standard-blueviolet.svg)](https://agentskills.io)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

[Quick start](#quick-start) ·
[Why](#why) ·
[Real conversions](#real-conversions) ·
[Beyond YouTube](#beyond-youtube) ·
[Usage](#usage) ·
[How it works](#how-it-works) ·
[FAQ](#faq)

</div>

![youtube-to-skill pipeline and measured token savings](docs/assets/overview.svg)

**How it works, in 3 steps:**
1. **Point** your agent at a YouTube URL, playlist, or local subtitle/video file.
2. **Confirm** the token estimate (and optional `ffmpeg` slide-capture pass) before any files are written.
3. **Query on demand** in future sessions — your agent loads only the matching chapter, cites `(H:MM:SS)`, and links straight to that moment.

Built on the same layout as [book-to-skill](https://github.com/virgiliojr94/book-to-skill) (MIT), so book-derived and video-derived skills share one format.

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

Cursor, Antigravity, and other [Agent Skills](https://agentskills.io) hosts read `SKILL.md` folders directly from `~/.agents/skills/` or their configured skill directory.

</details>

### 2. Install external tools

`scripts/` uses only the Python 3.8+ standard library (`pip install` is not needed). Install `yt-dlp` for YouTube URLs, and `ffmpeg` only for the optional slide-capture pass. Local `.vtt`, `.srt`, and `.json3` files need neither.

| Platform | Command |
|---|---|
| macOS | `brew install yt-dlp ffmpeg` |
| Debian / Ubuntu | `sudo apt install ffmpeg pipx && pipx install yt-dlp` |
| Fedora | `sudo dnf install ffmpeg pipx && pipx install yt-dlp` |
| Arch | `sudo pacman -S ffmpeg yt-dlp` |
| Windows (Git Bash / PowerShell) | `winget install yt-dlp.yt-dlp Gyan.FFmpeg` |

*(Distro `yt-dlp` packages go stale quickly on Debian, Ubuntu, and Fedora, which is why `pipx` is recommended.)*

### 3. Verify and run

Restart your agent so it discovers the skill, then check your tools:

```sh
python3 ~/.agents/skills/youtube-to-skill/scripts/fetch_transcript.py --check
python3 ~/.agents/skills/youtube-to-skill/scripts/extract_frames.py --check
```

Replace `~/.agents/skills/` with `~/.claude/skills/` or `~/.copilot/skills/` if you cloned there, then ask in plain language:

```text
What does this talk say about atomic commits? <youtube-url>
Turn this playlist into a skill called yt-distributed-systems: <playlist-url>
```

## Why

A conference talk or lecture playlist leaves working memory a few weeks after you watch it. Pasting raw transcripts wastes context on every follow-up, and chat summaries disappear when the thread closes.

| Capability | Paste transcript into chat | Plain transcript downloader | `youtube-to-skill` |
|---|---|---|---|
| Context loaded per follow-up | Entire transcript every turn | Entire file or manual grep | Index + 1 chapter |
| On-screen code, tables, diagrams | Lost | Lost | Optional `ffmpeg` keyframe pass |
| Multi-video playlists | Hits context limits | Separate raw text files | Unified skill, 1 chapter per video |
| Timestamped citations | Often missing or guessed | Raw cue list | `(H:MM:SS)` + jump links |
| Offline local `.vtt`/`.srt`/`.mp4` | Copy-paste text only | Usually unsupported | Built in (no `yt-dlp` for subtitles) |
| Python dependencies | None | Usually `pip install` | Standard library only (Python 3.8+) |

## Real conversions

**Measured output sizes from real conversions** (`words × 1.35`, matching `scripts/fetch_transcript.py`):

| Source | Videos / Runtime | Raw speech tokens | `SKILL.md` + 1 avg chapter | Reduction |
|---|---:|---:|---:|---:|
| FOSDEM 2026 Git talk (CC BY 4.0, in `examples/`) | 1 / 44:55 | ~9,767 (exact VTT) | ~1,771 | **5.5× smaller** |
| ML neural-networks course | 10 / ~19h | ~200K (est.) | ~3,732 | **~54× smaller** |
| DP workshop | 28 / ~26h53m | ~283K (est.) | ~2,466 | **~115× smaller** |
| University DSA lectures | 61 / ~93h48m | ~988K (est.) | ~5,942 | **~166× smaller** |
| Captionless resume-review series (visual-only) | 8 / 3h11m | 0 captions | ~2,652 | Slides via `ffmpeg` |

*Methodology:* The FOSDEM 2026 talk row compares the checked-in CC BY 4.0 output directly against its 7,235-word VTT transcript (411 cues). For the four multi-video courses, index and chapter sizes are exact counts from real local conversions (third-party copyrighted courses are not redistributed here), and raw speech totals are conservative estimates at 130 words/min × 1.35.

### What a query looks like

Browse the full CC BY 4.0 sample at [examples/yt-shpilevoy-atomic-git/SKILL.example.md](examples/yt-shpilevoy-atomic-git/SKILL.example.md) (details in [examples/README.md](examples/README.md)):

```text
You: Why does the FOSDEM Git talk prefer rebase + fast-forward over merge commits?

Agent loads: SKILL.example.md (713w) + chapters/ch03-linear-history-and-rebase.md (691w)
             → ~1,895 tokens total instead of ~9,767 raw transcript tokens

Agent answers:
  Merging an outdated branch dumps all conflict fixes into one merge commit, which
  breaks per-commit atomicity (28:51–29:45), and can create an untested combined tree
  even when both source branches passed CI (29:45–30:24). Rebasing resolves conflicts
  per small commit and tests the exact final state before fast-forwarding (31:04–31:47).
  Source: https://video.fosdem.org/2026/janson/3VNNBK-efficient-git-for-high-stakes.av1.webm#t=1411s
```

## Beyond YouTube

Both media scripts accept local files directly for internal engineering talks, recorded demos, and downloaded lectures without touching YouTube:

```sh
# Offline subtitle file (.vtt, .srt, or .json3) — no yt-dlp required
python3 scripts/fetch_transcript.py ./internal-talk.vtt --title "Internal Talk"

# Local video recording — ffmpeg/ffprobe only; source file is never deleted
python3 scripts/extract_frames.py ./internal-talk.mp4 --start 18:35 --end 18:45 --max-frames 4
```

The VTT/SRT parser strips only cue markup tags and inline timestamps (preserving generics like `std::vector<int>` and comparisons like `a < b && c > d`), collapses rolling auto-caption overlap, splits cues across chapter boundaries on inline timestamps, and reads an optional WebVTT `Language:` header.

## Usage

Works with natural language in any supported agent, via `$youtube-to-skill` in Codex, or via `/youtube-to-skill` in Claude Code.

| You ask | What happens |
|---|---|
| "What does this talk say about leader election? `<url>`" | Answers in chat with timestamps. Creates no files. |
| "What changed on screen around 18:40? `<url>`" | Samples that range and links each frame to its original timestamp. |
| "Find videos about Raft consensus" | Searches YouTube and prints title, channel, duration, views, and URL. |
| "Watch videos about X" | Picks 2–3 talks and answers from their transcripts. |
| "Turn this video into a skill: `<url>`" | Checks content type, shows token estimate, then generates the skill. |
| "Turn this playlist into a skill called `my-slug`: `<playlist-url>`" | Each playlist video becomes one chapter. |
| "Add this video to `yt-my-course`: `<url>`" | Appends new chapters and merges supporting files. |

Full conversions always show a token estimate and wait for confirmation before writing files.

## How it works

1. **Transcript (`scripts/fetch_transcript.py`)** resolves YouTube or other `yt-dlp` URLs, playlists, `--search "query"`, or local `.json3`/`.vtt`/`.srt` files. For URLs, `--lang` accepts comma-separated preferences (`en,es`) or `auto`, prefers manual tracks over auto-captions with `--sub-format json3/vtt/srt`, extracts chapter blocks from video descriptions when `yt-dlp` metadata is empty, supports `--min-duration` (skip Shorts), `--resume` (with `--workdir` caching), opt-in `--whisper` / `--whisper-model` fallback, `http://`/`https://` + `--` option checks, a 120s timeout, and `--cookies-from-browser <browser>`. Each source logs one status in `metadata.json`:
   - `ok`: transcript parsed (`caption_language`, `caption_format`, `manual`/`auto`/`local`/`whisper`)
   - `unavailable`: no matching caption track advertised
   - `download_failed`: advertised track could not be downloaded or parsed
   - `metadata_failed`: video is private, deleted, age-restricted, or unreadable
   - `parse_failed`: local subtitle file is missing, unreadable, or empty
   - `skipped_short`: video duration fell below `--min-duration`
   - `whisper_failed`: opt-in `--whisper` backend missing or failed
   One failed source never aborts the rest; the script exits non-zero only if zero transcripts succeed.
2. **Optional visual pass (`scripts/extract_frames.py`)** captures scene-change keyframes via `ffmpeg` (720p video-only for remote URLs, untouched local path for files), emits YouTube `&t=Ns` links for YouTube and `#t=Ns` media-fragment links for other sites, verifies downloaded duration against `yt-dlp`, clears stale frames on `--workdir` reuse, and falls back to uniform sampling if scene detection clusters near frame 0. Ranged mode (`--start` / `--end`) fetches or seeks only the requested interval. Dense diagram frames (2–5 max) can be copied to `assets/` and embedded in chapters.
3. **Generation and validation (`SKILL.md` + `scripts/validate_skill.py`)** builds chapter files under token budgets, lists skipped playlist items under `Scope & Limits`, and probes long transcripts with `grep` and `sed`. `validate_skill.py` checks frontmatter rules, path-escape safety, relative links, orphan chapters, timestamp citations, `**Watch**:` URLs, unreferenced `assets/` images, and token budgets.

<details>
<summary>Standalone CLI examples and flags</summary>

```sh
python3 scripts/fetch_transcript.py "https://youtube.com/watch?v=..." --lang en,es
python3 scripts/fetch_transcript.py "https://youtube.com/playlist?list=..." --lang auto --min-duration 60 --workdir ./run --resume
python3 scripts/fetch_transcript.py "https://youtube.com/watch?v=..." --whisper --whisper-model base
python3 scripts/fetch_transcript.py ./internal-talk.vtt --title "Internal Talk"
python3 scripts/fetch_transcript.py "https://youtube.com/watch?v=..." --cookies-from-browser chrome
python3 scripts/fetch_transcript.py --search "raft consensus" --max-results 8
python3 scripts/extract_frames.py "https://youtube.com/watch?v=..." --max-frames 60
python3 scripts/extract_frames.py ./internal-talk.mp4 --start 18:35 --end 18:45 --max-frames 4
python3 scripts/validate_skill.py ~/.agents/skills/yt-my-course --strict
```

Flags: `--max-videos` (default `25`), `--min-duration`, `--resume`, `--whisper`, `--whisper-model`, `--scene` (default `0.30`), `--height` (default `720`), `--workdir`, `--keep-video`, `--entry`, and `--json`.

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

<details>
<summary>Repository structure</summary>

```text
youtube-to-skill/
├── SKILL.md                  # Agent skill spec (Steps 0–10 + update mode)
├── scripts/
│   ├── fetch_transcript.py   # yt-dlp + offline .json3/.vtt/.srt parser
│   ├── extract_frames.py     # ffmpeg scene-change & ranged keyframe extractor
│   └── validate_skill.py     # Deterministic validator for generated skills
├── examples/
│   └── yt-shpilevoy-atomic-git/  # CC BY 4.0 FOSDEM 2026 sample (SKILL.example.md)
├── docs/assets/overview.svg  # Pipeline diagram + measured token bars
├── tests/                    # Offline unit tests + local media integration tests
├── CHANGELOG.md
├── CONTRIBUTING.md
├── NOTICE
└── LICENSE
```

</details>

## FAQ

**Why not paste the transcript straight into chat?**
Pasting works for one question. Once you revisit a talk or playlist across sessions, reloading raw speech repeats filler tokens every turn and drops timestamp links. A generated skill pays the structuring cost once.

**Does it work without YouTube?**
Yes. Pass local `.vtt`, `.srt`, or `.json3` files to `fetch_transcript.py` without `yt-dlp`, and local video files to `extract_frames.py` with only `ffmpeg`/`ffprobe`.

**How much does the visual slide pass cost?**
Reading each extracted frame costs roughly 1.2K tokens, typically 30–60 frames for a full talk. It is opt-in and priced into the pre-flight estimate. For a single moment on screen, use ranged mode (`--start` / `--end`) instead of scanning the whole video.

**Can I publish generated skills publicly?**
Only when the source material's license allows redistribution (for example, CC BY 4.0, like the FOSDEM example in `examples/`). Keep skills generated from copyrighted videos private and credit the speaker.

## Limitations

- **No captions by default.** Captionless videos are skipped unless you pass opt-in `--whisper` (requires an external `whisper`, `whisper-cli`, or `faster-whisper` install) or run the visual-only frame pass.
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
