# git-archaeology example: Why is `resp.Tensors` gated by `req.Verbose`?

_Skill: `git-archaeology`, mode 1 (explain a section). Range: `server/routes.go:2113-2123` (GGUF tensor block in `GetModelInfo`) at `b207a5a3`._

## Short answer
`/api/show` gained tensor output in March 2025, when `ollama show -v` was added (PR #9640). For GGUF models the server then sent the full tensor list on **every** call, verbose or not. That made responses thousands of lines long, which a user reported in April 2025 (issue #10286). A community PR to fix it (#10520, May 2025) was never merged. The gate was finally added in September 2026, as one small part of a large unrelated refactor (#14969, server-side MLX imports). The issue and the community PR are both still open.

## Timeline
| Date | Commit | PR / issue | Change to this range | Reason (from message or PR) |
|---|---|---|---|---|
| 2024-06-19 | `fedf7163` | #4881 | `api/show` and `ollama show` return more model info. `getKVData(…, verbose)` truncates metadata arrays unless verbose. | Resolves #3570, #2732 and #3899: "Extend api/show … to return more model info" |
| 2025-03-13 | `4bed7392` | #9640 | **Adds `resp.Tensors = tensorData` with no verbose check** (routes.go:864 at that commit) | "adds metadata and tensor information to the show command … roughly the same as on the model details page on ollama.com" |
| 2025-04-15 | — | issue #10286 | — | A user says `tensors` is 2,732 of 2,800 lines for mistral-nemo when `verbose: false`. |
| 2025-05-01 | — | PR #10520 (open, by this student) | — | "Hide 'tensors' field when verbose=false". Never reviewed or merged. |
| 2026-01-16 | `a077d996` | #13741 | Safetensors branches gate tensors with `if req.Verbose` | Experimental (safetensors) models in `create`/`show` |
| 2026-09-14 | `98acec40` | #14969 | **GGUF branch wrapped in `if req.Verbose`**. Commit is by Daniel Hiltgen. | Part of "create: add server-side MLX imports and drop GGUF conversion" |
| 2026-10-06 | `efe43c55` | #18820 | Embedding-model branch, also gated | "model: add multimodal embeddings" |

```mermaid
timeline
  title resp.Tensors in /api/show
  2024-06 : fedf7163 (#4881) richer show output, verbose limits arrays
  2025-03 : 4bed7392 (#9640) tensors added, always returned
  2025-04 : issue #10286 reported
  2025-05 : PR #10520 opened (still open)
  2026-01 : a077d996 (#13741) safetensors branches gated
  2026-09 : 98acec40 (#14969) GGUF branch gated, which fixes #10286
```

## Lines today, annotated
- `2113` `if req.Verbose {`: from `98acec40` (#14969), which closes the gap #10286 reported.
- `2114-2122`: the tensor loop, from `4bed7392` (#9640). The `strings.ToUpper` of the type was added later in the same refactor.

## Commands used
```sh
git log -L2113,2123:server/routes.go --format='@@ %h|%ad|%an|%s' --date=short
git log -S'Tensors = ' --format='%h|%ad|%an|%s' --date=short -- server/routes.go
git show 4bed7392:server/routes.go | grep -n -B2 -A6 'resp.Tensors'
gh pr view 9640 --repo ollama/ollama ; gh issue view 10286 --repo ollama/ollama
```

## Lesson for the toolkit
The first run used a **blobless clone**. `git log -L` had to fetch old file versions over the network one at a time, and it timed out after a network drop. After `git fetch --refetch` (about 100 MB), the same commands took seconds. This is now in DESIGN.md, and the README recommends a full clone for history work.
