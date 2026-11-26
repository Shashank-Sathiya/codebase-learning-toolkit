# Spec: scheduler-runner
_Paths: server/sched.go, llm/, ml/, discover/, envconfig/ (scheduling settings) · commit b207a5a3 · files read: ~10 fully/partially (sched.go, llm/server.go, llm/llama_server.go, llm/status.go, llm/model_split.go, envconfig/config.go, ml/device.go, discover/gpu.go, discover/runner.go; others grepped only)_

Skipped: *_test.go bodies (only test names listed), generated/vendored code, platform-specific discovery (native_probe_*, vulkan*, amd.go, rocm_windows.go) and mlxrunner (outside paths; referenced only via sched.go).

## Purpose
`server/sched.go` decides when a model is loaded, reused, reloaded, or evicted. It serialises loads, tracks per-runner ref counts and keep-alive timers, and decides whether a model fits next to already-loaded ones. `llm/` spawns and talks to the upstream `llama-server` subprocess over HTTP on 127.0.0.1 and parses its logs for memory accounting. `discover/` enumerates GPUs and system memory. `ml/` defines device types and helpers. `envconfig/` holds the env knobs.

## Key types
| name | file:line | role |
|---|---|---|
| LlmRequest | server/sched.go:32 | One pending load/use request: ctx, model, opts, sessionDuration (keep-alive), success/err channels, auto flags (numCtxAuto/numBatchAuto/useMMapAuto), oomRetryAttempted |
| Scheduler | server/sched.go:60 | Channels (pending/finished/expired/unloaded), `loaded` map under `loadedMu`, `activeLoading`, injectable fns (loadFn, newServerFn, getGpuFn, getSystemInfoFn) |
| runnerRef | server/sched.go:1375 | A loaded model: refCount, expireTimer, sessionDuration, expiresAt, gpus, vramSize/totalSize, pid, embeds `*api.Options` |
| ByDurationAndName | server/sched.go:1611 | Sort order for eviction candidates |
| loadedModel | server/sched.go:1800 | Snapshot for status reporting |
| LlamaServer (interface) | llm/server.go:59 | Load, Ping, WaitUntilRunning, Completion, Chat, Embedding, Tokenize, Close, MemorySize, VRAMByGPU, Pid, GetPort, GetDeviceInfos, HasExited, ContextLength |
| LlamaServerConfig | llm/server.go:80 | DisableJinja, ContextShift, EnableMTP, draft model paths, ManifestDigest |
| llamaServerRunner | llm/llama_server.go:149 | Concrete LlamaServer: process handle, port, HTTP client, parsed memory/VRAM maps, `sem` (weighted semaphore = numParallel) |
| llamaServerLaunchConfig | llm/llama_server.go:199 | Everything needed to (re)start the subprocess |
| ServerStatus | llm/server.go:123 | Ready, NoSlotsAvailable, Launched, LoadingModel, NotResponding, Error |
| StatusWriter | llm/status.go:11 | Captures last error lines from subprocess output (8 KiB cap, status.go:17) |
| memoryParsingWriter | llm/llama_server.go:2951 | Wraps the output; regex-parses buffer sizes and "MiB free" lines |
| DeviceInfo / DeviceID / SystemInfo | ml/device.go:28 / :16 / :84 | GPU identity (ID+Library), Total/FreeMemory, Integrated flag; host total/free/swap |
| RunnerDiscovery / FilteredRunnerDiscovery | ml/device.go:498 / :507 | Interfaces runners implement so discovery can query live runners |

