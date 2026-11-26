# code-qa example: Does `/api/show` return `tensors` when `verbose` is false?

_Skill: `code-qa`, run in the main conversation. Repo: ollama/ollama @ `b207a5a3`._

**Question:** "If I call `POST /api/show` without `verbose: true`, do I still get the (huge) `tensors` array?"

**Answer:** No, not on current main. All four branches of `GetModelInfo` that can fill `resp.Tensors` do it only inside `if req.Verbose`. The field is tagged `omitempty`, so a non-verbose response has no `tensors` key at all. `verbose` also controls how much of each GGUF metadata array is loaded: `maxArraySize` is 0 when `verbose` is false and -1 (unlimited) when it is true.

**Evidence**
1. `api/types.go:918`: `ShowRequest.Verbose bool \`json:"verbose"\``.
2. `api/types.go:943`: `Tensors []Tensor \`json:"tensors,omitempty"\``. An empty slice is left out of the JSON.
3. `server/routes.go:2057-2062`: the safetensors LLM branch has `if req.Verbose { … resp.Tensors = tensors }`.
4. `server/routes.go:2070-2075`: the image-generation model branch is also gated.
5. `server/routes.go:2088-2092`: the safetensors embedding branch is also gated.
6. `server/routes.go:2113-2123`: the GGUF branch is also gated. It upper-cases tensor types other than "unknown".
7. `server/routes.go:2137-2151`: `getModelData(paths, verbose)` sets `maxArraySize := 0`, or `-1` if verbose, before `llm.LoadModel`.
8. `server/routes_test.go:1286`: `TestGetModelInfoSafetensorsTensorInfoRequiresVerbose` covers this behavior.
9. History: tensors were **not** gated for GGUF models until commit `98acec40` (2026-09-14, PR [ollama/ollama#14969](https://github.com/ollama/ollama/pull/14969)). See the [git-archaeology example](../git-archaeology/show-tensors-verbose.md).

**Confidence:** high for the code paths (lines 3–7 and 8 were read in this session). Medium for "no tensors key in the output", which follows from `omitempty` but was not checked against a live server.

**Not checked:** runtime behavior against a real model. The OpenAPI document (`docs/openapi.yaml`) was not cross-checked.

**What I learned:** an open issue can describe behavior that main no longer has. Issue [ollama/ollama#10286](https://github.com/ollama/ollama/issues/10286) is still open, but a larger refactor fixed it as a side effect. Always confirm a bug still reproduces before working on it.
