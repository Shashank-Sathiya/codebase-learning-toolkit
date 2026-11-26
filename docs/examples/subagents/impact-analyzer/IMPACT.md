# Impact of format.HumanNumber unit-promotion fix (ollama/ollama#19490)

## Summary
`format.HumanNumber` picked its unit (K/M/B) before rounding, so counts near a boundary printed "1000K", "1000.00M" or "1000.0B". The uncommitted change makes it promote to the next unit when the rounded value reaches 1000 ("1M", "1B"), and print "1000B" at the top unit. Only `format/format.go` and `format/format_test.go` changed. All 4 callers feed display or metadata strings. The one code path that parses the strings back (`server/renderer_resolution.go`) gives identical results before and after. One residual gap was found: values from 1,000,000,000,000 to about 1,000,049,999,999 still print "1000.0B" (see Risks).

## What changed
| File | Change | Lines |
|---|---|---|
| format/format.go | B branch: whole number or `<1000` that rounds (1 decimal) to 1000 prints `%.0fB`. M branch: if 2-decimal rounding reaches 1000, return "1B". K branch: if rounding reaches 1000, return "1M". New helper `roundsTo1000(number, decimals)` (unexported). | +18 / -2 |
| format/format_test.go | 9 new table cases: 999499, 999500, 999999, 999994999, 999995000, 999999999, 999949999999, 999950000000, 3212811123542 | +11 |

No exported symbol, signature, struct field, JSON tag, route, flag or env var changed.

## Affected code
| Reference | File:line | Effect |
|---|---|---|
| `ollama show` parameter count (fallback from `general.parameter_count`) | cmd/cmd.go:1453 | Display only. Boundary values print "1M"/"1B" instead of "1000K"/"1000.00M". |
| `ollama show` projector parameters | cmd/cmd.go:1534 | Same, display only. |
| ShowResponse.Details.ParameterSize (safetensors/MLX path only) | server/routes.go:1920 | /api/show JSON string changes only at boundary counts. |
| `config.ModelType` for GGUF layers on create | server/create.go:862 | Persisted in the model config blob. Changes only for new models at boundary counts. |
| Readers of the persisted `ModelType` | server/routes.go:1907 and 2849, server/model_list.go:196 (/api/tags and /api/show `ParameterSize`), server/create.go:1202 (drift warning, string compare), server/renderer_resolution.go:50 (parse) | See Compatibility. |
| Parser `parseHumanParameterCount` | server/renderer_resolution.go:~100-125 | Reads the last char as B/M/K and `ParseFloat`s the rest. Used only by the gemma4 renderer fallback (threshold 12e9). |
| show_safetensors.go:75/86 | server/show_safetensors.go | Uses `config.ModelType` as an architecture name for safetensors (a different meaning). Unaffected. |

No other references in docs, openapi, or SDK code (grep of `HumanNumber`, "1000K", "1000.0B" outside `format/`).

## Compatibility
- **API shape**: unchanged. `parameter_size` is still a free-form string.
- **Parsing round-trip**: "1000K" and "1M" both parse to 1,000,000. "1000.00M" and "1B" both parse to 1,000,000,000. "1000.0B" and "1000B" both parse to 1e12. So `parseHumanParameterCount` returns the same value for every old/new pair, and `gemma4RendererForParameterCount` (threshold 12,000,000,000) selects the same renderer. The renderer is only reached for `Config.Renderer == "gemma4"` with no name match. No renderer selection changes.
- **Persisted data**: models created before the fix keep their old strings (e.g. "1000K") in the config blob. The old strings still parse correctly. New models differ only if the GGUF parameter count lies in the narrow boundary bands (roughly 999,500 to 999,999; 999,995,000 to 999,999,999; at or above 999,950,000,000). Real models almost never land there. There is no migration need and no read-time dependence on the exact string.
- **Drift warning** (create.go:1202) compares `ModelType` strings between a base and a child. A boundary-count base created pre-fix versus a child created post-fix could produce a spurious "parameter size" drift warning. This is cosmetic and very unlikely.
- **Scripts parsing `ollama show` output**: would see "1B" instead of "1000.00M" only at boundary counts. No documented compatibility policy applies to CLI text.