## Key functions / entry points
| name | file:line | what it does |
|---|---|---|
| InitScheduler | server/sched.go:122 | Builds scheduler; channel buffers = OLLAMA_MAX_QUEUE; wires llm.NewLlamaServer, discover.GPUDevices, discover.GetSystemInfo |
| (s) getRunner | server/sched.go:224 | Entry from routes: clamps NumCtx>=4 (>=2048 for vision/projector), reuses loaded runner if `!needsReload`, else enqueues; full queue gives ErrMaxQueue |
| (s) Run | server/sched.go:263 | Starts `processPending` and `processCompleted` goroutines |
| processPending | server/sched.go:274 | Single-threaded decision loop: reuse / reload / evict / load |
| processCompleted | server/sched.go:416 | Handles finished requests (refCount--, timers) and expired events (unload + VRAM wait) |
| useLoadedRunner | server/sched.go:524 | refCount++, stop timer, apply requested keep-alive, hand runner to caller, spawn goroutine that signals finish on ctx.Done |
| (s) load | server/sched.go:545 | Reads GGUF metadata, predicts VRAM, picks GPUs, preflight fit check, spawns server, waits, registers runnerRef |
| reloadReason / needsReload | server/sched.go:1425 / :1420 | Why a loaded runner can't serve a request (options, adapters, projectors, context shift, ping failure) |
| findRunnerToUnload | server/sched.go:1718 | Picks eviction victim |
| evictAllAndWait | server/sched.go:1644 | OOM-retry path: expire every other runner and wait for each unload |
| expireRunner | server/sched.go:1767 | Forces unload (used by routes, e.g. keep_alive=0) |
| expireRunnersForRuntimeOOM | server/sched.go:1686 | On a runtime OOM error, expire all loaded runners |
| waitForVRAMRecovery | server/sched.go:1489 | After unload, poll GPU free memory until ~75% of runner's VRAM is back or timeout |
| updateFreeSpace | server/sched.go:1332 | Lowers each GPU's FreeMemory to TotalMemory minus sum of loaded runners' VRAMByGPU |
| selectLlamaServerPlacement | server/sched.go:1005 | Picks single best-fit GPU or best GPU group by library |
| availableMemoryForLoad | server/sched.go:961 | Free memory; for iGPUs uses min(GPU free, system free) |
| NewLlamaServer | llm/server.go:107 | Clamps NumCtx to train ctx, reads OLLAMA_KV_CACHE_TYPE, calls NewLlamaServerRunner |
| NewLlamaServerRunner | llm/llama_server.go:944 | Builds launch config, materialises split GGUF, starts the process |
| startLlamaServer | llm/llama_server.go:402 | Picks a free localhost port, builds CLI args, `exec.Command`, joins Windows job object |
| (r) Load / WaitUntilRunning | llm/llama_server.go:1146 / :1386 | Polls `/health` every ~250 ms until ready, exited, or stall timeout |
| (r) Close / stopProcess | llm/llama_server.go:2808 / :2812 | `Process.Kill()` then waits on `done` channel |
| (r) MemorySize / VRAMByGPU / GetDeviceInfos | llm/llama_server.go:2875 / :3094 / :2837 | Memory accounting from parsed logs |
| PredictServerVRAM | llm/llama_server.go:2918 | Heuristic: file size + f16 KV estimate (deliberately conservative) |
| GPUDevices | discover/runner.go:36 | Cached bootstrap discovery via helper runs, then refresh using live runners |
| GetSystemInfo | discover/gpu.go:21 | Host total/free/swap memory |

