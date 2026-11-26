---
name: git-archaeology
description: Explain why a section of code exists and how it evolved, using git blame, git log -L, pickaxe search and linked PRs/issues, and optionally visualize the history of that section as a timeline. Use when the user asks "why is this here", "when/why was this added", "who changed this and why", "history of this function", or wants to visualize churn for a file or directory.
---

# git-archaeology

Two modes: **explain a section** and **map churn**.

## Mode 1 — explain a section (`file` + line range or symbol)

1. Resolve the range. For a symbol, Grep for its definition and take the
   function's line range.
2. `git log -L<start>,<end>:<file> --format='%h|%ad|%an|%s' --date=short`
   — every commit that touched those lines, oldest change last.
   (For a function in Go/C/Python you can use `-L:<funcname>:<file>`.)
3. For the **origin** commit (the oldest one) and any commit whose subject
   suggests a behavior change (fix, revert, "handle", "avoid", "support"):
   `git show <sha> --stat` and read the message body.
4. If the subject has `(#NNNN)`, fetch context:
   `gh pr view NNNN --repo <owner>/<repo> --json title,body,url` and, if the
   PR body references an issue, `gh issue view <n> --json title,body`.
   (Requires network; skip gracefully if unavailable and say so.)
5. Write `history/<slug>.md`:

```markdown
# Why does `<symbol>` look like this?
_Range: file:start-end at <HEAD sha>_

## Short answer
<2–3 sentences: the problem it solves, introduced when, by which change>

## Timeline
| Date | Commit | PR | Change to this range | Reason (from msg/PR) |

## Mermaid timeline
```mermaid
timeline
  title <symbol>
  2023-08 : a1b2c3d added (#123) — initial impl
  2024-02 : d4e5f6a fix race (#456)
```

## Lines today, annotated
<for each logical block: lines, which commit introduced it, why>
```

## Mode 2 — map churn (directory or file)

1. `git log --since=<window> --format='%h|%ad' --date=short --name-only -- <path>`
   and aggregate commits-per-file and commits-per-month.
2. Report the top 10 hottest files, the authorship spread
   (`git shortlog -sn -- <path>`), and recent large commits.
3. Optional chart: run
   `python <toolkit>/skills/code-visualize/scripts/churn_chart.py <repo> <path>`
   which writes `churn.html` (heatmap of file × month).

## Notes
- **Use a full clone.** A blobless or partial clone fetches each old blob over
  the network during `log -L`/`-S`. That is very slow and fails if the network
  drops. Convert one with: `git config --unset remote.origin.partialclonefilter;
  git config remote.origin.promisor false; git fetch --refetch origin`.
- Distinguish **moves/reformatting** from real changes (`git log -L` follows
  content; use `git blame -w -M -C` to see through whitespace and moves).
