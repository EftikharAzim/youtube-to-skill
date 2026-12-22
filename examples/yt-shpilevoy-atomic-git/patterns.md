# Patterns

## Commits as Functions
**When to use**: Writing or reviewing any single commit in a long-lived repo (ch 1, 13:50–14:29).
**How**: Check that the old repo state is the input, the diff is a small single-purpose body, the title names the change clearly (crash fix vs perf vs logic), and the body records *why* plus any ticket ID (14:57–15:29).
**Trade-offs**: Adds a few minutes of commit-message editing; removes guesswork during `git blame` and production triage.

## Refactor-First Patchset
**When to use**: Any non-trivial merge request that touches surrounding code before changing behavior (ch 2, 18:30–20:55).
**How**: Put unchanged file moves, global renames, and plumbing parameters (defaulting to `false`) in early commits. Put the actual behavioral edits in small trailing commits (with tests per commit, 16:59–17:12).
**Trade-offs**: More commits per PR; cuts reviewer cognitive load so reviewers skim large moves in ~1 minute and catch bugs in the small logic commits (22:49–23:24).

## Rebase + Fast-Forward Integration
**When to use**: Merging a branch that fell behind main while keeping history bisectable and atomic (ch 3, 31:04–31:47).
**How**: Rebase the feature branch onto latest main, resolve conflicts individually per small commit, let CI run on the exact resulting tree, then fast-forward main.
**Trade-offs**: Requires team comfort with `git rebase`; preserves exact commit order, CI guarantees, clean `git bisect`, and conflict-free reverts.

## Automated Backport Cherry-Pick
**When to use**: Maintaining multiple long-lived release branches alongside main (ch 3, 26:32–27:20).
**How**: Land atomic fixes on main first. Label the change with a backport version tag so CI cherry-picks the commit onto target release branches and merges automatically when green.
**Trade-offs**: Depends on commits staying small and self-contained; fails with conflicts if commits bundle unrelated changes.

## Local Branch Cleanup with `git rebase -i`
**When to use**: Turning messy WIP/fixup commits into a reviewable patchset before requesting review (ch 3, 36:56–39:21).
**How**: Rebase the branch onto itself (or its target base) with `git rebase -i`, then reorder, squash, reword, insert missing commits, or drop obsolete commits.
**Trade-offs**: Rewrites unmerged branch history (use only on your development branch); avoids polluting main with `WIP` and `address MR comments` commits.