## Behavior & invariants
**Load/unload lifecycle**
- One load at a time: `activeLoading` holds the in-progress server; `load` panics if a retry targets a different model path than `activeLoading` (server/sched.go:641-648, comment at :69-72).
- Scheduler map key is ModelPath (or NUL-joined shard paths); safetensors/image models fall back to `manifest:`/`digest:`/`name:` keys (server/sched.go:143-167).
- `processPending` runs requests serially. For each: reuse runner if `reloadReason==""` (:304-313); else if runner exists but must reload, expire it (:305-307); else if `maxRunners>0 && loaded>=maxRunners`, evict one (:314-316); otherwise attempt load (:317-377).
- If `OLLAMA_MAX_LOADED_MODELS` is unset (0), max = 3 * max(#GPUs,1) (`defaultModelsPerGPU=3`, server/sched.go:118,329-340). With NumGPU==0 it still counts discovered GPUs.
- First model (`loadedCount==0`) loads with requireFull=false; additional models use requireFull=true and a `true` return means "evict something" (server/sched.go:346-363).
- When a runner is chosen for eviction, its timer is stopped, sessionDuration set to 0, and an expire event is queued if refCount<=0; the loop then blocks on `unloadedCh` (:386-407).
- Expire handling refuses to unload while refCount>0 and re-queues after 10 ms (:466-476). Unload deletes from `loaded`, then blocks on VRAM recovery before signalling `unloadedCh` (:507-515). A runner whose pid differs from the loaded one is an orphan: only unloaded, not removed (:490-500).
- After a successful `Load`, runnerRef is registered with `loading=true` and refMu held; a goroutine runs `WaitUntilRunning`, then refCount++ and sends the runner on `successCh` (:746-803). On wait failure the runner is queued as expired (:784-790).

**Keep-alive**
- Default session duration is `envconfig.KeepAlive()` (5 min default; negative = effectively infinite, MaxInt64) unless the request overrides it (server/sched.go:555-558; envconfig/config.go:129-146).
- When refCount hits 0: duration<=0 expires immediately; otherwise a `time.AfterFunc` timer is created or reset, and `expiresAt` is set (server/sched.go:432-460). A new request stops the timer (:528-531) and overwrites sessionDuration if provided (:532-534).
- `expireRunner` (used for explicit unload) sets sessionDuration=0 and expiresAt=now (:1785-1790).

**Eviction choice**
- Candidates are sorted by sessionDuration ascending (as uint64, so a negative duration sorts last), then by model path (:1615-1632). First idle (refCount==0) wins; if none idle, the first in sorted order (:1735-1746). Size is not considered (TODO at :1634).

**Fit decision**
- Pre-flight when `requireFull`, no explicit partial NumGPU, other models loaded, and GPUs present: evict if `predictedForLoad > freeMemory*80/100` (server/sched.go:592-606). `predictedForLoad = PredictServerVRAM + batch memory`.
- `PredictServerVRAM = file size + 2*layers*kvHeads*headDim*numCtx*2` bytes (llm/llama_server.go:2931-2933). Context used is `effectiveCtx * numParallel` capped at train ctx (server/sched.go:844-846).
- Batch memory allowance: 2 GiB for batch>=2048, 768 MiB for >=1024, else 0 (llm/llama_server.go:113-122). Applies to completion models and "decision" models (:105-108).
- Layer placement itself is delegated to llama-server auto-detection (`-ngl` only passed if NumGPU>=0 explicitly; llm/llama_server.go:463-471). `llamaServerRunner.Load` ignores `requireFull` (:1146) and just waits for health, so ErrLoadRequiredFull is only returned by test fakes/other implementations in this commit (`llm/server.go:20`, handled at sched.go:672-682) (unverified for MLX client).
- Per-GPU free memory is capped by loaded-runner accounting in `updateFreeSpace` (min of reported free vs total minus predicted) (:1363-1368).
- Per-GPU headroom logged as `FreeMemory - GpuOverhead - MinimumMemory()`; MinimumMemory is 457 MiB, 512 MiB on Metal (ml/device.go:110-116; sched.go:658-668).
- Placement: with >1 GPU and NumGPU!=0, group by library (`ml.ByLibrary`); explicit MainGPU wins; else unless `OLLAMA_SCHED_SPREAD`, choose the single GPU that fits the prediction; otherwise best group by available memory (server/sched.go:1005-1064). Single-GPU choice sets MainGPU=0 (:1066-1070).
- Auto context/batch: `numCtxAuto`/`numBatchAuto` mean the value is derived; reload checks ignore differences when both runner and request are auto (:1443-1451). Auto batch is 512 default, 1024 for ctx>4096, 2048 for ctx>32768, stepped down if prediction exceeds 80% (or headroom 75%/60%) of available memory (:858-948). CUDA without flash attention uses 256 on GPUs <=8 GiB when ctx>4096, else 512 (:866-901).
- mmap defaults: disabled for CPU-only, Windows+CUDA, and Metal partial offload (:1191-1210); on Linux with discrete GPUs, disabled under host memory pressure (free < model + loaded mmap + max(8 GB, 10% total)) (:1260-1293).

**OOM / failure handling**
- Load error that is OOM and request numCtxAuto: lower ctx (>32768 -> 32768, >4096 -> 4096), recompute batch, set `oomRetryAttempted`, return true (retry) (server/sched.go:692-707, :950-958). Otherwise if other models are loaded, evict all others and retry once (:708-712). Anything else is returned on `errCh` (:714-715).
- In `processPending`, a retry with `oomRetryAttempted` calls `evictAllAndWait` then `continue`s (:370-375).
- Runtime OOM from request handlers calls `expireRunnersForRuntimeOOM` (routes.go: 840, 942, 1081, 1393, 1480, 3480, 3578).

**Reload triggers** (`reloadReason`, server/sched.go:1425-1479): no Options; request needs context shift but runner launched without (:1457); adapters or projectors differ; options differ (`reflect.DeepEqual` on `api.Runner`, skipped for MLX); `Ping` fails. Ping timeout 10 s, 2 min while still loading (:1430-1433). NumGPU<0 on the request neutralises NumGPU comparison (:1452-1455).

**Server <-> runner subprocess**
- Runner is the upstream `llama-server` binary found via `FindLlamaServer` (llm/llama_server.go:393). Port: bind `localhost:0`, read port, close, reuse; falls back to random 49152-65535 (:408-420). Listens on 127.0.0.1 with `--no-webui --offline` (:424-428).
- Context passed is `NumCtx * numParallel` with `-np numParallel` (:429-437). "Decision" models force `-np 16 --kv-unified --cache-ram 0` (:434-436).
- Concurrency in Go: `sem = semaphore.NewWeighted(numParallel)` acquired in Completion, Chat, Embedding (llm/llama_server.go:1724, 2095, 2557).
- HTTP client disables keep-alives and proxies (:219-226). Health: GET `/health` mapping "ok"/"loading model"/"no slot available" (:1339-1356); NoSlots retried up to 10x at 5 ms (:1359-1376).
- `WaitUntilRunning` is a stall timer, not an absolute timeout: deadline = last log activity + `OLLAMA_LOAD_TIMEOUT` (default 5 min), extended on each log write or a change to "loading model" (llm/llama_server.go:1390-1460; envconfig/config.go:149-163). It polls with a 200 ms context every 250 ms. OOM-looking errors (other than "retrying without pipeline parallelism") abort with an OOM error (:1469-1481).
- Process lifetime: reaper goroutine `cmd.Wait()` closes `done` (:1118-1126). Close = Kill + wait. On Windows the child is placed in a job object (`AddRunnerToJob`, :501).
- Projector OOM: one retry of the whole process with the projector forced to CPU (`retryWithMMProjCPUOffload`, :1188-1206).
- Memory accounting: `memoryParsingWriter` regexes `using device X ... N MiB free` and `<dev> <kind> buffer size = N MiB` (llm/llama_server.go:2972-2976); results feed MemorySize, VRAMByGPU, GetDeviceInfos. GetDeviceInfos reports min(accounted free, system-free-at-load minus used) (:2837-2871). If nothing parsed, MemorySize falls back to file size (:2906-2911).
- Load mode: iGPU with Vulkan -> `--load-mode mmap`; CUDA/ROCm iGPU on Linux -> `dio`, Windows adds `--no-host`; UseMMap=false -> `--load-mode none` (:696-728).

## Interactions
- Called from `server/routes.go:286` (`getRunner`), `:481`/`:3125` (`expireRunner`), `:2542`/`:2570` (init and `Run`), `:2826` (`loadedModels` for /api/ps). MLX models are served by `mlxrunner.NewClient` instead of `llm.NewLlamaServer` (sched.go:631).
- Scheduler calls `discover.GPUDevices` (refresh uses `runnersSnapshot` of loaded runners so their GPUs are not re-initialised) and `discover.GetSystemInfo` before each load (sched.go:320-328).
- `runnerRef` implements `ml.FilteredRunnerDiscovery` (sched.go:1586-1609) delegating to the llama server.
- `discover.GPUDevices` bootstraps once (`bootstrapped` flag), globbing `ml.LibOllamaPath/*/*ggml-*` library dirs, running each via the same llama-server binary, honouring `OLLAMA_LLM_LIBRARY`, JetPack detection, `EnableVulkan` (discover/runner.go:36-110); timeouts 30 s (90 s Windows).
- `ml.GetDevicesEnv` / `ml.LibraryPaths` produce env and library paths for the subprocess (llm/llama_server.go:1012,1019).

## Configuration
| var / const | default | effect | cite |
|---|---|---|---|
| OLLAMA_KEEP_ALIVE | 5m (neg = infinite) | idle time before unload | envconfig/config.go:129 |
| OLLAMA_MAX_LOADED_MODELS | 0 -> 3 x GPUs | concurrent runners | config.go:279, sched.go:329 |
| OLLAMA_NUM_PARALLEL | 0 -> treated as 1 | slots per runner (`max(...,1)`; non-completion models forced to 1 except MLX) | config.go:277, sched.go:546-553 |
| OLLAMA_MAX_QUEUE | 512 | buffer of the scheduler channels / pending bound | config.go:281, sched.go:123 |
| OLLAMA_LOAD_TIMEOUT | 5m, <=0 infinite | stall timeout waiting for llama-server | config.go:149 |
| OLLAMA_GPU_OVERHEAD | 0 | bytes reserved per GPU (log accounting) | config.go:305, sched.go:659 |
| OLLAMA_SCHED_SPREAD | false | skip single-GPU preference | config.go:228, sched.go:1042 |
| OLLAMA_CONTEXT_LENGTH | 0 (auto tiers) | default ctx | config.go:230 |
| OLLAMA_FLASH_ATTENTION, OLLAMA_KV_CACHE_TYPE | - | flags to llama-server | config.go:216; llm/server.go:117 |
| OLLAMA_LLM_LIBRARY | "" | restrict discovery library | config.go:250, discover/runner.go:73 |
| defaultModelsPerGPU | 3 | auto max runners | sched.go:118 |
| waitForRecovery | 5 s | VRAM recovery timeout | sched.go:133 |

## Error handling & edge cases
- Queue full: `ErrMaxQueue` (sched.go:120, 256).
- Context cancelled before scheduling: request skipped (sched.go:286-289).
- Model-metadata load failure or server creation failure: error on `errCh`, `loadedMu` released (sched.go:571-575, 633-638). GGUF unsupported errors get an "update with ollama pull" hint (:626-628).
- `finished` signal for an already unloaded model is logged and ignored (sched.go:428-431). Duplicate expire events are ignored (:481-489).
- VRAM recovery wait is skipped for CPU, Metal-only, and integrated GPUs (sched.go:1493-1497).
- Status error capture keeps the last 8 KiB (llm/status.go:17,43-58). OOM detection is substring match on a list (llm/status.go:85-127).
- Lock order: loadedMu must not be taken while holding refMu in the reverse of the expiry path (comment at sched.go:1819).

## Tests
- server/sched_test.go (many tests, e.g. TestSchedLoad:62, TestSchedRequestsMultipleLoadedModels:411, TestSchedExpireRunner:697, TestSchedFindRunnerToUnload:898, TestSchedNeedsReload*:919-1190, TestSchedLlamaServerEvictsWhenVRAMInsufficient:1369, TestSelectLlamaServerPlacement:1616, TestSchedLoadCrashTriggersEvictAllAndRetry:1893, TestSchedLoadOOMReducesAutomaticContextBeforeRetry:1948, TestSchedRuntimeOOMExpiresLoadedRunners:2165); server/sched_parallel_test.go (parallelism).
- llm/llama_server_test.go (~77 tests), llm/server_wait_test.go, llm/status_test.go, llm/model_split_test.go, llm/llama_binary_test.go. discover/*_test.go, ml/device_test.go, ml/path_test.go. Not read in detail.

## Recent changes (git log, paths above)
- 900e1469 llama.cpp bump b12651, remove jetpack5; 42ac2c0c merge "sched shift no reload" (#18950); 15af2b26 keep weights out of pinned host memory on Windows iGPUs; 3f3fa58f mmap for Vulkan iGPUs; 84dc81db parallel requests for recurrent/vision models; 9b390157/a6d33251 llama.cpp bumps; 3fbc609b LFM3 + llama-server speech. Several MLX runner commits (0b243a14, 73ee71dd, ab9295d0). Direction: llama.cpp `llama-server` as the sole GGUF runner, memory logic moving into scheduler heuristics, iGPU handling, MLX alongside.

## Facts suitable for quiz questions
1. Default keep-alive is 5 minutes; negative values become `math.MaxInt64` duration (envconfig/config.go:130,141-143).
2. Auto max loaded models = `defaultModelsPerGPU (3) * max(len(gpus),1)` (server/sched.go:118,335-337).
3. Pre-flight eviction triggers when predicted memory exceeds 80% of free memory (server/sched.go:595).
4. Eviction victim: lowest sessionDuration, then lexicographic path; idle runners preferred (server/sched.go:1615-1632,1735-1743).
5. The model runner is the upstream `llama-server` process, reached over HTTP on 127.0.0.1 at a port found by binding `localhost:0` (llm/llama_server.go:408-428).
6. Readiness is detected by polling `/health`; "loading model" resets the stall timer (llm/llama_server.go:1339-1343,1457-1460).
7. Unload = `Process.Kill()` then wait on the `done` channel (llm/llama_server.go:2818-2823).
8. After unloading a discrete-GPU runner the scheduler waits until >=75% of its VRAM is reported free, up to 5 s (server/sched.go:1534,133).
9. On OOM with auto context, ctx drops to 32768 (if above) else 4096, then retries once (server/sched.go:950-958,692-707).
10. Batch memory allowance is 2 GiB for batch >= 2048 and 768 MiB for >= 1024 (llm/llama_server.go:113-122).
11. `ml.DeviceInfo.MinimumMemory()` is 457 MiB, or 512 MiB for Metal (ml/device.go:110-116).
12. Only one model is loaded at a time (`activeLoading`), but requests to already-loaded models run in parallel (server/sched.go:69-73).

## Open questions
- Where `numCtxAuto` VRAM tiers (4k/32k/256k) are chosen (likely server/routes.go, outside scope).
- Whether `ErrLoadRequiredFull` is produced by any production LlamaServer (llama runner ignores `requireFull`; mlxrunner not read).
- Exact semantics of OLLAMA_NUM_PARALLEL=0 "backend default" versus sched.go forcing 1; did not read the envconfig help or routes usage.
- Details of discover bootstrap second/third passes (runner.go:130-370), native probes, and Vulkan/AMD refinements were not read.
- memoryParsingWriter.updateRunnerMemoryLocked and VRAMByGPU internals (llm/llama_server.go:3058-3107) not read.
