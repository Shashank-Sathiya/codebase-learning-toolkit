# Codebase Learning Toolkit for Claude Code

Skills and subagents for **learning an unfamiliar codebase** with Claude Code
and then contributing to it responsibly. Built and tested on
[ollama/ollama](https://github.com/ollama/ollama) (Go, ~1,700 files, 6,000+ commits).

| | Name | Kind | What it gives you |
|---|---|---|---|
| a | [`code-to-spec`](skills/code-to-spec/SKILL.md) | skill | `SPEC.md` overview of a repo, every claim cited `file:line` |
| b | [`code-qa`](skills/code-qa/SKILL.md) | skill | Answers with citations to code, docs and git history (commits/PRs) |
| c | [`code-visualize`](skills/code-visualize/SKILL.md) | skill + scripts | Interactive package dependency graph, layer diagram, type diagram, churn heatmap |
| d | [`guided-tour`](skills/guided-tour/SKILL.md) | skill + builder | Self-contained interactive HTML tour with real excerpts and check-yourself questions |
| e | [`path-trace`](skills/path-trace/SKILL.md) | skill | `trace.json` + Mermaid sequence diagram + clickable HTML trace for "what happens when…" |
| f | [`git-archaeology`](skills/git-archaeology/SKILL.md) | skill | "Why is this code here?" timeline from `git log -L`, blame and PRs; churn maps |
| g | [`pretest-builder`](skills/pretest-builder/SKILL.md) | skill | Staged spec → blueprint → test → answer key → pre/post scoring |
| — | [`spec-extractor`](agents/spec-extractor.md) | subagent | Writes a cited spec for one area in its own context (run many in parallel) |
| — | [`code-tracer`](agents/code-tracer.md) | subagent | Runs a long path trace off the main context and returns the hop list |
| — | [`convention-checker`](agents/convention-checker.md) | subagent | Finds a project's written and implicit conventions; audits your diff against them |
| — | [`impact-analyzer`](agents/impact-analyzer.md) | subagent | Blast radius, compatibility and test evidence for a change → `IMPACT.md` |

**Skill or subagent?** Skills are recipes the *current* conversation follows
(you see the work and can steer it). Subagents are specialists that run in a
*separate context window* and hand back a result. Here, anything that reads
dozens of files to produce a single artifact (per-area specs, long traces,
convention audits, impact reports) is a subagent, so the main conversation
stays clean. Anything you want to interact with (Q&A, tours, visualizing)
is a skill.

## Install

Requirements: Claude Code, git, Python 3.9+ (stdlib only). `gh` is optional,
for PR lookups in `code-qa` / `git-archaeology`.

```sh
git clone <this repo> codebase-learning-toolkit
./codebase-learning-toolkit/install.sh /path/to/target-repo   # project scope (adds .claude/ to .git/info/exclude)
# or
./codebase-learning-toolkit/install.sh --user                 # all projects (~/.claude)
```

Start Claude Code **from the target repo** after installing. Subagents in
`.claude/agents/` are only registered when a session starts.

## Usage examples

```text
/code-to-spec                                     → SPEC.md
/code-qa how does the server decide to unload a model?
/code-visualize                                   → viz/deps.html, viz/layers.md, viz/types.md
/guided-tour for a new contributor who knows Go   → tour/tour.html
/path-trace what happens when I run `ollama run llama3 "hi"`?
/git-archaeology why does ShowHandler build the response this way? (server/routes.go)
/pretest-builder                                  → test/test.md + answer key
"Use the impact-analyzer agent on my branch"      → impact/IMPACT.md
"Use the convention-checker agent on my diff"
```

Scripts can be run on their own:

```sh
python skills/code-visualize/scripts/dep_graph.py <repo> --out viz/
python skills/code-visualize/scripts/churn_chart.py <repo> server --since 2025-01-01 --out viz/churn.html
python skills/code-visualize/scripts/trace_to_html.py traces/x/trace.json --repo <repo>
python skills/guided-tour/build_tour.py tour/tour.json --repo <repo>
```

When running them against a repo you don't trust, use `python -I` and keep
the toolkit outside that repo.

See [docs/DESIGN.md](docs/DESIGN.md) for how these were designed and tested,
and [docs/examples/](docs/examples/README.md) for real outputs of every tool on ollama.

## License
MIT
