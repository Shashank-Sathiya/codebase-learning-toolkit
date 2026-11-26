# Spec: inference-engines
_Paths: llama/, mlx/, mlxrunner/, LLAMA_CPP_VERSION, MLX_VERSION, MLX_C_VERSION, CMakeLists.txt (engine parts) · commit b207a5a3 · files read: ~28 (plus selection code in llm/, server/, manifest/, cmd/ outside the area)_

Skipped: mlx/include (30 vendored headers), mlx/generated.{c,h}, mlxrunner/testdata, tokenizer testdata, all `*_test.go` except by name, and the ~212 files under mlxrunner/model/* (only the registry/interface and architecture list were read).

## Purpose
Ollama has two inference backends, both run as child processes of the main server and driven over local HTTP:
1. **llama.cpp `llama-server`** for GGUF models. `llama/` holds no Go code. It holds the build and compat layer: `llama/server/CMakeLists.txt` (FetchContent of upstream llama.cpp) and `llama/compat/` (a load-time GGUF translation layer applied as a patch). The launcher is `llm/llama_server.go`, outside this area.
2. **MLX engine** for safetensors models. `mlx/` is the cgo binding to MLX-C. `mlxrunner/` is the Go runner: HTTP server, scheduler, prefix cache, model zoo.

The root CMake file states the split: "GGML backend for inference is provided by llama-server (built separately via llama/server/CMakeLists.txt using FetchContent from the pinned llama.cpp source)" (CMakeLists.txt:39-40).

## Version pins
| File | Value | Consumed at |
|---|---|---|
| LLAMA_CPP_VERSION | `b12651` | llama/server/CMakeLists.txt:112 (`file(READ ../../LLAMA_CPP_VERSION)`); comment at :111 says it is shared with the Dockerfile |
| MLX_VERSION | `fc344c986c4169d99f76b5d95ae6b4a58a359a63` | Dockerfile:208 (`COPY MLX_VERSION MLX_C_VERSION .`); also referenced by .github/workflows and cmake/local.cmake (how: unverified) |
| MLX_C_VERSION | `a26f2d584a14ec619ae8db9a09be03becd47598a` | mlx/CMakeLists.txt:23 (FetchContent of ml-explore/mlx-c) |

## Key types
| name | file:line | role |
|---|---|---|
| `llm.LlamaServer` (interface) | llm/server.go:59 | Common backend contract (Load, Completion, Chat, Embedding, Tokenize, Ping, Close, MemorySize, Pid...). Both engines implement it. |
| `llamaServerRunner` | llm/llama_server.go:147 | llama.cpp implementation; `IsLlamaCPP` is a type assertion to it (llm/server.go:91) |
| `mlxrunner.Client` | mlxrunner/client.go:37 | Parent-side MLX implementation of `llm.LlamaServer` (spawns and talks to the subprocess) |
| `mlxrunner.Runner` | mlxrunner/runner.go:105 | Child-side state: Model, weights scope, Tokenizer, Sampler, prefix cache, grammar engine, speculation, mlxThread |
| `request` / `evaluationRequest` / `speechRequest` | mlxrunner/runner.go:33,73,85 | Three queued request kinds sharing one admission and slot limit via `queuedRequest` (runner.go:99) |
| `batchScheduler` / `batchSlot` / `batchRequest` | mlxrunner/scheduler.go:66,22,50 | Continuous-batching scheduler over parallel slots |
| `batch.Batch` | mlxrunner/batch/batch.go:7 | Per-forward input: `InputIDs` (B,L), `SeqOffsets`, `SeqQueryLens`, `Hidden`, `Media`, `Layout`, `Memo` |
| `model.Model` (interface) | mlxrunner/model/model.go:14 | LoadWeights, NewCaches, Forward, Unembed, Tokenizer, MaxContextLength |
| `model.DraftModel`, `BlockDraft`, `SelfDraft`, `BlockSelector` | mlxrunner/model/model.go:43,61,77,83 (approx) | Speculative-decoding extension interfaces |
| `cache.Cache` / `Layer` / `Snapshot` | mlxrunner/cache/cache.go (Layer ~10, Cache ~19, Snapshot ~75; approx) | Per-request cache slot, forward-time view, restorable state |
| `KVCache`, `RotatingKVCache`, `RecurrentCache`, `HiddenCache` | cache/kvcache.go:24, rotating.go:14, recurrent.go:28, hidden.go:9 | Full attention, sliding window, recurrent (conv + delta state), draft-conditioning hidden states |
| `prefixCache` / `cacheSession` / `trieNode` | mlxrunner/prefix_cache.go:47,69; cache_trie.go:17 | Radix-trie of token prefixes with cache snapshots, shared reuse across requests |
| `mlxthread.Thread` | mlx/mlxthread/thread.go:14 (approx) | Dedicated OS-thread worker; all MLX calls must run on it |
| `manifest.RunnerMLX/GGML/LlamaCPP` | manifest/manifest.go:35-37 | Runner tags `"mlx"`, `"ggml"`, `"llamacpp"` in manifest lists |

## Key functions / entry points
| name | file:line | what it does |
|---|---|---|
| `mlxrunner.Execute(args)` | mlxrunner/server.go:19 | Child process entry. Parses `--model --port --ctx-size --verbose`; starts the MLX thread; `mlx.CheckInit`; selects GPU (CUDA device check) or CPU; builds the Runner, loads the model, registers HTTP routes, runs |
| `Runner.Load` / `loadModel` | runner.go:128,142 | `model.Open` -> `model.New` -> load tensors -> `m.LoadWeights` -> optional draft -> set tokenizer/context length -> build prefix cache, sampler, speculation, grammar engine |
| `loadTensorsFromManifest` | runner.go:371 | Loads each tensor blob via `mlx.Load`, dedups by digest, remaps `.scale` to `_scale` and `.bias` to `_qbias` (quantized) |
| `modelShapes` | runner.go:264 | Runs one-token Forward without eval to get vocab width and per-context cache bytes (feeds parallelism) |
| `Runner.Run` | runner.go:437 | errgroup of `runBatchRequests` plus `http.ListenAndServe` |
| `runBatchRequests` / `batchScheduler.step` / `decode` / `decodePlain` | scheduler.go:190,469,615,715 | Main loop. Per round: drain responses, at most one prefill chunk or evaluation forward (rotating `nextPrefill`), then one batched decode |
| `Runner.Prepare` | pipeline.go:102 | Tokenizes and validates a request, compiles grammar, prepares media |
| `prefillCursor.step`, `prefillChunkSize()` | pipeline.go:200,23 | Chunked prefill; chunk size is 2<<10 = 2048 tokens |
| `pipelinedDecoder` | pipeline.go:344 | Async-pipelined decode (forward, constrain via grammar, sample, drain) |
| `prefixCache.begin/beginAt` | prefix_cache.go:103,112 | Finds the best trie match, restores snapshots, aligns caches, returns a `cacheSession` |
| `cache.Batch(rows)` | cache/batch.go:28 | Builds shared `Layer` views over several requests' caches (equal query lengths, unpadded) |
| `defaultParallelism`, `parallelContextLength` | parallel.go:22 (approx),13 | Picks slots 8/4/2/1 from memory headroom minus a 4 GiB workspace |
| `mlxrunner.NewClient` | client.go:58 | Creates the parent-side client |
| `Client.Load` | client.go:429 | Spawns `<ollama exe> runner --model <name> --port <p> --ctx-size <n>` (client.go:475) |
| `startLlamaServer` | llm/llama_server.go:402 | Spawns `llama-server` with `--model --port --host 127.0.0.1 --no-webui --offline -c ctx*parallel -np ...` (llama_server.go:419-428) |
| `FindLlamaServer` | llm/llama_server.go:393 | Locates the `llama-server` binary in lib/ollama |
| `llm.NewLlamaServer` | llm/server.go:107 | Clamps num_ctx to training context, reads `OLLAMA_KV_CACHE_TYPE`, calls `NewLlamaServerRunner` |
| `model.New(root)` | mlxrunner/model/model.go:142 | Reads `config.json` from the manifest, takes `architectures[0]`, looks it up in `registry` (errors "unsupported architecture") |
| `model.Register` / `RegisterDraft` | model.go:101,113 | init()-time registration by architecture string; panics on duplicates |

## Engine selection (how a model gets its engine)
Selection happens in two stages, both outside `mlxrunner/`.
1. **Manifest runner preference** (what to pull or resolve from a manifest list). `runnerPreferences()` returns `[mlx, llamacpp, ggml]` on darwin/arm64 and `[llamacpp, ggml, mlx]` elsewhere (manifest/manifest.go:854-859). `MetadataForConfig` tags safetensors as runner `mlx` and gguf as runner `ggml` (manifest.go:884-891). The user can force a runner via the hidden `--runner` flag on `run` and `pull` (mlx, ggml, llamacpp; cmd/cmd.go:2639,2677) or the API runner field (`normalizeRunner`, server/routes.go:225-237, accepts aliases like "mlxrunner", "llama.cpp").
2. **Scheduler launch** (what process to start). `Model.IsMLX()` is simply `Config.ModelFormat == "safetensors"` (server/images.go:101-103). In `Scheduler.load`, if `!req.model.IsMLX()` the scheduler reads GGUF metadata (`llm.LoadModel`) and calls `newServerFn`, i.e. `llm.NewLlamaServer`; otherwise it calls `mlxrunner.NewClient(ShortName, NumCtx, numCtxAuto)` (server/sched.go, else branch at about :631).
   - So **the on-disk weight format decides the engine**. There is no per-architecture fallback from MLX to llama.cpp inside this area.
   - After load, the recorded runner name is `mlx` for MLX models, and `llamacpp` whenever the live server is a llama-server, even if the manifest said ggml (server/sched.go:738-745).
   - Non-completion llama.cpp models are forced to `numParallel = 1`; MLX owns its own batching (sched.go, start of `load`, about :543-548).
3. The `ggml` runner tag is now a manifest label only. `NewLlamaServer` says "All GGUF models are served via the upstream llama-server subprocess" (llm/server.go:106). No separate in-process GGML engine was found in the scanned code (unverified for the whole repo).

## How each backend is launched as a runner
- **llama.cpp**: the server spawns `llama-server` (single binary that dynamically loads GPU backends; llm/llama_server.go:391-392) on a free localhost port (found by listen-and-close, :408-418). Env and lib paths come from `SetupLlamaServerCommandEnv` (:509). Flags are added piecemeal: jinja, mmproj, draft/MTP, LoRA (warns deprecated), load mode, `--cache-type-k/v`, flash attention, batch, `-ngl` only if the user set num_gpu, `-t`, main GPU, context shift (:419-478). `decision` models use `-np 16 --kv-unified --cache-ram 0` (:432-434). The process is added to a job object (`AddRunnerToJob`, :496). Windows uses `LlamaServerSysProcAttr` (llm_windows.go).
- **MLX**: the same `ollama` executable is re-invoked with a hidden `runner` subcommand (cmd/cmd.go:2754-2760 calls `mlxrunner.Execute(os.Args[2:])`; client.go:475). The child gets library paths (`LD_LIBRARY_PATH` on Linux, `PATH` on Windows; client.go:490-518), `CUDA_PATH` if a toolkit is found (:525), and on Metal defaults `MLX_METAL_RESIDENCY_REFRESH_INTERVAL_MS=1000` unless already set (:484-485). It binds `127.0.0.1:<port>` (`runner.Run("127.0.0.1", ...)` at the end of `Execute`).
- **MLX runner HTTP API** (server.go routes): `POST /v1/completions` (JSONL stream), `GET /v1/status` (progress, context length, memory, embedding dims), `POST /v1/tokenize`, `/v1/detokenize`, `/v1/embeddings`, `/v1/score`, `/v1/audio/speech`, `/v1/models`. Legacy aliases `GET /health`, `POST /load`, `POST /completion` are 308 redirects to the `/v1/*` paths (final route loop in `Execute`).

## mlx package (cgo layer)
- Go plus a thin C shim. The MLX-C library is **dlopen'd at runtime**, not linked: `mlx/dynamic.go` finds `libmlxc.so` / `libmlxc.dylib` / `mlxc.dll` (dynamic.go:50-60) in the `lib/ollama` variant subdirs. `generated.c/.h` come from `mlx/generator`.
- `OLLAMA_LLM_LIBRARY` values starting with `mlx_` (e.g. `mlx_metal_v3`) force one variant; other values are ignored (dynamic.go:312-318). Variants per cmake/local.cmake:11: `cuda_v13;metal_v3;metal_v4`.
- `CheckInit()` returns the load error (dynamic.go:28). `mlxrunner.CheckRuntime` (client.go:85) checks `mlx.LoadedLibraryPath()` in the parent before scheduling.
- Op files: ops.go, fast.go, array.go, compile.go (graph compile; `mlx.EnableCompile()` is called in loadModel), scope.go (`Scope`, `ScopedArrays`, `Collect` for array lifetime), memory.go, cuda.go, plus fused or custom kernels (gated_delta, mamba2_scan, relative_attention, topk, route_topk, short_gather_qmm, nvfp4/mxfp8 activation...). Subdirs: `mlxthread/` (single-thread worker), `quant/`, `compat/`, `mlxtest/`, `generator/`.
- `mlx/CMakeLists.txt` sets `MLX_BUILD_SAFETENSORS=ON`, `MLX_BUILD_GGUF=OFF`, `BUILD_SHARED_LIBS=ON`, and fetches mlx-c at `MLX_C_VERSION` (:9-31).

## mlxrunner subpackages (summary)
| dir | contents |
|---|---|
| `batch/` | single file, `Batch` and `MediaItem` (above). `Batch.Row(i)` returns a memoized single-row view |
| `cache/` | `Cache`/`Layer`/`Snapshot` interfaces; `KVCache` (step=256 growth, lazy snapshots, kvcache.go:38-40), `RotatingKVCache` (sliding window, ring buffer; also an "ordered window" variant), `RecurrentCache` (conv and delta state for linear-attention/SSM models), `HiddenCache` (draft conditioning), `cache.Batch` (shared forward views), `EstimateMemory` (memory.go:9) |
| `nn/` | layer helpers: linear, embedding, norm, rope, sdpa, conv, multilinear, recurrent |
| `sample/` | `sample.Options` (temperature, top-p/k, min-p, penalties, seed, logprobs) and `Result` (token, logprob, top-K) tensors shaped [B] |
| `tokenizer/` | BPE tokenizer loaded from HF-style files (load, encode, decode, pretokenizer, added tokens) |
| `xgrammar/` | structured-output (grammar) bindings; `grammar.go` in the parent wires it |
| `model/` | `model.go` registry plus ~25 architecture packages registered in `model/architectures/architectures.go`: llama, qwen3, qwen3_5, qwen3_5_moe, qwen4_exp, gemma4, gemma4embedding, glm4_moe_lite, lfm3, nemotron_h, cohere2_moe, laguna, laya, inkling2, ripple, strands, phonon, flint, kev, glimmer, clef, d1, dflash (draft), decisionqwen, autotrustdecision |
| top-level | speculate*.go, dflash.go, mtp.go, verify.go (speculative decoding); score.go, embed.go, speech.go, media.go, grammar.go, retention.go (history retention under memory pressure), status_memory.go, utf8_buffer.go |

## Forward pass / batch / KV cache organization (mlxrunner)
- Per request: `prefixCache.begin` matches the token sequence (plus media-item keys) against a trie (`findBestMatch`, cache_trie.go:107), restores snapshots into the live caches (`restoreSnapshots`, prefix_cache.go:364), and aligns offsets (`alignCaches`, :395).
- Prefill runs in chunks (`prefillChunkSize` 2048, pipeline.go:23) planned so that snapshot offsets and media atoms fall on chunk boundaries (`planPrefill`, :31). The last prompt token is held back as the decode seed (`end := length - 1`). Snapshots are scheduled via `PrepareSnapshots` on caches so state interior to a batched write is captured (comment in cache/cache.go on `PrepareSnapshots`).
- Decode: `Model.Forward(b *batch.Batch, []cache.Layer)` returns `(hidden, auxHidden)`, then `Unembed(hidden)` gives logits (interface at model.go:24-31; used in `modelShapes`, runner.go:~283-286). Sampling uses `sample.Sampler`. With several active slots, `cache.Batch(rows)` stitches the per-request caches into shared Layer views, but only for equal query lengths and without padding (cache/batch.go:19-28). Each `Cache` is single-request and owns its slot. A `Layer` can be a temporary multi-request view that does not own its caches (cache.go:10-13).
- `KVCache` assumes B=1 (comment above `KVCache.Update`, kvcache.go:~41: "Assumes B = 1; heterogeneous batches are not supported"). Batching comes from `cache.Batch`, not from batched storage.
- Speculative decoding: target `Forward` returns aux hidden for a `DraftModel`; drafts may be separate manifest layers (`model.NewDraft`) or inline (`SelfDraft`) (runner.go:~180-195 in loadModel).
- MLX thread affinity: all MLX work runs on one `mlxthread.Thread` via `worker.Do` / `onMLX` (server.go `Execute`, scheduler.go:183).

## Behavior & invariants
- Child must have MLX available or startup fails: "MLX not available" (server.go, `mlxthread.Start` callback); CUDA devices are validated, else "MLX CUDA initialization failed".
- If no GPU is available, MLX still runs on CPU (log `device=cpu`; server.go, same callback).
- `/v1/completions` returns 400 if `runner.Sampler == nil` (embedding, scorer, speech-only models) and 503 "runner queue is full" when the admission channel is full. Admission capacity is `parallel + OLLAMA_MAX_QUEUE` (server.go, `admission := make(chan ...)`).
- Embedding or Scorer models skip creating the cache, sampler, spec and grammar (runner.go, loadModel, `model.Scorer` and `EmbeddingDim` early returns).
- Speech-only models (no tokenizer) return early from loadModel (runner.go, `SpeechModel` check).
- On Metal, loaded tensors are eval'd with CPU reads before any weight graph exists (runner.go, `mlx.MetalIsAvailable()` pre-pass in loadModel).
- Wired memory is limited to `min(active, recommended working set)` (runner.go:329-355).
- Parallelism: when `parallel <= 0` and Metal is available, slots derive from `defaultParallelism` (8/4/2/1). Otherwise `r.parallel` is the env value. Context for sizing is capped at 256K tokens (parallel.go:13-17).
- Model registration is by `architectures[0]` of `config.json`; duplicate registration panics (model.go:101-110, 142-170).
- The llama compat layer is a build-time patch (`001-llama-cpp-hooks.patch`, 110 lines) touching `src/llama-model-loader.cpp` and `tools/mtmd/mtmd-model.cpp`; the bulk logic lives in `llama-ollama-compat.cpp` (3507 lines). It is skipped when `OLLAMA_LLAMA_CPP_SOURCE` is set (llama/compat/README.md intro; llama/server/CMakeLists.txt:114-119). The README calls it temporary, with removal as the end state.

## Interactions
- Called by: `server/sched.go` (creates Clients and servers), `cmd/cmd.go:2754` (`runner` subcommand to `mlxrunner.Execute`), `server/create.go` (imports mlxrunner; purpose unverified).
- Calls: `manifest` (blob paths, tensor layers, `ReadConfig`), `discover` (MemoryMonitor in scheduler.go; headroom in parallel.go), `llm` (request/response types), `envconfig` (NumParallel, MaxQueue, LogLevel).
- llama.cpp contracts that `llm/llama_server.go` and `discover/native_probe*.go` depend on are listed in llama/README.md ("What to review").

## Configuration
- Files: `LLAMA_CPP_VERSION`, `MLX_VERSION`, `MLX_C_VERSION`.
- Env: `OLLAMA_LLM_LIBRARY` (mlx_* variant pin, dynamic.go:312), `OLLAMA_NUM_PARALLEL`, `OLLAMA_MAX_QUEUE`, `OLLAMA_KV_CACHE_TYPE` (llama.cpp only; llm/server.go:116), `MLX_METAL_RESIDENCY_REFRESH_INTERVAL_MS` (client.go:484), `OLLAMA_LLAMA_CPP_SOURCE` and `FETCHCONTENT_SOURCE_DIR_LLAMA_CPP` (build).
- CMake: `OLLAMA_LLAMA_BACKENDS` (cuda_v12, cuda_v13, rocm_v7_1, rocm_v7_2, vulkan, cuda_jetpack6) and an MLX backend list (cuda_v13, metal_v3, metal_v4) in cmake/local.cmake:9-11; `OLLAMA_BINARY_MLX_C_LIBRARY` for prebuilt MLX-C (local.cmake:19). Build rpath is `$ORIGIN` or `@loader_path` (CMakeLists.txt:42-51).
- Runner flags: `--model`, `--port`, `--ctx-size`, `--verbose` (server.go, flagSet block).

## Error handling & edge cases
- llama-server not found yields an error telling the user to run `cmake -S llama/server --preset cpu && cmake --build --preset cpu` (llama_server.go:396).
- GGUF load failures: sched wraps `gguf.ErrUnsupported` or "failed to load model" with a "try `ollama pull`" hint (sched.go, after `newServerFn`, about :617-624).
- MLX client: startup waits report subprocess stderr; messages "mlx runner failed", "mlx runner exited unexpectedly", "timeout waiting for mlx runner" (client.go:104-111).
- Panic safety: `skipCleanupOnPanic` (pipeline.go:168); pipeline_panic_test.go exists for it.
- Request cancellation: `step` finishes slots whose `Ctx` errored (scheduler.go, start of `step`, ~:474-479).
- A queued-but-unadmitted request is rejected without blocking (runner.go:47-58).
- Unknown architecture: "unsupported architecture: <arch>" (model.go, in `New`).

## Tests
- mlxrunner: runner_test, scheduler_test, pipeline_test, pipeline_panic_test, prefill_test, prefix_cache{,_scenario,_shared}_test, request_test, retention{,_scheduling}_test, ripple_test, speculate_*_test, score/embed/speech/media/grammar tests, client_test, status_memory_test, utf8_buffer_test. Cache has batch, hidden, lazy, memory, ordered, recurrent, retention, rotating, snapshot_capture tests. Tokenizer has reference and GGML-parity tests (tokenizer_ggml_parity_test.go). Contents were not read; this is from file names only.
- mlx: kernel-parity tests (fused_kernels, gated_delta, mamba, relative_attention, topk, short_*), `thread_test`, `path_test`, `cuda_test`, `memory_test`, plus `mlxtest/` (names only).
- llama/: no Go tests. A workflow `.github/workflows/test-llamacpp-update.yaml` exists (contents not read).

## Recent changes (git log -15 on the area)
b207a5a3 compact Engram history buffers; 784dd544 and 924cc286 inkling2 speed work; 900e1469 llama.cpp bump to b12651 and remove jetpack5; 318ee284 share tensor helpers across architectures; 2bd4d6aa fuse Inkling residual mixing on Metal; cecac8bf add Inkling 2 Mini; 0b243a14 default parallelism from available memory; 73ee71dd adapt saved history to memory pressure; b8db8d5b reuse saved prefixes across request slots; db5266a7 batch speculative verification; 9a4b136e cmake support for compatible binary MLX-C and XGrammar; 6140670f MLX and MLX-C version bump. Direction: continuous batching, shared prefix cache, memory-aware parallelism, speculative decoding, and many new architectures in MLX; llama.cpp stays pinned and bumped by tag.

## Facts suitable for quiz questions
1. `LLAMA_CPP_VERSION` is `b12651` (LLAMA_CPP_VERSION:1; read by llama/server/CMakeLists.txt:112).
2. MLX-C is fetched at the commit in `MLX_C_VERSION` via FetchContent from github.com/ml-explore/mlx-c (mlx/CMakeLists.txt:23-31).
3. The `llama/` directory contains no Go source; it holds only `README.md`, `compat/` and `server/` (git ls-files llama).
4. The MLX runner is the same ollama binary run as `ollama runner --model <m> --port <p> --ctx-size <n>` (mlxrunner/client.go:475; cmd/cmd.go:2754-2760).
5. Engine is chosen by weight format: `IsMLX()` is `ModelFormat == "safetensors"` (server/images.go:101-103); non-MLX goes to `llm.NewLlamaServer` and MLX to `mlxrunner.NewClient` (server/sched.go, about :631).
6. On darwin/arm64 the manifest runner preference order is mlx, llamacpp, ggml; elsewhere llamacpp, ggml, mlx (manifest/manifest.go:854-859).
7. MLX prefill chunk size is 2048 tokens (`2 << 10`, mlxrunner/pipeline.go:23-25).
8. `defaultParallelism` tries 8, 4, 2 slots after reserving a 4 GiB workspace (mlxrunner/parallel.go:13,22-30).
9. MLX models are registered by `config.json` `architectures[0]` via `model.Register` (mlxrunner/model/model.go:142-170, 101).
10. `cache.Batch` requires equal query lengths and does not own or rearrange the underlying caches (mlxrunner/cache/batch.go:19-28).
11. MLX-C is dlopen'd as `libmlxc.so` / `libmlxc.dylib` / `mlxc.dll` and `OLLAMA_LLM_LIBRARY=mlx_*` pins a variant (mlx/dynamic.go:50-60, 312-318).
12. The mlxrunner HTTP legacy paths `/health`, `/load`, `/completion` are 308 redirects to `/v1/status`, `/v1/models`, `/v1/completions` (mlxrunner/server.go, final route loop).

## Open questions
- Line numbers marked "~" or "approx" came from sed offsets and were not re-verified one by one; cache.go interface line numbers in particular are approximate.
- Whether any in-process "ggml" engine still exists elsewhere (`ml/`, `model/`, `runner/`); only the scheduler path was inspected.
- How MLX_VERSION is consumed beyond Dockerfile:208 (cmake/local.cmake and CI workflows reference it; not opened).
- Contents of `mlxrunner/model/*` architecture packages, `xgrammar/`, `speculate*.go`, and `retention.go` were not read in depth.
- `server/create.go` use of the `mlxrunner` import is unverified.
- llama/server/CMakePresets.json presets and GPU backend wiring were not read.