## Behavior before/after
| Input | Before | After |
|---|---|---|
| 999499 | 999K | 999K |
| 999500 | 1000K | 1M |
| 999999 | 1000K | 1M |
| 999995000 | 1000.00M | 1B |
| 999950000000 | 1000.0B | 1000B |
| 1000000000000 | 1000B | 1000B |
| 1000000000528 | 1000.0B | 1000.0B (unchanged) |
| 3212811123542 | 3212.8B | 3212.8B |

Validation harness (study/contribution/validation/harness-output.txt): 8,001,001 inputs, 0 invariant/accuracy failures. 605,554 outputs differ from the original, all of the form "1000K"->"1M", "1000.00M"->"1B", "1000.0B"->"1000B". 11 outputs differ from PR #19500, all of the "1000.0B" vs "1000B" kind (see Risks).

## Test evidence
- `go test ./format/` -> `ok github.com/ollama/ollama/format` (re-run; pass). Earlier test-output.txt shows the full run plus `go vet ./format/` and `gofmt -l format/` both clean.
- `go build ./cmd/... ./server/...` FAILED for environmental reasons, not related to the change: `github.com/ollama/ollama/mlxrunner/xgrammar: build constraints exclude all Go files` and `mlx\nn.go:4:10: undefined: Array` (plus gpuKernel, Compile1, Shapeless). The MLX package needs cgo and the native MLX toolchain, which is not configured on this Windows host.
- `go test ./server/ -run 'Show|Create|Renderer'` -> `FAIL github.com/ollama/ollama/server [build failed]` from the same mlx errors. NOT VERIFIED: server and cmd package tests and builds. The analysis of those callers above is by reading code.
- Existing server tests that reference ParameterSize (routes_create_test.go:1690 "20.9B", show_safetensors_test.go:1390 "457") use values far from boundaries, so they would not be affected.
- Untested: no end-to-end test of `/api/show` or `ollama show` at a boundary count.

## Risks & mitigations
1. **Residual "1000.0B" (real gap in our fix)**: for 1,000,000,000,000 <= n < ~1,000,050,000,000 that are not whole billions, e.g. 1000000000528, output is "1000.0B". Our B branch only handles `number < 1000`. PR #19500 returns "1000B" for these. These are 4 of the 11 harness differences. This is not a regression (the original did the same) but it leaves part of the issue's symptom unfixed. Mitigation: drop the `number < 1000` guard (or check the formatted string equals "1000.0B") so the whole non-whole-billion region is normalized. Needs a test case such as {1000000000528, "1000B"}.
2. **Consistency with upstream PR #19500** (open): it compares the formatted string ("1000K", "1000.00M", "1000.0B") and covers case 1. Maintainers may prefer that simpler form. Ours uses numeric rounding via `strconv`, which is slightly heavier (extra format+parse on K/M/B paths, negligible cost for display code).
3. **PR #19617** (open, HumanBytes2) is a separate function with the same bug class; no overlap in files changed other than `format/`, so a textual merge conflict is possible only in the same file.
4. **Persisted-string drift**: covered above; low severity.
5. **Unverified**: cmd/server build and tests could not run here (cgo/MLX).

## Reviewer checklist
- [ ] Decide whether to fix the 1000.0B residual (item 1) before submitting; add a test for 1000000000528.
- [ ] Confirm that K->M ("1M") and M->B ("1B") promotion matches maintainers' expected strings (same as PR #19500).
- [ ] Confirm `parseHumanParameterCount` round trip (reviewed: unchanged results for all old/new pairs).
- [ ] Run `go build ./... && go test ./server/ ./cmd/` on a host with the MLX/cgo toolchain.
- [ ] Check #19500 and #19617 status before opening a PR to avoid duplicate work.
- [ ] History: the function was last touched by "store accurate model parameter size (#4058)" and an earlier lint commit; no back-and-forth changes to this region.
