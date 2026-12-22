# Chapter 4: Survey Findings and Trade-offs

## Core Idea
An informal practitioner survey across roles and company types reported modest cleanup cost (1–5 minutes per task once practiced) and faster reviews (1.5×–5×), while confirming Atomic Flow fits Product/OSS repos better than Enterprise or Startup workflows.
**Watch**: https://video.fosdem.org/2026/janson/3VNNBK-efficient-git-for-high-stakes.av1.webm#t=2366s

## Frameworks Introduced
- **Atomic Flow vs OneFlow vs GitFlow** (43:34–44:24):
  - *Atomic Flow*: Focuses on commit atomicity, patchsets, linear history, and reviewability. Intentionally leaves branching topology and release procedures unspecified.
  - *OneFlow* (Adam Ruka (sp?)): Inspired Atomic Flow by rejecting merge commits; focuses on simple branching structure and release handling, often preferring squash.
  - *GitFlow*: Prescribes almost everything at once, which is why teams implement it differently everywhere.

## Key Concepts
- **Informal survey scope** (39:26–40:00): Subjective opinion survey (not controlled latency/RPS benchmarking) spanning juniors through multiple CTOs, across open-source and closed-source Enterprise, Startup, and Product teams. Median answers are reported; exact respondent count was not stated in the audio.
- **Cost of Atomic Flow** (40:00–40:33): Median reported time spent on rebasing and polishing commits was ~10% of dev time, or under 30 minutes per task. Experienced practitioners reported 1–5 minutes per task depending on change size.
- **Perceived value by repo type** (40:54–41:13): High value for Product/OSS repositories; much lower value for Enterprise and Startup contexts — matching the speaker's upfront categorization.
- **Review speed and style** (41:13–42:00): On a team that switched from the old workflow to Atomic Flow, every respondent reported faster reviews, quantified at 1.5×–5× faster. Over 70% of respondents prefer reviewing individual commits (either before or after skimming the full diff) when commits are clean.
- **History tool usage** (42:00–42:48): Respondents overwhelmingly preferred linear history when given a choice, reported using `git blame` and `git bisect` daily or weekly, and several unrelated respondents independently used the word "hate" to describe merge commits.

## Anti-patterns
- **Treating one Git workflow as universal dogma** (1:22–2:09, 43:34–44:24): Forcing strict patchset and rebase rules on a short-lived prototype or locked-down enterprise repo adds friction without payoff; cherry-pick only the parts that fit.
- **Over-prescribing branch topology inside your commit standard** (44:01–44:24): Trying to bundle commit hygiene, release branching, and deployment rules into one rigid framework causes inconsistent adoption.

## Key Takeaways
1. Expect under 30 minutes per task while learning Atomic Flow, dropping to ~1–5 minutes per task with practice (40:08–40:33).
2. Clean patchsets trade a few minutes of author effort for 1.5×–5× faster, higher-quality reviews (40:33–40:54, 41:13–41:38).
3. Over 70% of surveyed reviewers inspect individual commits when those commits are clean (41:46–42:00).
4. Adopt Atomic Flow pieces incrementally — atomic commits alone already help before adopting patchsets or linear history (1:53–2:15, 23:31–23:45).
5. Pair Atomic Flow (commit/history hygiene) with a separate branching/release rule if your team needs one (43:34–44:24).

## Connects To
- **Ch 1**: Confirms the Enterprise/Startup/Product split predicts where Atomic Flow delivers value. | **Ch 2 & Ch 3**: Connects review speed and linear-history preferences back to patchsets and rebase.
