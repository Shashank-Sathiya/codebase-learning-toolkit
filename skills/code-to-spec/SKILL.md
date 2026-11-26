---
name: code-to-spec
description: Turn a codebase (or one package/directory of it) into a Markdown specification that gives an overview of the project — purpose, architecture, components, data flow, public interfaces, build/test, and where to start reading. Use when the user asks for an overview, spec, architecture summary, "what does this repo do", or onboarding notes for a codebase.
---

# code-to-spec

Produce `SPEC.md` (whole repo) or `specs/<area>.md` (one area) that a new
contributor could read in 10 minutes and come away with a correct mental model.

## Rules

- **Every claim cites evidence** as `path/to/file.go:LINE` (or a line range).
  If you cannot cite it, either go read the code or mark it `(unverified)`.
- Describe what the code **does**, not what the README hopes it does. When the
  README and code disagree, say so.
- Prefer the repo's own vocabulary (type names, package names, CLI verbs).
- Stay at overview altitude: no line-by-line narration. Depth goes in
  per-area specs, not the top-level one.

## Procedure

1. **Orient (≤10 tool calls).** Read `README*`, `CONTRIBUTING*`, `AGENTS.md` /
   `CLAUDE.md`, the build manifest (`go.mod`, `package.json`,
   `pyproject.toml`, `Cargo.toml`, `CMakeLists.txt`), and list top-level
   directories with a file count each:
   `git ls-files | cut -d/ -f1 | sort | uniq -c | sort -rn`.
2. **Find entry points.** `main` functions, CLI command tables, HTTP route
   registration, exported library roots. Grep for them
   (e.g. `func main(`, `cobra.Command`, `router.(GET|POST|Handle)`,
   `if __name__ == "__main__"`, `app.get(`).
3. **Map components.** For each top-level directory that holds code, open its
   most-imported or largest file and write one sentence of purpose plus its
   key types/functions with citations. For large repos (>30 dirs), delegate
   per-directory summaries to the `spec-extractor` subagent in parallel and
   merge the results.
4. **Trace one core flow end-to-end** (the thing the project exists to do —
   e.g. "a request arrives and a response is produced"). Keep it to 5–12 hops,
   each with a citation. If the `path-trace` skill is available, use it.
5. **Collect interfaces:** CLI commands, HTTP endpoints, config/env vars,
   file formats. Tables beat prose here.
6. **Build/test:** the exact commands from docs or CI files
   (`.github/workflows/*`), and where tests live.
7. **Write the spec** using the template below. Then **verify**: pick 5
   random citations and re-open them; fix any that are wrong.

## Template

```markdown
# <Project> — Specification Overview
_Generated from commit <short-sha> on <date>. Citations are file:line at that commit._

## 1. Purpose (3–5 sentences)
## 2. Architecture at a glance
   (one Mermaid `flowchart` of the major components + 1 paragraph)
## 3. Components
   | Directory | Responsibility | Key types / functions |
## 4. Core flow: <name>
   numbered hops, each `file:line — what happens`
## 5. External interfaces
   ### CLI  ### HTTP API  ### Configuration (env vars)  ### File formats
## 6. Build, test, release
## 7. Conventions & gotchas
## 8. Where to start reading (ordered list of 5–8 files with why)
## 9. Open questions (things the code did not make clear)
```

Record the commit SHA (`git rev-parse --short HEAD`) so citations stay valid.
