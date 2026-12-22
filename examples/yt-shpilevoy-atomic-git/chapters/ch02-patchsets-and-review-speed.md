# Chapter 2: Patchsets and Review Speed

## Core Idea
Most non-trivial changes cannot stay in one atomic commit without becoming giant. Split them into a patchset: preparatory refactoring commits first, small functional atomic commits last.
**Watch**: https://video.fosdem.org/2026/janson/3VNNBK-efficient-git-for-high-stakes.av1.webm#t=1110s

## Frameworks Introduced
- **Patchsets (change lists)** (18:30–20:55): Organize any non-trivial merge request as an ordered stack of atomic commits reviewed one by one.
  - *When to use*: Any task that needs cleanup, renames, file moves, or plumbing before the real behavioral change.
  - *How*: Put pure structural preparation in early commits (moving code unchanged, global renames, adding a parameter/flag and passing `false` everywhere). Put the actual functional change in small trailing commits (e.g., flipping the flag to `true` where needed).
- **Separate refactoring noise from behavior** (19:59–21:00): A 5,000-line pure code move or 1,000-line rename takes little mental effort when isolated — reviewers verify filenames/intent and skim past it. Once separated, reviewers spend their attention on the small functional commits where real bugs hide.

## Key Concepts
- **Self-review as first reviewer** (17:34–17:40): Clean patchsets help you catch your own mistakes before submitting a merge request to teammates.
- **Per-commit tests** (16:59–17:12): When one bug manifests in several unrelated places, fix each place in its own commit alongside its test so every commit stays reviewable and deployable.

## Anti-patterns
- **Dumping review-round fixes as chronological noise commits** (21:41–22:06): Commit sequences like `address MR comments`, `review fixes`, and `WIP` force reviewers to read the entire combined diff at once instead of clean logical steps.
- **Combining large code moves with logic edits** (22:49–23:24): Mixing unchanged moved code with behavioral changes hides bugs in thousands of lines of diff noise.

## Worked Example
Three real merge requests cited by the speaker (exact diffs on slides not captured without visual pass):
1. **7-place bugfix** (16:26–17:34, 21:09–21:31): 15 commits averaging ~50 lines each — 8 preparatory refactoring/benchmark commits plus 7 functional commits (each with a test). Kept review fast instead of a 1,000+ line single diff.
2. **Large multi-month feature** (22:06–22:41): 25 commits, ~2,400 lines without tests (~twice that with tests). Every commit stayed at or below 350 lines, with over half as preparatory refactoring.
3. **3,300-line C merge request** (22:49–23:24): Initially submitted as 1 commit; split on reviewer request into 14 commits — one 2,500-line pure move (reviewed in ~1 minute) plus 13 small functional commits that exposed several bugs during review.

## Key Takeaways
1. Stop assuming one PR equals one commit; non-trivial work usually needs a patchset (18:30–18:41).
2. Isolate pure file moves and renames in their own commits so reviewers skim them safely (20:11–20:36).
3. Introduce plumbing flags defaulting to `false` in one commit, then switch callers to `true` in a separate functional commit (19:35–19:51).
4. Cap functional commits so a reviewer can hold each change in working memory — in the speaker's large example, max 350 lines (22:26–22:41).
5. Even a multi-thousand-line change becomes reviewable once refactoring noise is separated from logic (22:49–23:24).

## Connects To
- **Ch 1**: Each commit in the patchset still follows atomic commit rules. | **Ch 3**: Use `git rebase -i` to turn messy WIP commits into this clean patchset before review.
