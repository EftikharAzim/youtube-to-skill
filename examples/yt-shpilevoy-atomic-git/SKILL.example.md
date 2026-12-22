---
name: yt-shpilevoy-atomic-git
description: "Knowledge base from \"An Efficient Git Workflow For High-Stakes Projects\" by Vladislav Shpilevoy (FOSDEM 2026). Use when structuring atomic commits, splitting multi-commit patchsets, keeping linear Git history, running interactive rebase, or deciding between Atomic Flow, squash merges, OneFlow, and GitFlow."
---

# An Efficient Git Workflow For High-Stakes Projects
**Speaker**: Vladislav Shpilevoy | **Channel/Event**: FOSDEM 2026 (Janson) | **Runtime**: 44:55 | **Videos**: 1 | **Source**: https://fosdem.org/2026/schedule/event/3VNNBK-efficient-git-for-high-stakes/ | **Generated**: 2026-12-23

## How to Use This Skill
- Without arguments — load core frameworks
- With a topic — find and read the relevant chapter
- With a chapter number — load that chapter
- Ask "what chapters do you have?" for the index

## Core Frameworks & Mental Models

- **Three project archetypes (4:15–6:44)**: Classify a repository before imposing strict Git discipline.
  - *Enterprise*: huge legacy orgs using Git mainly as distributed storage wired to CI/CD; history discipline often cannot be enforced.
  - *Startup*: small, fast-moving teams throwing code away regularly; heavy history procedures add friction with little payoff.
  - *Product / Open Source*: long-lived (years to decades), high cost of mistakes; clean history pays off repeatedly in reviews, reverts, and incident debugging.
- **Code is the only source of truth (9:23–10:15)**: People retire, take vacation, burn out, or misremember behavior. Keep the code readable and preserve the history explaining how it evolved.
- **Atomic Flow (10:27–43:34)**: A four-part workflow for high-stakes repos:
  1. **Atomic commits (10:49–14:29)**: Small, self-sufficient commits explaining *why* a change happened (not narrating *what* the diff shows), with nothing removable without breaking it and nothing missing to stay stable. Treat each commit like a function: old codebase is input, diff is body, message/title is name, new codebase is output.
  2. **Patchsets (18:30–23:30)**: Split non-trivial merge requests into stacked commits. Isolate pure preparatory refactoring (moves, renames, plumbing flags defaulting to `false`) from functional atomic commits so reviewers skim noise in seconds and focus on behavior.
  3. **Linear history (23:55–31:47)**: Keep the main branch a single line without conflict-resolution merge commits. Use development branches freely, then rebase and fast-forward (or squash if you accept losing per-commit atomicity).
  4. **Interactive rebase (36:44–39:21)**: Use `git rebase -i` to turn messy WIP branches into clean patchsets before asking for review.
- **Atomic Flow vs OneFlow vs GitFlow (43:34–44:24)**: Atomic Flow governs commit quality, patchsets, linearity, and history readability. It leaves branching topology and release mechanics open (unlike GitFlow, which prescribes everything, or OneFlow, which centers on branching simplicity and often favors squash).

## Chapter Index
| # | Title | Timestamp | Key Frameworks |
|---|-------|-----------|----------------|
| [ch01](chapters/ch01-context-and-atomic-commits.md) | Context and Atomic Commits | 0:00 | Three project types, code as truth, atomic commits, commits as functions |
| [ch02](chapters/ch02-patchsets-and-review-speed.md) | Patchsets and Review Speed | 18:30 | Patchsets, preparatory refactoring separation |
| [ch03](chapters/ch03-linear-history-and-rebase.md) | Linear History and Interactive Rebase | 23:31 | Linear main, fast-forward vs merge vs squash, `git rebase -i` |
| [ch04](chapters/ch04-survey-benchmarks-and-tradeoffs.md) | Survey Findings and Trade-offs | 39:26 | Informal practitioner survey, Atomic Flow vs OneFlow vs GitFlow |

## Topic Index
- **Atomic commits** → ch01, ch04
- **Automated backports / cherry-pick** → ch03
- **Code as source of truth** → ch01
- **Commits as functions** → ch01
- **Enterprise vs Startup vs Product** → ch01, ch04
- **`git bisect`** → ch03, ch04
- **`git blame`** → ch03, ch04
- **`git rebase -i`** → ch03
- **`git revert`** → ch03
- **GitFlow / OneFlow** → ch04
- **Linear history** → ch03, ch04
- **Merge commits** → ch03, ch04
- **Patchsets** → ch02, ch04
- **Preparatory refactoring** → ch02
- **Squash merge** → ch03, ch04
- **Survey benchmarks** → ch04

## Supporting Files
- [glossary.md](glossary.md) | [patterns.md](patterns.md) | [cheatsheet.md](cheatsheet.md)

## Scope & Limits
Built from the official FOSDEM 2026 WebVTT transcript (CC BY 4.0, 7,235 words, 411 cues) without a visual pass; slides, QR codes, diff screenshots, and linked tutorial URLs are not captured. Auto-caption errors confirmed by context (for example, "Tatonic Flow" → Atomic Flow, "purchases" → patchsets) were corrected; one unclear database name is flagged `(sp?)`.

Source work licensed under [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/) by Vladislav Shpilevoy / FOSDEM 2026. This file is named `SKILL.example.md` inside the repository so agent loaders do not register it as an active skill.
