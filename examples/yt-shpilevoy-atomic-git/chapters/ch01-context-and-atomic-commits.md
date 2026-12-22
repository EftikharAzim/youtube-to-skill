# Chapter 1: Context and Atomic Commits

## Core Idea
Strict Git discipline pays off in long-lived, high-stakes product and open-source repositories where authors leave and mistakes are expensive. Its core unit is the atomic commit: small, self-sufficient, and written to explain *why* rather than *what*.
**Watch**: https://video.fosdem.org/2026/janson/3VNNBK-efficient-git-for-high-stakes.av1.webm#t=0s

## Frameworks Introduced
- **Three project categories** (4:15–6:44): Match Git rules to the repo's reality.
  - *Enterprise*: large, often closed-source codebases where Git acts as distributed storage for hooks and CI/CD; teams rarely prioritize history readability.
  - *Startup*: small teams moving fast and discarding code frequently; strict commit hygiene rarely pays back.
  - *Product / Open Source*: mid-size teams, commits arriving hourly rather than per second, lifetimes measured in years or decades, high financial and reputational cost per bug. Atomic Flow targets this category.
- **Code is the only source of truth** (9:23–10:15): Teammates retire, burn out, go on vacation, or recall behavior inaccurately. Keep code maintainable and keep history clear enough to trace evolution without asking authors.
- **Atomic commits** (10:49–13:42): A commit is atomic when it is self-sufficient, brings standalone value, cannot lose any piece without breaking, and needs nothing added to stay stable. It answers *why* the change happened, not *what* lines changed.
- **Commits as functions** (13:50–14:29): Treat every commit like a well-designed function. Old codebase = input, diff = body, commit title and message = function name and contract, new codebase = output. Keep it small, single-purpose, and readable from its name.

## Key Concepts
- **High-stakes context** (6:58–9:16): Legacy C/C++ codebases (hundreds of thousands to millions of lines, 20+ years old, mixed language standards, missing original authors) where adding 1 byte to a struct can balloon cluster memory by hundreds of gigabytes, or adding 100 µs–1 ms on a hot path can cost tens of thousands of euros per day.
- **"Why, not what"** (11:03–11:30): The diff already shows *what* changed. Narrating *what* in commit messages or comments (as LLM-generated comments often do) wastes space; record *why* the change is needed, how the bug happened, and how it was missed.
- **Ticket references** (15:18–15:29): Include the issue/ticket ID so future readers can look up older discussion and failed attempts if commit prose is not enough.

## Anti-patterns
- **Mixing unrelated changes into one large commit** (12:23–12:51): Burying a 2-line change inside a 1,000-line commit containing moves, features, and unrelated fixes breaks fast root-cause diagnosis.
- **Vague titles and empty messages** (15:35–15:57): A rejected commit titled simply `fix` with an empty body gives reviewers no clue whether it fixes a crash, regression, or logic bug.
- **Speculative shotgun fixes** (15:57–16:14): Hacking the same fix into extra places "just in case" instead of writing a test inflates a 10–11 line real fix into unnecessary risk.

## Worked Example
The speaker compares two versions of a crash-fix commit (14:29–16:14; exact commit diffs not captured because no visual pass was run):
- **Rejected version**: 15 lines across multiple speculative spots, no test, vague title, empty commit body.
- **Accepted version**: 11 lines of functional change fixing one crash, clear title naming the crash, two paragraphs explaining *why* it occurred and how it was missed, plus a ticket link.
A second example (17:48–18:25) shows a 1-line compiler-fix commit with a 21-line commit message explaining why newer compilers missed the bug and older ones failed to compile — put in the commit message rather than a code comment because the rationale belonged to the change review.

## Key Takeaways
1. Classify your repo as Enterprise, Startup, or Product/OSS before enforcing history rules (4:15–6:44).
2. Write commit messages for the *why* and include the ticket ID when extra history helps (11:03–11:30, 15:18–15:29).
3. In the speaker's experience, reading the latest small commit on a buggy function reveals the bug in ~90% of cases (11:44–12:07).
4. Keep every commit independently buildable, understandable, and single-purpose — like a function (13:50–14:29).
5. Replace speculative extra patches with a focused test and the smallest verified fix (15:57–16:14).

## Connects To
- **Ch 2**: Organizing multiple atomic commits into one reviewable patchset. | **Ch 3**: Keeping atomic commits intact on a linear main branch.
