# Ollama — Specification Overview
_Generated from commit b207a5a3 on 2026-11-26. Citations are file:line at that commit. Merged from eight per-area specs plus direct re-reading of the entry points and the core flow; any citation not re-opened is carried from those specs and is marked `(unverified)` when it was originally approximate._

## 1. Purpose

Ollama is a local model runner. A single Go binary (`ollama`, module `github.com/ollama/ollama`, go.mod:1-3) acts as both a CLI client and an HTTP server that downloads models from a registry (default `registry.ollama.ai`), keeps them in a content-addressed store, and runs them on demand. Inference is not done in Go. GGUF models run in a pinned upstream `llama-server` subprocess. Safetensors models run in an in-repo MLX engine, which is the same binary re-invoked as `ollama runner`. The server exposes a native `/api/*` API plus OpenAI-compatible `/v1/*` and Anthropic-compatible `/v1/messages` endpoints (server/routes.go:2401-2459). A desktop app (`app/`, Windows and macOS only) wraps the server in a tray and web UI, and `ollama launch` wires local or cloud models into third-party coding tools. The README stresses the getting-started flow (`ollama`, `ollama launch`, `ollama run gemma4`); the code shows the project is now mostly a scheduler, model store and API layer in front of two external engines.

## 2. Architecture at a glance

Edges below are real Go import edges from `study/viz/deps.json`, rolled up to top-level directories (a few tiny edges omitted for legibility). `llm` and `mlxrunner` are linked at runtime, not by a symmetrical import: `mlxrunner` imports `llm` (21 import sites), while `llm` only imports the sub-package `mlxrunner/model/audio` (llm/llama_server_speech.go:18).

```mermaid
flowchart TD
  main["main.go"] --> cmd
  cmd["cmd (CLI, REPL, launch, tui)"] --> api["api (wire types + Go client)"]
  cmd --> server
  cmd --> create
  cmd --> mlxrunner
  cmd --> readline & progress
  app["app (desktop: tray, UI, updater)"] --> cmd
  app --> api
  server["server (gin routes, scheduler, pull/push, create)"] --> api
  server --> middleware
  server --> llm
  server --> mlxrunner
  server --> manifest
  server --> model["model (renderers, parsers)"]
  server --> template & thinking & tools
  server --> transfer & compatmigrate & create & discover
  middleware --> openai & anthropic & api
  openai --> api
  anthropic --> api
  llm["llm (llama-server launcher)"] --> ml["ml (device types)"]
  llm --> api
  llm --> fs["fs (gguf, safetensors)"]
  discover --> llm
  discover --> ml
  decision --> llm
  mlxrunner["mlxrunner (MLX engine)"] --> mlx["mlx (cgo MLX-C binding)"]
  mlxrunner --> llm
  mlxrunner --> manifest
  mlxrunner --> discover
  create --> mlx
  create --> fs
  create --> manifest
  model --> harmony
  model --> api
  manifest --> types["types/model"]
  transfer --> manifest
  server --> envconfig
  cmd --> envconfig
```

Request path in one paragraph: the CLI (or any HTTP client) talks to `server`, whose gin handlers resolve a model from `manifest`, ask the `Scheduler` (server/sched.go) for a loaded runner, render the prompt in Go (`model/renderers`, `template`), and stream tokens from the runner subprocess back as NDJSON, parsing thinking and tool calls on the way (`model/parsers`, `thinking`, `tools`). The weight format on disk picks the engine: `safetensors` goes to `mlxrunner`, everything else to `llama-server` (server/images.go:101-103, server/sched.go:631).

## 3. Components

About 45 tracked top-level entries; counts are `git ls-files` file counts. Test-only counts are not separated.

