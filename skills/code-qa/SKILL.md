---
name: code-qa
description: Answer a question about how a codebase works with citations to exact files and lines, drawing on the source, the README/docs, and git history (commits, PR numbers, blame). Use when the user asks "how does X work", "where is Y handled", "why does Z happen", or any question about a repository's behavior that should be grounded in evidence.
---

# code-qa

Answer questions about a repository so that **every sentence can be checked**.

## Answer format

```markdown
**Answer:** <2–4 sentence direct answer>

**Evidence**
1. `server/routes.go:1123-1140` — <what these lines show>
2. `api/types.go:88` — <...>
3. commit `a1b2c3d` (2024-05-02, #4410) "server: ..." — <why it was added>
4. `docs/api.md:210` — <what the docs say>

**Confidence:** high | medium | low — <one line on what would raise it>
**Not checked:** <anything you did not verify, e.g. runtime behavior>
```

## Procedure

1. **Restate the question** as something checkable ("Which function decides
   X, and under what conditions?"). If ambiguous, pick the most likely reading
   and say so.
2. **Search code first** with Grep for identifiers, error strings, route
   paths, env var names, CLI flags from the question. Search docs second
   (`README*`, `docs/`). Docs describe intent; code is ground truth.
3. **Read the hits**, not just grep lines — open ±30 lines around each match
   and follow calls one or two levels until the behavior is explained.
4. **Consult history when the question is "why" or "since when"**:
   - `git log -S'<identifier>' --oneline -- <path>` (when it appeared)
   - `git log -L<start>,<end>:<file> --oneline` (how a range evolved)
   - `git blame -L<start>,<end> <file>` then `git show <sha> --stat`
   - PR numbers in subjects like `(#1234)` can be opened with
     `gh pr view 1234 --repo <owner>/<repo>` for the discussion.
5. **Cite precisely.** Line numbers must come from a file you actually opened
   in this session. Include the commit SHA you read at
   (`git rev-parse --short HEAD`) once at the top.
6. **Self-check**: re-open the two most important citations and confirm the
   line numbers. Say "I could not find…" rather than guessing.

## Don'ts
- Don't answer from general knowledge of similar projects without marking it.
- Don't cite a file you only saw in a grep listing.
- Don't paste large code blocks; cite and summarize (≤10 lines quoted).
