# Glossary

**Atomic commit** — A small, self-sufficient commit that delivers one logical unit of change, explains *why* it was made, needs nothing added to stay stable, and cannot lose a piece without breaking (ch 1, 10:49–13:42).

**Atomic Flow** — A four-part Git workflow for long-lived, high-stakes projects combining atomic commits, patchsets, linear main history, and interactive rebase (ch 1, 10:27; ch 4, 43:34).

**Enterprise project** — A large, usually closed-source codebase using Git mainly as distributed storage wired to CI/CD hooks, where history readability is rarely prioritized (ch 1, 4:15–5:01).

**Fast-forward merge** — Advancing a branch pointer directly onto rebased commits with no merge commit and no conflict resolution commit (ch 3, 31:20–31:47).

**`git bisect`** — Binary search across commits between two known states (e.g., release tags or commits on a dev branch) to locate the exact commit that introduced a bug or regression (ch 3, 25:59–26:26, 35:43–36:05).

**`git blame`** — Inspecting the commit that last modified a line of code to recover *why* it exists and find related ticket links (ch 3, 35:04–35:35).

**`git rebase -i`** — Interactive rebase: reapplying a branch onto itself (or another base) using an editable plan to reorder, squash, reword, insert, or drop commits (ch 3, 37:33–38:48).

**`git revert`** — Creating a new commit that undoes an earlier commit; clean atomic history enables conflict-free reverts months or years later (ch 3, 33:59–34:27).

**GitFlow** — A comprehensive Git workflow prescribing branching, releases, and merges together, often applied inconsistently across teams (ch 4, 44:20–44:24).

**High-stakes project** — A codebase where bugs carry heavy financial or reputational cost, such as high-load systems where 1 byte per struct or 100 µs on a hot path causes major impact (ch 1, 6:12–6:27, 8:32–9:16).

**Linear history** — A main branch represented as a single sequence of commits without intersecting conflict-merge branches (ch 3, 23:55–24:53).

**Merge commit** — A commit joining two divergent branches; when resolving conflicts on an outdated branch, it breaks atomicity and can create an untested combined tree (ch 3, 28:19–30:24).

**OneFlow** — Workflow created by Adam Ruka (sp?) aimed at avoiding merge commits with simple branching and release rules, often using squash merges (ch 4, 43:48–44:14).

**Patchset (change list)** — An ordered stack of atomic commits in one merge request, typically placing preparatory refactoring before small functional changes (ch 2, 18:30–20:55).

**Preparatory refactoring** — Non-behavioral commits (file moves, global renames, adding flags defaulting to `false`) separated before functional commits to keep diffs easy to review (ch 2, 19:23–20:36).

**Product / Open Source project** — A long-lived codebase maintained by a mid-size team where clean history repays effort through safer reviews, reverts, and debugging (ch 1, 5:39–6:27).

**Squash merge** — Collapsing a branch's commits into one commit on main to keep history linear at the cost of per-commit atomicity (ch 3, 30:32–31:04).

**Startup project** — A small, fast-moving codebase where code is frequently discarded and heavy Git history rules add unnecessary overhead (ch 1, 5:06–5:39).

**Transferable commit** — An atomic commit clean enough to cherry-pick cleanly onto older long-lived maintenance branches, including via CI bots (ch 3, 26:32–27:20).
