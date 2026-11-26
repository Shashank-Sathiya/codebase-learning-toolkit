# Answer key: Ollama Codebase Test

> ⚠️ **Learner: do not open this file until you have finished the post-test.**

_All citations are at ollama/ollama `b207a5a3`. Each one was re-opened and checked on 2026-11-26._

| # | Answer | Explanation | Evidence |
|---|---|---|---|
| 1 | **B** | The CLI is a thin HTTP client (`api.Client`). Generation happens on the server. | `cmd/cmd.go:2546` (NewCLI), `cmd/cmd.go:~700` `client.Generate(...)`; specs/cli.md |
| 2 | **B** | On Linux `startApp` just returns an error. macOS and Windows launch the desktop app instead. | `cmd/start_default.go:12-14` |
| 3 | **A** | The default host is 127.0.0.1 and the default port is 11434. | `envconfig/config.go:21-23`, `:324` |
| 4 | **B** | `r := gin.Default()` in `GenerateRoutes`. | `server/routes.go:2393` |
| 5 | **A** | Streaming is on unless `stream` is explicitly false. Content-Type is `application/x-ndjson`. | `server/routes.go:3171-3172` |
| 6 | **A** | The route chain is `middleware.ChatMiddleware` → `s.ChatHandler`. `openai/` holds only the conversion functions. | `server/routes.go:2446`; `middleware/` |
| 7 | **Send a generate/chat request with `keep_alive: 0`** and no prompt or messages. `ollama stop` does exactly this. | Full credit for keep_alive 0. Half credit for "`ollama stop`" with no API detail. | `cmd/cmd.go:707-711` (StopHandler sets `KeepAlive: 0`); `server/routes.go:~3117-3125` |
| 8 | **A** | 5 minutes, overridable with `OLLAMA_KEEP_ALIVE` or a per-request `keep_alive`. | `envconfig/config.go:128-131` |
| 9 | **A** | `llama-server` is spawned on a free localhost port and reached over HTTP. | `llm/llama_server.go:408-412`; `server/sched.go:130` |
| 10 | **B** | The eviction order prefers idle runners, then the shortest session duration, then the path name. | `server/sched.go:1615-1620`; `:595` (80% pre-flight check) |
| 11 | **A** | The `activeLoading` comment says it directly. | `server/sched.go:69-73` |
| 12 | **B** | `IsMLX()` is true when `ModelFormat == "safetensors"`. The scheduler calls `mlxrunner.NewClient` for those and `llm.NewLlamaServer` for GGUF. | `server/images.go:101-103`; `server/sched.go:130, 631`; `manifest/manifest.go:854-859` |
| 13 | **B** | Defaults are host `registry.ollama.ai`, namespace `library`, tag `latest`. | `types/model/name.go:38-41` |
| 14 | **D** | Blobs are named `sha256-<hex>` in `blobs/`, and manifests list the layers. | `manifest/paths.go:377, 391`; specs/registry-storage.md |
| 15 | **C** | The ed25519 key at `~/.ollama/id_ed25519` signs a challenge, which is exchanged for a token. | `auth/auth.go:27`; `server/auth.go:144-150` |
| 16 | **B** | `FROM` is stored internally as `"model"`. | `parser/parser.go:535, 730-737` |
| 17 | **A** | The valid commands are from, license, template, system, adapter, draft, renderer, parser, parameter, message, requires, capability. | `parser/parser.go:730-737` |
| 18 | **A** | `chatPrompt` truncates from the oldest messages and always keeps the latest message and system messages. | `server/prompt.go:20-22, 39-44` |
| 19 | **D** | Format is passed to llama-server as a JSON schema or grammar. | `llm/llama_server.go:1771-1776` |
| 20 | **C** | The format is `<package>: <lowercase description>`. CONTRIBUTING lists `feat:`/`fix:` titles as bad examples. | `CONTRIBUTING.md:52-74` |
| 21 | **`go test ./...`** for unit tests. Integration tests need the build tag `-tags=integration`, a running or managed server, and models (sub-tags fast, release or library). | Full: both parts. Half: only one part. | `integration/README.md:5-17`; `.github/workflows/test.yaml:464-468` |
| 22 | **b → d → a → e → c** | Decode (3053) → `scheduleRunnerForModel` (3259) → `chatPrompt` (3324) → `r.Completion` (3372) → `builtinParser.Add` / tool and thinking parsers (3408-3411) | `server/routes.go:3045-3411` |
| 23 | Any two of the reasons below, 1.25 points each. | See rubric | `llm/llama_server.go:2818-2823` (kill to unload); `server/sched.go:1534` (wait for VRAM); specs/inference-engines.md |
| 24 | Any two of the places below, 1.25 points each. | See rubric | `server/routes.go` (ShowHandler); `api/types.go`; `docs/api.md`; `CONTRIBUTING.md` |
| 25 | **C** | Idle runners are preferred, then the lowest `sessionDuration`, then the path name. | `server/sched.go:1615-1632`; specs/scheduler-runner.md |
| 26 | **D** | `predictedForLoad > freeMemory*80/100` | `server/sched.go:595` |
| 27 | **D** | `v2DirName = "manifests-v2"`. Entries link to manifest blobs. The legacy `manifests/` tree is still read. | `manifest/paths.go:23-24` |
| 28 | **A** | The template is checked for `<|start|>` and `<|end|>`, and then the harmony parser is used. `Config.Parser` can override this. | `server/routes.go:80-90` |
| 29 | **D** | `exec.Command(exe, "runner", "--model", …)`. The command is hidden (`Use: "runner"`). | `mlxrunner/client.go:475`; `cmd/cmd.go:2755` |
| 30 | **C** | Negative values become `time.Duration(math.MaxInt64)`. | `envconfig/config.go:140`; `api/types.go:1409` |
| 31 | **A** | `imageNumTokens := 768`, counted only when `m.ProjectorPaths != nil`. | `server/prompt.go:30, 57` |
| 32 | **C** | `toolCallId()` picks 8 characters from `[a-z0-9]` and adds the `call_` prefix. | `server/routes.go:2881-2888` |

