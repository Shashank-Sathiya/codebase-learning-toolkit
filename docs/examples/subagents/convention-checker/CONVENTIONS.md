# Convention check: ollama `study` branch, uncommitted change on b207a5a3 (fix for #19490, format.HumanNumber)

## Conventions found (with sources)
- Commit title `<package>: <short description>`, lowercase start, continues "This changes Ollama to..."; no `feat:`/`fix:`/`chore:` prefixes (CONTRIBUTING.md, "Commit messages"). Recent log agrees: `mlxrunner: ...`, `cmd: ...`, `api: ...`, usually with a trailing `(#NNNN)` PR number added at merge.
- "Please include tests. Strive to test behavior, not implementation." (CONTRIBUTING.md, "Tests"). No new dependencies without justification (CONTRIBUTING.md).
- Bug fixes count as "trivial", so no prior issue discussion is needed (CONTRIBUTING.md, "Proposing a change"). Issue #19490 exists anyway.
- Linters (.golangci.yaml, v2): asasalint, bidichk, bodyclose, containedctx, depguard, gocheckcompilerdirectives, intrange, makezero, misspell, nilerr, nolintlint, nosprintfhostport, unconvert, usetesting, wastedassign, whitespace, plus defaults (govet, staticcheck, ineffassign, unused). Formatters: gofmt and gofumpt.
- CI (.github/workflows/test.yaml) runs the Go tests and golangci-lint.
- AGENTS.md / CLAUDE.md only cover build instructions; nothing relevant to style.
- Implicit style (format/format_test.go, bytes_test.go): stdlib `testing` only, table-driven with a local `testCase` struct, `t.Run(tc.expected, ...)`, `t.Errorf("Expected %s, got %s", ...)`; short trailing `//` comments in format.go that start lowercase.

## Results
| Check | Result | Evidence |
|---|---|---|
| gofmt -l format/ | ✅ no output | ran it |
| go vet ./format/ | ✅ no output | ran it |
| go test ./format/ | ✅ `ok github.com/ollama/ollama/format 0.912s` | ran it |
| golangci-lint | not run | binary not installed; manual review below |
| gofumpt | not run | binary not installed; manual review: no blank-line-after-brace, grouping, or octal issues seen |
| Manual lint review | ✅ | no unused vars or params, no needless conversions (unconvert), no wasted assignments, no trailing-whitespace/leading-blank-line in blocks (whitespace), no misspellings seen. `err == nil &&` handling of ParseFloat is fine since errcheck is disabled and the error is used. |
| Comment style | ⚠️ minor | The new comments are full-sentence doc comments (matching Go norms). Neighboring code uses terse trailing comments. Acceptable. The comment above the Billion branch says "999.95B and up is shown as "1000B"", which is accurate but a little cryptic. |
| Test style | ✅ | Added to the existing table, same `testCase` struct, same `t.Run`. Duplicate expected names (`1M`, `1000B`) just get `#01` suffixes, same as the existing duplicate `1K`. |
| Test covers behavior | ✅ | Boundaries on both sides for K->M, M->B, and B (999499/999500, 999994999/999995000, 999949999999/999950000000) plus a regression value. |
| Test comment | ⚠️ minor | The `(#19490)` reference in a test comment is uncommon for this repo. Harmless. Consider dropping it, since the issue number belongs in the PR/commit. |
| Docs update needed | ✅ none | HumanNumber is internal (`format` pkg). Callers: cmd/cmd.go:1453, 1534; server/create.go:862; server/routes.go:1920. Only the displayed `parameter_size` changes at boundaries, and no docs describe these thresholds. |
| New dependencies | ✅ none | Only strconv, fmt and math, already imported. |
| Backward compatibility | ⚠️ note | Output changes only for the inputs that were previously wrong (e.g. "1000K" becomes "1M"). The 1e12 -> "1000B" behavior is preserved and tested. `parameter_size` in /api/show and /api/tags can change in those edge cases; worth one line in the PR description. |

## Must fix before PR
None found. (Optional: drop the `(#19490)` from the test comment; consider whether the 999.95B-1000B comment should be clearer.)

## Suggested commit message (in the project's format)
```
format: fix HumanNumber rounding up to 1000 of a unit

HumanNumber rounded after choosing the unit, so values just below a unit
boundary printed as "1000K" or "1000.00M" (e.g. 999500 -> "1000K")
instead of rolling over to the next unit ("1M"). Check whether the
rounded value reaches 1000 and promote to the next unit. B remains the
largest unit, so values at or above 999.95B print as "1000B" without a
decimal.

Fixes #19490
```
Title is `format: fix HumanNumber rounding up to 1000 of a unit`: package prefix, lowercase, reads as "This changes Ollama to fix...", no banned `fix:` prefix. Under ~72 chars. The `(#PR)` suffix is added by maintainers on merge.

## Not verified
- golangci-lint and gofumpt were not installed, so they were NOT run; the lint/format review is manual only.
- Only `./format/` was vetted and tested; callers in cmd/ and server/ were not built or tested (their tests may assert specific parameter-size strings; grep found no changed boundary values, but they were not run).
- Test suite run on Windows only; CI platforms were not exercised.
- No PR template exists in .github (only ISSUE_TEMPLATE, scripts, workflows); CLA requirements were not checked.
