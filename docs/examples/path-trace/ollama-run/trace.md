# Trace: What happens, end to end, when a user types `ollama run llama3 "why is the sky blue?"` and the model is not yet loaded?

Commit `b207a5a3` - entry `main.go:11`

## Hops

1. cli - `main` - Entry point; builds the cobra root command via cmd.NewCLI() and executes it with a background context (main.go:11-13)
2. cli - `cmd.NewCLI` - Constructs the cobra tree; the `run` subcommand (cmd.go:2618-2631) has PreRunE=checkServerHeartbeat and RunE=RunHandler (cmd/cmd.go:2546-2847)
3. cli - `checkServerHeartbeat (PreRunE)` - Pings the server; if connection refused it tries startApp to launch one (cmd/cmd.go:2338-2352)
4. cli - `(*Client).Heartbeat` - HEAD / on the Ollama server (default 127.0.0.1:11434) (api/client.go:439-444) **[boundary]**
5. cli - `RunHandler` - Parses flags into runOptions; a positional prompt sets interactive=false (912-914); resolves model info, joins prompt words into opts.Prompt, then routes to the non-interactive generate() path (cmd/cmd.go:843-1063)
6. cli - `showOrPullModel` - client.Show -> POST /api/show (called from RunHandler at 940); on 404 it would pull the model, otherwise returns ShowResponse (capabilities, messages, ...) (cmd/cmd.go:823-841) **[boundary]**
7. server - `(*Server).ShowHandler` - Server side of /api/show (registered routes.go:2415); reads the manifest and returns capabilities. Does NOT load the model into a runner. (server/routes.go:1761-1867)
8. cli - `RunHandler -> generate` - Model is completion-capable (not embedding/speech/image/decision) and interactive=false, so RunHandler calls generate(cmd, opts), not chat() / ChatHandler (cmd/cmd.go:1056-1056)
9. cli - `generate` - Builds api.GenerateRequest (2230), defines the streaming callback fn (2179-2216), calls client.Generate (2243) (cmd/cmd.go:2142-2272)
10. cli - `(*Client).Generate` - Wraps c.stream for POST /api/generate and decodes each NDJSON line into api.GenerateResponse (api/client.go:277-286)
11. cli - `(*Client).stream` - JSON-encodes the request, POSTs /api/generate with Accept: application/x-ndjson, scans the response body line by line (221) and invokes fn per line (257) (api/client.go:170-267) **[boundary]**
12. server - `gin route /api/generate` - Route dispatches to s.withInferenceRequestLogging("/api/generate", s.GenerateHandler) (server/inference_request_log.go:49) (server/routes.go:2437-2437)
13. server - `(*Server).GenerateHandler (front half)` - Binds JSON into api.GenerateRequest, validates, parses model ref (local, not cloud), normalizes runner (server/routes.go:308-356)
14. server - `(*Server).getExistingModelForRunner` - Returns an already-loaded Model if any, else loads the manifest from disk via loadExistingModelForRunner; called from GenerateHandler at routes.go:358 (server/routes.go:1624-1637)
15. server - `(*Server).scheduleRunnerForModel` - Checks capabilities (completion), computes options, calls s.sched.getRunner (286) and blocks on a select over runnerCh / errCh (288-292). Called from GenerateHandler at routes.go:554 (server/routes.go:257-295)
16. scheduler - `(*Scheduler).getRunner` - Builds LlmRequest; since s.loaded has no runner for the key it pushes the request onto s.pendingReqCh (254-258) and returns successCh/errCh (server/sched.go:224-260) **[boundary]**
17. scheduler - `(*Scheduler).processPending` - Long-lived goroutine (started by Run, sched.go:263) receives the request; loadedCount==0 so it refreshes GPU/system info and calls s.loadFn(pending,...) i.e. Scheduler.load (349) (server/sched.go:274-414) **[boundary]**
18. scheduler - `(*Scheduler).load` - Reads GGUF metadata (llm.LoadModel), predicts VRAM, picks GPU placement, then s.newServerFn(...) (621) spawns the runner; afterwards llama.Load (670) blocks until ready (server/sched.go:545-806)
19. llm - `llm.NewLlamaServer` - Clamps NumCtx to the trained context and delegates to NewLlamaServerRunner (llm/server.go:107-119)
20. llm - `NewLlamaServerRunner` - Builds llamaServerRunner and launch config, then s.startProcess() (1065) (llm/llama_server.go:944-1072)
21. llm - `(*llamaServerRunner).startProcess` - Calls startLlamaServer, records cmd/port, starts a goroutine that cmd.Wait()s and closes s.done (llm/llama_server.go:1104-1129)
22. llm - `startLlamaServer` - Finds the llama-server binary, picks a free localhost port, assembles flags (--model --port --host 127.0.0.1 -c -np ...), exec.Command + cmd.Start (497) (llm/llama_server.go:402-507) **[boundary]**
23. llm - `(*llamaServerRunner).Load -> WaitUntilRunning` - Load (called at sched.go:670) calls WaitUntilRunning (1386-1489), which polls roughly every 250ms until healthy, bounded by a stall timeout that resets on load activity (llm/llama_server.go:1146-1186)
24. llm - `(*llamaServerRunner).getServerStatus` - GET http://127.0.0.1:<port>/health; maps ok / loading model / error to ServerStatus; ServerStatusReady ends the wait (llm/llama_server.go:1297-1357) **[boundary]**
25. scheduler - `(*Scheduler).load (tail)` - Registers runnerRef in s.loaded (778); a goroutine calls WaitUntilRunning again (784), then refCount++ and sends the runner on req.successCh (802) (server/sched.go:763-806) **[boundary]**
26. server - `(*Server).GenerateHandler (prompt rendering)` - Receives the runner; prompt is non-empty so it continues; builds messages (system + user). For a Go-template model (rendered chat mode) calls chatPrompt (687); native GGUF-template models use prepareNativeChatRequest + r.ApplyChatTemplate (646-668) (server/routes.go:554-700)
27. server - `chatPrompt -> renderPrompt -> Template.Execute` - chatPrompt tokenizes to fit NumCtx (truncate loop) and calls renderPrompt (prompt.go:146-167), which runs m.Template.Execute (template/template.go:257-350) to produce the final prompt string (llama3 header/eot tokens) (server/prompt.go:23-103)
28. server - `GenerateHandler completion goroutine` - Creates channel ch and a goroutine; calls r.Completion with llm.CompletionRequest (760); callback (773-838) turns each llm.CompletionResponse into api.GenerateResponse and sends it on ch (server/routes.go:741-841) **[boundary]**
29. llm - `(*llamaServerRunner).Completion` - Acquires sem, checks health, builds llamaServerCompletionRequest (stream:true), POSTs /completion, parses SSE lines, calls fn per token (1905) and a final fn with Done (1951) (llm/llama_server.go:1716-1971) **[boundary]**
30. server - `streamResponse` - c.Stream loop reads from ch, JSON-marshals each api.GenerateResponse, writes it plus newline (chunked NDJSON) to the HTTP response (server/routes.go:2635-2682) **[boundary]**
31. cli - `stream callback fn -> displayResponse` - Client.stream hands each decoded chunk to fn (api/client.go:257); fn stops the spinner and calls displayResponse (cmd.go:1943-1993) which prints tokens to stdout (cmd/cmd.go:2179-2216)
32. cli - `generate (finish)` - On stream end prints two trailing newlines (2250-2253), saves context, prints summary if --verbose; returns up through RunHandler and main, process exits (cmd/cmd.go:2250-2271)

