# Chapter 3: Linear History and Interactive Rebase

## Core Idea
Keep the main branch a single line of green, atomic commits by rebasing before fast-forward merging, and use `git rebase -i` on development branches to clean WIP noise before review.
**Watch**: https://video.fosdem.org/2026/janson/3VNNBK-efficient-git-for-high-stakes.av1.webm#t=1411s

## Frameworks Introduced
- **Linear history on main** (23:55–27:53): Still use development branches for work, but make the main branch a single line (no intersecting conflict-merge graphs). Empty non-conflict merge commits on the line (for example, on releases) are acceptable if a team wants them (24:49–24:53, 32:44–32:56).
  - *Benefits*: Exact chronological application order (25:06–25:45), every commit compiles and passes tests for `git bisect` across production releases (25:53–26:26), transferable commits for cherry-pick backports (26:32–27:20), and lower cognitive load (27:28–27:53).
- **Rebase + fast-forward merge vs squash vs merge commit** (28:00–31:47):
  - *Merge commit (on outdated branch)*: Keeps outdated base commits in history, dumps all conflict fixes together into one merge commit (breaking atomicity), and can produce an untested combined tree even when both source branches had green CI (28:19–30:24).
  - *Squash merge*: Simple linear history (built into GitHub/GitLab), but trades away per-commit atomicity (30:32–31:04).
  - *Rebase + fast-forward*: Reapplies branch commits onto latest main, resolves conflicts per small commit, tests the exact final tree, and merges cleanly with no merge commit (31:04–31:47).
- **Interactive rebase (`git rebase -i`)** (36:44–39:21): Rebase does not only move onto another branch — you can rebase your branch onto itself to edit the commit plan in your editor: reorder lines, `squash`, reword messages, stop between commits to insert one, or drop dead commits.

## Key Concepts
- **Transferable commits & automated backports** (26:32–27:20): In an open-source repo with multiple long-lived maintenance branches, atomic commits land on main first and a GitHub CI bot cherry-picks tagged commits (`Backport version`) onto older release branches automatically when CI stays green.
- **Clickable commit-hash storytelling** (34:27–35:04): Commits regularly reference older commit hashes to explain why a fix follows an earlier attempt. Hosts like GitHub/GitLab link those hashes so readers trace a feature or bug across years.
- **Cross-VCS portability** (36:05–36:38): Even teams using Perforce (without Git-style branching) use bisect/blame equivalents daily across 100+ developers because the underlying history principles still apply.

## Anti-patterns
- **Merging an outdated branch into main without re-testing the combined state** (29:45–30:24): Two green branches can merge into a broken tree that never ran CI.
- **Resolving all conflicts at once inside a single merge commit** (28:51–29:45): Earlier commits stop being self-sufficient because they depend on conflict fixes stored only in the later merge commit.
- **Submitting raw WIP branches without interactive cleanup** (36:56–37:27): Leaving `formatting`, `fix part 1`, and `WIP` commits in history hides intent; clean them locally before review.

## Worked Example
Real outcomes reported across three projects (33:27–36:05):
1. **Database project (`trample (sp?) database`)** (33:40–34:27): 15 clean, conflict-free `git revert` calls in the previous 4 years — including reverting year-old commits or deprecated features directly to production.
2. **Main job (20+ year legacy codebase)** (35:04–36:05): Daily `git blame` on untouched 10-year-old functions (hoping for a ticket number) and on fresh code; two production performance regressions isolated and reverted quickly with `git bisect` + `git revert`. Developers also bisect their own development branches before opening a review.
3. **Team adoption story** (31:54–33:27): A team that initially resisted moving off tangled merge-commit graphs switched to linear development history between release merges and reported not wanting to go back.

## Key Takeaways
1. Keep development branches, but keep the main branch linear (24:22–24:53).
2. Rebase outdated branches before merging so conflicts are fixed per small commit and CI runs on the exact final state (29:20–31:47).
3. Use squash merge as a low-friction fallback if your team is not ready for rebase, accepting reduced atomicity (30:32–31:04).
4. Make commits clean enough to support `git bisect`, single-commit `git revert`, and automated backport cherry-picks (25:53–27:20, 33:59–34:27).
5. Learn `git rebase -i` to reorder, squash, reword, insert, or drop commits on your own branch before opening a review (37:33–38:48).

## Connects To
- **Ch 2**: Interactive rebase is how you assemble a clean patchset. | **Ch 4**: Practitioner survey ratings on linear history, rebase cost, and merge commits.
