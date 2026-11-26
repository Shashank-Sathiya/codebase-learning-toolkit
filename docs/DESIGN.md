# How the toolkit was designed (and what didn't work)

This is a running log, kept as the tools were built and used on
`ollama/ollama` @ `b207a5a3` (2026-11-25).

## Design principles (decided up front)

1. **Everything cites `file:line`.** A summary you can't check is a summary
   you can't learn from. Every skill and subagent has a verification step:
   re-open a sample of its own citations before finishing.
2. **Code is ground truth; docs are intent; git history is the "why".**
   The `code-qa` skill searches in that order and labels each source.
3. **Skill vs subagent by context cost.** Work that reads many files to
   produce one artifact goes to a subagent (separate context window). Work
   the learner wants to steer interactively is a skill.
4. **Real excerpts only.** Tours and traces store line ranges, and scripts
   pull the text from the repo. The model never re-types code, so excerpts
   can't be hallucinated. The builder warns about empty or missing ranges.
5. **No toolchain needed to visualize.** The dependency graph parses imports
   with regexes (Go/Python/JS) so it runs on a machine without Go.

## Iteration log

| # | Attempt | Result | Change |
|---|---|---|---|
| 1 | `git clone --filter=blob:none` into the session folder (Windows) | **Failed**: `Filename too long` on a pack file | Clone with `-c core.longpaths=true`. Documented in README. |
| 2 | `dep_graph.py` first run | Parsed correctly (127 packages, 474 edges; `api` most imported, 39 importers), but **the HTML force layout blew up**: nodes flew off-screen and only edges were visible | The spring force grew with distance squared. Rewrote it as damped springs with a velocity cap and cooling. Run 300 layout steps before the first paint, then auto-fit. |
| 3 | Second render | Stable, but 10 packages with no internal imports drifted to the edges and the auto-fit zoomed out to a speck | Leave isolated packages out of the layout and list them in the sidebar. Cap repulsion distance and fit to the 3rd–97th percentile. |
| 4 | Third render | **Worked**: two visible clusters (main Go server vs `mlxrunner`). Clicking `api` shows 6 imports and 39 importers. | — |
| 5 | Calling the `spec-extractor` subagent by name in the same session that created it | **Not available**. Claude Code registers `.claude/agents/*.md` at session start. | Run the general-purpose agent with the instruction "read `agents/spec-extractor.md` and follow it exactly". Same behavior, same output format. README now says to restart Claude Code after installing. |
| 6 | 8 spec-extractor runs in parallel, one per area (Sonnet, about 2–3.5 min each, 14–24 tool calls) | **Worked**: 8 specs of 130–250 lines with 12–13 quiz facts each. Each agent listed what it did **not** read and marked approximate citations with `~`. That's the honesty we wanted. | Spot-checked 25 citations used in the answer key: 24 were exact and 1 was off by 8 lines (`server/create.go:50` should be `:42`). Lesson: `~` citations must be re-verified before reuse. That rule is now in pretest-builder Stage 4. |
| 7 | Two agents tried to write their spec with a bash heredoc | The heredoc failed (quoting and long paths on Windows). Both fell back to the Write tool on their own. | spec-extractor already lists `Write` in its tools. No change needed. |
| 8 | Pilot of the pre-test on an AI test-taker (Haiku, no repo access) | **Ceiling effect:** 30/30 on v1. Item analysis showed two problems. The questions were general enough to answer from public knowledge of Ollama, and the correct answers were almost all B or C, never A. | Added 8 repo-specific questions (Part H). Shuffled every option list with a fixed seed (v3), which spread the keys to 10 A, 7 B, 5 C, 5 D. Kept v1/v2 files for transparency. Added "pilot with an AI taker, check the answer-letter distribution" to pretest-builder. |
| 9 | git-archaeology on a blobless clone | `git log -L` and `-S` fetched blobs over the network one by one. A network drop gave `fatal: could not fetch … from promisor remote` and a 5-minute timeout. | `git fetch --refetch` with the filter removed (about 100 MB) turned the same queries into seconds. The skill now says to use a full clone. |
| 10 | Issue-finder agent (search the backlog for unclaimed, small bugs) | Useful but sobering: 279 open bug issues, and nearly every small Go bug already had one or more open PRs. It also found that the student's own 2025 PR (#10520) targets an issue that main has since fixed. | Recorded in the contribution decision. The skill set needs a "check for duplicate work" step before coding (added to convention-checker). |
| 11 | Validation harness for the fix: 8M inputs, comparing the original code, our fix and PR #19500 | **Caught a regression in our first fix.** Values of 1,000B and up lost their decimal (`3212.8B` became `3213B`). The unit tests passed because no table case was above 1000B. | Fixed, and added a `3212.8B` table case. Lesson: differential and invariant testing finds what example-based tests miss. Recommended in impact-analyzer. |
| 12 | convention-checker on the diff | No must-fix items. Two nits: an issue number in a test comment is unusual here, and a cryptic comment. | Both applied. golangci-lint was not installed, so lint was a manual review, which the agent said explicitly. |

_(Log complete as of 2026-11-26.)_

## How we know a tool works (success criteria)

| Tool | Check |
|---|---|
| code-to-spec / spec-extractor | Random sample of 5 citations re-opened: line points at the claimed code |
| code-qa | Answer checked against the code by hand. Confidence rating matches what was verified. |
| code-visualize | 5 random edges match real `import` statements. The page renders and is usable (screenshots in examples). |
| guided-tour | Builder reports 0 warnings. Every stop's excerpt starts where its narration says. |
| path-trace | Every 3rd hop re-opened. The trace agrees with an independent manual reading. |
| git-archaeology | Commit SHAs resolve. PR numbers match commit subjects. |
| pretest-builder | Every answer-key citation re-opened. The learner's pre to post score change is measured. |
| convention-checker / impact-analyzer | Findings checked against CONTRIBUTING and the actual diff. Tests actually run, not claimed. |