## Sequence

```mermaid
sequenceDiagram
  participant U as Terminal/cobra
  participant C as CLI (cmd, api client)
  participant S as Server (gin handlers)
  participant Sch as Scheduler
  participant R as llm runner (Go)
  participant LS as llama-server (subprocess)
  U->>C: ollama run llama3 prompt (main.go, RunHandler)
  C->>S: HEAD / (heartbeat)
  C->>S: POST /api/show
  S-->>C: ShowResponse (no load)
  C->>S: POST /api/generate (NDJSON stream)
  S->>S: GenerateHandler: bind, getExistingModelForRunner
  S->>Sch: getRunner -> pendingReqCh (goroutine/channel)
  Sch->>R: load -> NewLlamaServer -> startProcess
  R->>LS: exec llama-server --model --port --host 127.0.0.1
  loop until ready
    R->>LS: GET /health
    LS-->>R: loading model / ok
  end
  Sch-->>S: successCh <- runnerRef
  S->>S: chatPrompt -> renderPrompt -> Template.Execute
  S->>R: Completion (goroutine)
  R->>LS: POST /completion (stream:true)
  LS-->>R: SSE token chunks + final stop
  R-->>S: callback -> chan any
  S-->>C: streamResponse NDJSON lines
  C-->>U: displayResponse prints tokens
```

## Notes

- A one-shot prompt uses /api/generate (GenerateHandler), not /api/chat: a positional prompt forces interactive=false (cmd.go:912-914) so RunHandler calls generate() (cmd.go:1056); chat() is reached only through the interactive path.
- The run command first does HEAD / (PreRunE) and POST /api/show; neither loads the model. The load is triggered by /api/generate via scheduleRunnerForModel.
- Readiness is waited on twice: llama.Load() calls WaitUntilRunning inline (sched.go:670), then a goroutine calls it again (sched.go:784) before sending on successCh; the second returns almost immediately.
- The runner is upstream llama-server launched as a child process on 127.0.0.1:<free port>; Ollama talks to it only through /health and /completion (and tokenize helpers).
- Streaming chain: llama-server SSE -> Completion callback -> chan any -> streamResponse NDJSON -> Client.stream scanner -> generate fn -> displayResponse.
- Function ranges run from signature to closing brace and were checked against the b207a5a3 checkout; single-line anchors inside them are cited in the action text.

## Unresolved

- Prompt rendering path depends on the pulled llama3 manifest: with a Go TEMPLATE and no PreferChatTemplate (images.go:902), usesOllamaRenderedChat is true, chatModeForModel returns Rendered, and chatPrompt/renderPrompt is followed (hops 26-27). If PreferChatTemplate applies, the native path prepareNativeChatRequest + r.ApplyChatTemplate (routes.go:646-668) is taken instead. Not determinable without the model on disk.
- llm.LlamaServer has implementations llamaServerRunner (followed; NewLlamaServer says all GGUF models use llama-server) and the MLX client (mlxrunner.NewClient, sched.go:568-ff, only when req.model.IsMLX()). Followed llamaServerRunner because llama3 is GGUF.
- s.loadFn and s.newServerFn are function values set in InitScheduler (sched.go:122-141) to Scheduler.load and llm.NewLlamaServer; tests substitute fakes. Followed the production values.
- checkServerHeartbeat assumes a reachable server; if not, startApp is platform-specific (start_*.go) and was not traced.
- The scheduler path assumes no other model is loaded (loadedCount==0, sched.go:346-355) and no OOM retry; eviction and retry branches were not expanded.
