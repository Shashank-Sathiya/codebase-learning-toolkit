# code-qa example: How does the server decide to unload a model?

_Skill: `code-qa`, run in the main conversation. Repo: ollama/ollama @ `b207a5a3`._

**Question:** "How does the server decide to unload a model?" Restated as something checkable: which code paths unload a loaded model, under what conditions, and how is the model to evict chosen?

**Answer:** A model is unloaded only when it is idle: no requests are using it, so its in-use count (`refCount`) is 0. Four things can trigger it:
1. **Timeout:** its keep-alive time runs out. The default is 5 minutes, set by `OLLAMA_KEEP_ALIVE` or by `keep_alive` in a request.
2. **Making room for another model:** the maximum number of loaded models is reached, or the new model doesn't fit in memory.
3. **A loaded copy can't be reused:** the request needs different settings or adapters, so the old copy is replaced.
4. **An explicit stop or an out-of-memory error.**

When room is needed, `findRunnerToUnload` picks a model that is idle and has the shortest keep-alive time. If none is idle, it marks the shortest one and waits for its current requests to finish.

**Evidence**
1. `envconfig/config.go:129-143`: `KeepAlive()` defaults to `5 * time.Minute`. A plain number means seconds, and a negative value means "never unload" (`math.MaxInt64`).
2. `server/sched.go:555-557`: a request's own `keep_alive` overrides the server-wide setting.
3. `server/sched.go:433-458`: when a request finishes, `refCount` goes down by 1. At 0, a keep-alive of 0 sends the model to `expiredCh` right away. Otherwise a `time.AfterFunc` timer starts, or restarts, and fires after the keep-alive time.
4. `server/sched.go:463-473`: if an unload is triggered while the model is still in use (`refCount > 0`), the scheduler retries every 10 ms until it's free. A model is never killed mid-request.
5. `server/sched.go:314-316` and `server/sched.go:118`: if `OLLAMA_MAX_LOADED_MODELS` is reached, one model is unloaded to make room. When that variable isn't set, the limit is `defaultModelsPerGPU = 3` per GPU (or 3 on CPU-only machines).
6. `server/sched.go:359-377`: if the new model doesn't fit next to the loaded ones, `load(…, requireFull=true)` reports that a model must be evicted. If loading crashed from lack of memory, the scheduler unloads all the others and retries once (`evictAllAndWait`).
7. `server/sched.go:304-307` and `server/sched.go:1425-1478`: `reloadReason` replaces a loaded copy if its adapters, projectors or settings differ, if it lacks a needed context shift, or if it doesn't answer a `Ping`.
8. `server/sched.go:1718-1746`: `findRunnerToUnload` sorts by keep-alive time (`ByDurationAndName`, shortest first, then by name), returns the first idle one, and otherwise returns the shortest.
9. `server/sched.go:386-406`: the chosen model gets a keep-alive of 0, and the pending request waits on `unloadedCh` until the unload is done.
10. `server/routes.go:479-481` (generate) and `server/routes.go:3124-3125` (chat): an empty prompt or no messages, plus `keep_alive: 0`, calls `expireRunner` and unloads the model immediately. This is how `ollama stop` works.
11. `server/sched.go:1686-1714`: `expireRunnersForRuntimeOOM` unloads every loaded model after an out-of-memory error. It is called from many handlers in `server/routes.go`.
12. `server/sched.go:494-515`: the actual unload. It stops the model's process, removes it from `s.loaded`, and waits for GPU memory to be released (`waitForVRAMRecovery`) before sending `unloadedCh`.
13. `docs/faq.mdx:316-343, 359, 365`: the docs say the same things: 5-minute default, `keep_alive` values (`0` = unload right away, negative = keep loaded), idle models unloaded to make room, and a default of 3 models per GPU.
14. **Git history:**
    - Commit `34b9db5a` (2024-03-30, "Request and model concurrency") introduced `findRunnerToUnload` (found with `git log -S`).
    - Commit `42ecb9f1` (2025-04-09, #10185, "fix(scheduler): make model unload order deterministic") added the tie-break by name.
    - Commit `9db4bdba` (2026-05-29, #16031) added the out-of-memory "unload everything and retry" path.

**Confidence:** high for the rules above, since every step was read in the code and agrees with the FAQ. Watching the server's debug logs (`OLLAMA_DEBUG=1`) while switching between two models would confirm it at runtime.

**Not checked:**
- The server was not run.
- The GPU memory-fit calculation inside `load()` was not traced.
- The MLX engine may have its own extra behavior.
- The `// TODO` at `server/sched.go:1634` says choosing which model to unload by size is a "future consideration"; it isn't done today.

**Self-check:** re-opened `server/sched.go:433-458` and `server/sched.go:1718-1746`; line numbers confirmed.

**Observation:** the choice of which model to unload ignores model size and how recently each model was used. It goes purely by shortest keep-alive time, then alphabetically. So unloading one small model may not free enough memory, and the scheduler then has to loop and unload another.