## Rubrics for short answers

**Q23. Why a separate process?**
- **Fault isolation:** a crash or out-of-memory error in native GPU code doesn't take down the API server.
- **Clean unload:** killing the process frees all of its GPU memory. Ollama unloads with `Process.Kill()` and then waits for VRAM to recover.
- **Several backends:** different builds (CUDA v12/v13, ROCm, Vulkan, CPU, MLX) can be chosen per model or GPU without linking them all into one binary.
- **Upstream reuse:** Ollama runs the upstream `llama-server` almost unchanged and can update the llama.cpp pin separately.
- **Parallelism:** several models can each have their own runner.

**Q24. Adding a field to `/api/show`**
- `api.ShowResponse` in `api/types.go` defines the wire format. The Go client and SDKs depend on it.
- `ShowHandler` / `GetModelInfo` in `server/routes.go` fill in the response.
- Update `docs/api.md` and `docs/openapi.yaml`.
- CONTRIBUTING says new API fields are "harder to review", so open an issue first. Changes that break backward compatibility may not be accepted.
- The CLI's `ollama show` output in `cmd/cmd.go` is a consumer of this response.
- Add a behavior test, for example in `server/routes_test.go`. The `verbose` flag already controls how much is returned.

## Score sheet

| Part | Questions | Max |
|---|---|---|
| A Big picture | 1–4 | 4 |
| B HTTP API | 5–7 | 3 |
| C Running models | 8–12 | 5 |
| D Models and storage | 13–17 | 5 |
| E Chat features | 18–19 | 2 |
| F Contributing | 20–22 | 6 |
| G Reasoning | 23–24 | 5 |
| H Repository details | 25–32 | 8 |
| **Total** | | **38** |
