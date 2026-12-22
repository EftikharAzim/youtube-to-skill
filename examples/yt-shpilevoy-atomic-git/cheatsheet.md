# Cheatsheet

## Should You Use Atomic Flow?
| Repo type | Use strict Atomic Flow? | Why |
|---|---|---|
| Enterprise (storage + CI hooks) | Usually no | Processes rarely reward history hygiene (4:15–5:01, 40:54–41:13) |
| Startup (rapid throwaway code) | Usually no | Extra procedure slows small teams throwing code away (5:06–5:39) |
| Product / Open Source (years+, costly bugs) | Yes, incrementally | Clean history speeds reviews and cuts incident triage (5:39–6:27, 40:54–41:38) |

## Choosing an Integration Method
| Method | Linear history | Keeps per-commit atomicity | Conflict handling | CI tests exact merged tree |
|---|---|---|---|---|
| Merge commit on outdated branch | No | No | All at once in merge commit | Only if you merge main in first (2 merge commits) |
| Squash merge | Yes | No (collapses PR to 1 commit) | On branch before merge | Yes |
| Rebase + fast-forward | Yes | Yes | Per small commit | Yes |

## Decision Rules
- **If the rationale only matters for the change review** (e.g., compiler quirk), put it in the commit message instead of cluttering source code (17:56–18:25).
- **If a commit mixes a file move with a behavior edit**, split the unchanged move into its own preceding commit (22:49–23:24).
- **If you feel tempted to patch extra spots "just in case"**, stop, write a test for the real bug, and keep only the minimal fix (15:57–16:14).
- **If your commit message narrates the diff**, delete the narration and write *why* the change is needed plus the ticket link (11:03–11:30, 15:18–15:29).
- **If your team resists rebasing**, start with atomic commits alone, or adopt squash merges first for linearity, then introduce `git rebase -i` later (1:53–2:09, 23:31–23:45, 30:32–31:04).

## Reported Numbers (Speaker + Informal Survey)
- Author time cost: ~10% median dev time, <30 min/task overall, **1–5 min/task** once practiced (40:08–40:33).
- Review speed after switching: **1.5×–5× faster** across surveyed teammates (41:13–41:38).
- Reviewers inspecting individual commits when clean: **>70%** (41:46–42:00).
- Example single-PR commit size ceiling in a 2,400-line feature: **≤350 lines/commit** (22:26–22:41).