| Directory (files) | Responsibility | Key types / functions |
|---|---|---|
| `main.go` (1) | 3-line entry: run the cobra tree | `main` main.go:11 |
| `cmd/` (109) | CLI: cobra tree, REPL, launcher TUI, `launch` integrations, auto-start of desktop app | `NewCLI` cmd/cmd.go:2546, `RunHandler` :843, `RunServer` :2274, `checkServerHeartbeat` :2338, `runOptions` :1844 |
| `readline/`, `progress/` (11, 4) | Raw-mode line editor with history; multi-line spinner/progress-bar renderer | `readline.Instance`, `History` (limit 100, readline/history.go:27), `progress.Progress` progress/progress.go:20 |
| `api/` (12) | Wire types and the Go client used by CLI, app and examples | `ChatRequest` api/types.go:139, `Options` :695, `Client` api/client.go:38, `ClientFromEnvironment` :74 |
| `server/` (76) | HTTP server, model lifecycle, scheduler, pull/push, create | `GenerateRoutes` server/routes.go:2360, `Serve` :2482, `ChatHandler` :3045, `Scheduler` server/sched.go:60, `PullModel` server/images.go:1193 |
| `middleware/`, `openai/`, `anthropic/` (15, 13, 5) | Convert OpenAI/Anthropic requests to native ones, and native streams back | `ChatMiddleware` middleware/openai.go:449, `AnthropicMessagesMiddleware` middleware/anthropic.go:782, `openai.FromChatRequest` openai/openai.go:622 |
| `model/` (148), `harmony/`, `thinking/`, `tools/` (2, 4, 4) | Per-family prompt renderers and output parsers; generic think-tag and tool-call parsers; gpt-oss "harmony" format | `Renderer` model/renderers/renderer.go:10, `Parser` model/parsers/parsers.go:12, `thinking.Parser` thinking/parser.go:47, `tools.Parser` tools/tools.go:20 |
| `template/` (104) | Built-in Go chat templates, Jinja-to-Go lookup | `template.Parse` template/template.go:145, `Named` :72 |
| `llm/` (31) | Spawn and drive `llama-server`; memory accounting from its logs | `LlamaServer` interface llm/server.go:59, `llamaServerRunner` llm/llama_server.go:149, `startLlamaServer` :402 |
| `discover/`, `ml/` (31, 4) | GPU and system-memory discovery; device types | `GPUDevices` discover/runner.go:36, `DeviceInfo` ml/device.go:28 |
| `llama/` (11) | No Go code: CMake FetchContent of pinned llama.cpp plus a load-time GGUF compat patch | llama/server/CMakeLists.txt, llama/compat/ |
| `mlx/` (127), `mlxrunner/` (336) | cgo binding to MLX-C (dlopen'd at runtime) and the Go MLX runner: HTTP server, batching scheduler, prefix cache, ~25 model architectures | `mlxrunner.Execute` mlxrunner/server.go:25, `Runner` mlxrunner/runner.go:105, `batchScheduler` mlxrunner/scheduler.go:66, `model.Model` mlxrunner/model/model.go:14 |
| `manifest/`, `types/` (5, 12) | Manifest and blob layout on disk; model-name parsing | `manifest.Manifest` manifest/manifest.go:43, `BlobsPath` manifest/paths.go:400, `model.Name` types/model/name.go:93 |
| `transfer/`, `auth/` (8, in `auth/`) | Parallel whole-blob up/download for tensor models; ed25519 signing for registry tokens | `transfer.Download` transfer/transfer.go, `auth.Sign` auth/auth.go:53 |
| `parser/`, `create/`, `fs/` (3, 65, 17) | Modelfile parser; safetensors import and quantization pipeline; GGUF/safetensors readers | `parser.ParseFile` parser/parser.go:487, `create.Create` create/pipeline.go:35, `gguf.ReadFileMetadata` fs/gguf/metadata.go:24 |
| `compatmigrate/`, `decision/`, `internal/` (34, 17, 27) | Manifest/metadata migration for older models; decision-model support; cloud, proxy and misc internals | `compatmigrate.RewriteLlama3MetadataLayer` (called server/create.go:849) |
| `envconfig/`, `format/`, `logutil/`, `version/` (4, 6, 2, 1) | All `OLLAMA_*` env vars; human-readable number/bytes formatting (not structured output); logging; version | `envconfig.Host` envconfig/config.go:22, `Models` :113, `KeepAlive` :129 |
| `app/` (263) | Windows/macOS desktop app: supervises `ollama serve`, embedded React UI over a token-guarded local API, SQLite store, updater, tray | `main` app/cmd/app/app.go:60, `server.Server.Run` app/server/server.go:178, `ui.Server.Handler` app/ui/ui.go:194, `updater.Updater` app/updater/updater.go:326 |
| `integration/` (39) | End-to-end tests behind build tags | integration/README.md |
| `cmake/`, `scripts/`, `.github/`, `docs/` | Build orchestration, packaging scripts, CI, documentation | cmake/local.cmake, scripts/build_*.{sh,ps1} |

## 4. Core flow: `POST /api/chat` produces a streamed reply

1. `main.go:11` — `cobra.CheckErr(cmd.NewCLI().ExecuteContext(...))`; `ollama serve` (alias `start`, cmd/cmd.go:2662) runs `RunServer` (cmd/cmd.go:2274), which makes the keypair, listens on `OLLAMA_HOST` and calls `server.Serve`. (A client such as `ollama run` instead reaches the same endpoint through `api.Client`.)
2. `server/routes.go:2482` `Serve` — prunes blobs, then `InitScheduler` (:2542) and `s.sched.Run` (:2570) start the scheduler goroutines; routes come from `GenerateRoutes` (:2360).
3. `server/routes.go:2438` — `/api/chat` is bound to `ChatHandler` wrapped by `withInferenceRequestLogging`. `/v1/chat/completions`, `/v1/responses` and `/v1/messages` first pass through `middleware.ChatMiddleware` / `ResponsesMiddleware` / `AnthropicMessagesMiddleware`, which rewrite the body into an `api.ChatRequest` and wrap `c.Writer` (middleware/openai.go:449-486; routes.go:2446, 2451, 2459).
4. `server/routes.go:3045` `ChatHandler` — binds the request, handles cloud-model passthrough, normalizes the runner (:3091-3097), resolves the model via `getExistingModelForRunner` (:3098) and validates capabilities.
5. `server/routes.go:3259` — `scheduleRunnerForModel` (defined :257) calls `s.sched.getRunner` (:286) and blocks on its success or error channel (:287-292).
6. `server/sched.go:224` `getRunner` — clamps `NumCtx` (>= 4, >= 2048 for vision), looks up `s.loaded[key]`; if loaded and `!needsReload` it calls `useLoadedRunner`, otherwise it enqueues on `pendingReqCh`, or fails with `ErrMaxQueue` when the buffered channel is full (:224-258).
7. `server/sched.go:274` `processPending` — single-threaded loop; reuses, reloads, evicts, or calls `load` (:545). `load` picks the engine: `llm.NewLlamaServer` for non-MLX models (:621) or `mlxrunner.NewClient` (:631); then `WaitUntilRunning` polls `/health` (:784) and the runner is handed to the waiting handler (:802).
8. `llm/llama_server.go:402` `startLlamaServer` (GGUF path) — picks a free localhost port and execs `llama-server`; the MLX path execs `ollama runner --model ... --port ...` instead (mlxrunner/client.go:475, hidden command at cmd/cmd.go:2754-2760).
9. `server/routes.go:3298-3324` — decides native vs rendered mode. Rendered mode builds the parser, then `chatPrompt` (server/prompt.go:23) truncates history to `NumCtx` and renders via renderer or Go template (`renderPrompt`, prompt.go:146). Native mode (`handleNativeChat`, routes.go:3499) skips Go rendering and uses llama-server's own jinja chat template.
10. `server/routes.go:3362-3372` — a goroutine calls `r.Completion(...)` with a callback; `llamaServerRunner.Completion` (llm/llama_server.go:1716) POSTs to `http://127.0.0.1:<port>/completion` (:1827) and reads the stream (native mode uses `/v1/chat/completions`, :2139).
11. `llm/llama_server.go:1905` — each decoded chunk is passed to the callback `fn`, which in `ChatHandler` runs it through the builtin parser or the think-tag and tool-call parsers and sends an `api.ChatResponse` into channel `ch`.
12. `server/routes.go:3042` `streamResponse` (:2635) — `c.Stream` drains `ch` and writes one JSON object per line with `Content-Type: application/x-ndjson`; with `stream:false` the handler collects the last message and returns one JSON body instead (:3171-3175). On the OpenAI/Anthropic routes the wrapped `c.Writer` translates each native chunk to SSE or chat-completion JSON on the way out.
13. After the response ends, the request context is cancelled; `useLoadedRunner` signals `finishedReqCh`, `processCompleted` (sched.go:416) decrements `refCount` and arms the keep-alive timer (default 5 min) that later unloads the model.

## 5. External interfaces

### CLI
Cobra tree built in `NewCLI` (cmd/cmd.go:2546). Bare `ollama` on a TTY shows a welcome then the launcher TUI; on a non-TTY it prints help (cmd/cmd.go:2567-2569).

| Command | Purpose |
|---|---|
| `serve` (alias `start`) | Run the server (cmd/cmd.go:2662) |
| `run MODEL [PROMPT]` | REPL or one-shot; pulls model if missing (`RunHandler` :843) |
| `create`, `pull`, `push`, `list`, `ps`, `show`, `stop`, `cp`, `rm` | Model management over the HTTP API |
| `signin`, `signout` (hidden `login`, `logout`) | ollama.com account (:2701, :2718) |
| `launch [INTEGRATION] [-- ARGS]` | Configure and start third-party tools (cmd/launch/launch.go:282) |
| hidden `runner`, `gpu-discover` | MLX child process entry; GPU probe (:2755, :2768) |

REPL slash commands: `/set`, `/show`, `/load`, `/save`, `/clear`, `/list`, `/help`, `/bye` (cmd/interactive.go:424-528). Most commands run `checkServerHeartbeat` first and may start the desktop app on macOS or Windows; on Linux it tells the user to run `ollama serve` (cmd/start_default.go:12-14).

### HTTP API
Route table at server/routes.go:2401-2459.

| Group | Endpoints |
|---|---|
| Native inference | `POST /api/generate`, `/api/chat`, `/api/embed`, `/api/embeddings` |
| Native model mgmt | `POST /api/pull`, `/api/push`, `/api/create`, `/api/copy`, `/api/show`; `DELETE /api/delete`; `GET /api/tags`, `/api/ps`; `/api/blobs/:digest` (POST/HEAD) |
| Meta / account | `GET /api/version`, `/api/status`; `/api/me`, `/api/signout`, `/api/balance`, `/api/usage`; `/` returns "Ollama is running" |
| Experimental | `/api/experimental/{web_search,web_fetch,model-recommendations}` |
| OpenAI-compatible | `/v1/chat/completions`, `/completions`, `/embeddings`, `/models`, `/models/:model`, `/responses`, `/responses/compact`, `/audio/{transcriptions,translations,speech}`, `/systemone` |
| Anthropic-compatible | `POST /v1/messages` |

Behaviors worth knowing: streaming is the default and is switched off only by an explicit `"stream": false` (routes.go:430, 3172); `top_logprobs` outside 0..20 gives 400 (routes.go:329-332); `keep_alive` numbers are seconds and negative means forever (api/types.go:1389-1425); `/v1/completions` ends in `GenerateHandler` while the three chat-style `/v1` routes end in `ChatHandler`. Global middleware is only CORS plus a Host-header allow-list (routes.go:2395-2398, `allowedHostsMiddleware` :2322).

The MLX child exposes its own local API: `POST /v1/completions`, `GET /v1/status`, `/v1/tokenize`, `/v1/detokenize`, `/v1/embeddings`, `/v1/score`, `/v1/audio/speech`, with `/health`, `/load`, `/completion` redirecting (mlxrunner/server.go; routes registered in `Execute`, :25). The desktop app serves a separate token-guarded API under `/api/v1/*` (app/ui/ui.go:286-296) and proxies a short list of `/api/*` calls to the real server (app/ui/ui.go:308-316).

### Configuration (env vars)
All parsed in envconfig/config.go (`OLLAMA_*`; the help table is around :327-335 (unverified)).

| Variable | Default | Effect |
|---|---|---|
| `OLLAMA_HOST` | `127.0.0.1:11434` | Bind address (server) and target (client) (envconfig/config.go:22) |
| `OLLAMA_MODELS` | `~/.ollama/models` | Model store root (envconfig/config.go:113) |
| `OLLAMA_KEEP_ALIVE` | 5m, negative = infinite | Idle unload time (envconfig/config.go:129) |
| `OLLAMA_MAX_LOADED_MODELS` | 0, meaning 3 x GPUs | Loaded runners (envconfig/config.go:279; sched.go:118, 329-340) |
| `OLLAMA_NUM_PARALLEL` | 0 | Slots per runner (envconfig/config.go:277) |
| `OLLAMA_MAX_QUEUE` | 512 | Pending request bound (envconfig/config.go:281) |
| `OLLAMA_LOAD_TIMEOUT` | 5m stall timeout | Wait for runner start (envconfig/config.go:149) |
| `OLLAMA_CONTEXT_LENGTH`, `OLLAMA_FLASH_ATTENTION`, `OLLAMA_KV_CACHE_TYPE` | auto | Passed to the engine (envconfig/config.go:216, 222) |
| `OLLAMA_LLM_LIBRARY` | empty | Pin a backend or `mlx_*` variant (envconfig/config.go:250) |
| `OLLAMA_SCHED_SPREAD`, `OLLAMA_NOPRUNE`, `OLLAMA_NO_CLOUD`, `OLLAMA_REMOTES`, `OLLAMA_ORIGINS`, `OLLAMA_MAX_TRANSFER_STREAMS` | see config.go | Scheduling, GC, cloud off, remote hosts, CORS, transfer concurrency (envconfig/config.go:168, 226, 228, 238, 287) |
| `OLLAMA_EDITOR`, `OLLAMA_NOHISTORY`, `OLLAMA_DEBUG`, `OLLAMA_DEBUG_LOG_REQUESTS` | | REPL editor and history; logging |

The desktop app turns its settings into child env vars: Expose sets `OLLAMA_HOST=0.0.0.0`, Browser sets `OLLAMA_ORIGINS=*`, plus `OLLAMA_MODELS`, `OLLAMA_CONTEXT_LENGTH`, and `OLLAMA_NO_CLOUD` 0 or 1 (app/server/server.go:251-269).

### File formats
- **Modelfile**: 12 commands (`FROM LICENSE TEMPLATE SYSTEM ADAPTER DRAFT RENDERER PARSER PARAMETER MESSAGE REQUIRES CAPABILITY`, parser/parser.go:730-737); `"""` multi-line values; `ADAPTER` is parsed but rejected by the server ("LoRA adapters are no longer supported", server/create.go:50, 103-106).
- **Model store** under `OLLAMA_MODELS`: `blobs/sha256-<hex>`, `manifests-v2/<host>/<ns>/<model>/<tag>` (a symlink to a manifest blob, or a copy on Windows), plus a legacy `manifests/` tree (manifest/paths.go:23, 400-420; manifest/manifest.go:1248-1285).
- **Manifest**: schema v2 JSON, or a `manifest.list.v2` with per-runner children (`mlx`, `ggml`, `llamacpp`) (manifest/manifest.go:32-40, 60-89); layer media types `application/vnd.ollama.image.{model,projector,template,system,license,params,messages,tensor,...}` (manifest/layer.go:21-37).
- **Name grammar**: `[scheme://host/][namespace/]model[:tag]`, defaults `registry.ollama.ai`, `library`, `latest` (types/model/name.go:38-43).
- **GGUF**: `GGUF` (little endian) or `FUGG` magic, lazy key/value and tensor reads (fs/gguf/gguf.go:80-95).
- **User files**: `~/.ollama/id_ed25519(.pub)`, `~/.ollama/history`, `~/.ollama/config.json` (cmd/cmd.go:2292; readline/history.go; cmd/config/config.go).
- **Registry auth**: bearer token fetched by signing `GET,<url>,<hash of empty body>` with the ed25519 key; realm host must equal the request host (server/auth.go:61, 113-158).

## 6. Build, test, release

**Build.** The project is a CMake superbuild around a Go build (CMakeLists.txt:39-42; cmake/local.cmake:728-762).
```sh
cmake -B build . && cmake --build build --parallel 8 && ./ollama serve   # AGENTS.md:5-9
go build . && go run . serve                                              # Go-only iteration, AGENTS.md:15-18
```
- Pins: `LLAMA_CPP_VERSION` (`b12651`), `MLX_VERSION`, `MLX_C_VERSION` at repo root. Backends chosen with `-DOLLAMA_LLAMA_BACKENDS="cuda_v13;vulkan"` (valid: cuda_v12, cuda_v13, rocm_v7_1 (Windows only), rocm_v7_2 (Linux only), vulkan, cuda_jetpack6) and `OLLAMA_MLX_BACKENDS` (cuda_v13, metal_v3, metal_v4) (cmake/local.cmake:9-11, 459-470).
- Default is CPU-only except macOS arm64, which also builds Metal MLX (docs/development.md:21). The Go binary needs `CGO_ENABLED=1` (SQLite in the app).
- Docker: multi-stage `Dockerfile`, final image `ubuntu:24.04`, `ENTRYPOINT ["/bin/ollama"] CMD ["serve"]` (Dockerfile:296-320). Linux tarballs from `scripts/build_linux.sh`, macOS via `scripts/build_darwin.sh`, Windows via `scripts/build_windows.ps1` (step names as args).

**Test.**
```sh
go test ./...                                                 # unit tests, docs/development.md:170-176
go test -tags=integration,fast -v -count 1 ./integration/     # integration (scope tags fast|release|library), integration/README.md:7-17
```
CI is `.github/workflows/test.yaml`: native build matrix (CPU, CUDA 13, ROCm, Vulkan, MLX CUDA), `go generate` cleanliness checks for generated TS and MLX wrappers, `go test -count=1 -bench=. -benchtime=1x ./...` on three OSes, a `-race` job, `go mod tidy --diff`, and golangci-lint (.github/workflows/test.yaml:407-514 per area spec; not re-read). Integration tests are not run by any workflow in this repo.

**Release.** `release.yaml` fires on tags `v*` and builds signed macOS and Windows installers, Linux archives and Docker images; `latest.yaml` retags images after the release is published. There are seven workflows in all.

## 7. Conventions & gotchas

- **Commit titles** are `<package>: <lowercase description>`; `feat:`/`fix:`/`chore:` prefixes are explicitly bad (CONTRIBUTING.md:50-74). Tests should cover behavior, not implementation (:76-78).
- **Engine = weight format.** `IsMLX()` is `ModelFormat == "safetensors"` (server/images.go:101-103). The `ggml` runner tag survives only as a manifest label; all GGUF models go through `llama-server` (llm/server.go:105-106).
- **Streaming-first.** Most handlers stream NDJSON unless `stream` is explicitly false, and errors after the first byte arrive as an `{"error": ...}` line rather than a status code (routes.go:2645-2665).
- **Render in Go, not in the engine, by default.** A non-empty `Config.Renderer` wins over the model's Go template (server/prompt.go:147); native jinja mode is only used when the model has no renderer, parser, harmony or Go template (routes.go:2968-2990, from the chat-features spec; not re-read).
- **`format/` is not structured output.** Structured output (`format`) becomes a grammar or JSON schema inside `llm/llama_server.go:1771-1797`; `format/` only humanizes numbers and sizes.
- **One load at a time.** The scheduler serializes loads (`activeLoading`, sched.go:69-73) but serves already loaded models in parallel. Eviction picks the lowest keep-alive, then path, and ignores model size (sched.go:1615-1632, 1735-1746, from the area spec).
- **Version coupling.** `requires` in a manifest config is checked on pull against the running version (server/images.go, `checkModelRequires`); split GGUF needs Ollama >= 0.35.0 (server/create_split_gguf.go:15).
- **Windows quirks.** No symlinks for manifests, the server must be running before integration tests, and `host:port` names cannot live in the legacy tree.
- **Docs vs code.** `docs/modelfile.mdx` never mentions `ADAPTER`, `DRAFT`, `RENDERER` or `PARSER`, although the parser accepts them (model-creation area spec). README describes `ollama launch`, but the integrations list in the README is shorter than what `cmd/launch` implements (unverified count).
- **Churn.** Recent history is dominated by new-model support in `mlxrunner/` and `create/`, plus `cmd/launch` integrations.
- **Generated code.** `app/ui/app/codegen/gotypes.gen.ts` and `mlx/generated.{c,h}` are checked in and CI fails if they drift.

## 8. Where to start reading

1. `main.go`, then `cmd/cmd.go:2546` (`NewCLI`) — the whole command tree in one function.
2. `server/routes.go:2360-2459` — every HTTP route and its middleware chain; read next to `docs/api.md`.
3. `server/routes.go:3045` (`ChatHandler`) — the densest handler: model lookup, scheduling, parser choice, streaming.
4. `server/sched.go` (`getRunner` :224, `processPending` :274, `load` :545) — lifecycle, memory fit and eviction.
5. `server/prompt.go` and `model/renderers/renderer.go` — how messages become a prompt and get truncated.
6. `llm/llama_server.go:402` (`startLlamaServer`) and `:1716` (`Completion`) — how the llama.cpp child is launched and driven.
7. `manifest/manifest.go` and `server/images.go:1193` (`PullModel`) — the on-disk model store and registry pull.
8. `mlxrunner/server.go:25` and `mlxrunner/scheduler.go` — only if you care about the MLX engine; then `docs/development.md` for building.

## 9. Open questions

- `OLLAMA_AUTH` / `envconfig.UseAuth` is defined (envconfig/config.go:232) but no consumer was found under `server/` (registry-storage area spec; unverified).
- Whether any in-process GGML engine remains (`ml/`, `model/`); only the scheduler selection path was inspected. The comment at llm/server.go:105-106 says all GGUF is served by `llama-server`.
- `ErrLoadRequiredFull` appears to be produced only by test fakes in this commit, since the llama runner ignores `requireFull` (llm/llama_server.go:1146; unverified for the MLX client).
- Which workflow, if any, runs `integration/`; none found in `.github/workflows`.
- The `concurrency.group` expression in .github/workflows/test.yaml:10 contains `$${{`; effect unverified.
- Docs vs API parity (`docs/api.md` against the route table, e.g. `/api/balance`, `/api/usage`, `/v1/systemone`) was not diffed.
- `manifest.MigrateManifestLinks` has no non-test caller found by grep (manifest/manifest.go:1565; unverified).
- How `OLLAMA_NUM_PARALLEL=0` ("backend default" per envconfig help) relates to the scheduler forcing 1 for non-completion models was not traced.
- `cmd/launch`, `cmd/tui`, `app/ui/app/src` (142 React files), and the ~25 `mlxrunner/model/*` architectures were only skimmed; per-integration and per-model behavior is not specified here.
- Line numbers in the app/ and scheduler tables that came from area specs were re-checked only where noted in the report; others follow the area specs.
