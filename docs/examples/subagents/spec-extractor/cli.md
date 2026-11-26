# Spec: cli
_Paths: main.go, cmd/, readline/, progress/ · commit b207a5a3 · files read: ~22 (cmd.go, interactive.go and start*.go, welcome.go and the readline/progress core read directly; cmd/launch, tui, bench, config only skimmed via greps/headers)_

Skipped: `cmd/bench/prompts/*.jsonl` (data), most `*_test.go` (counted/listed only), per-integration files in `cmd/launch` (claude.go, codex*.go, pi.go, ...; only launch.go entry points inspected).

## Purpose
The `ollama` command-line binary: a cobra command tree (`serve`, `run`, `create`, `pull`, `push`, `list`, `ps`, `show`, `stop`, `cp`, `rm`, `signin`, `signout`, `launch`, hidden `runner`/`gpu-discover`) that is mostly a thin HTTP client over the server `api` package. It also provides the interactive chat REPL (`cmd/interactive.go` on top of `readline/`), the no-argument TUI launcher menu (`cmd/tui`, `cmd/launch`), auto-start of the desktop app when the server is down (`cmd/start*.go`), and terminal progress rendering (`progress/`). `main.go` is 3 lines of logic: `cobra.CheckErr(cmd.NewCLI().ExecuteContext(ctx))` (main.go:10-12).

## Key types
| name | file:line | role |
|---|---|---|
| `runOptions` | cmd/cmd.go:1844 | All state for one chat/generate session (model, runner, messages, Think, Format, KeepAlive, Questions for decision models, ...) |
| `displayResponseState` | cmd/cmd.go:1938 | State for word-wrapped streaming output |
| `launcherDeps` | cmd/cmd.go:2458 | Injectable funcs (buildState, runMenu, resolveRunModel, launchIntegration, runModel, accountState...) so the launcher loop is testable |
| `progressWriter` | cmd/cmd.go:640 | io.Writer adapter used for blob upload progress |
| `MultilineState` | cmd/interactive.go:26 | None / Prompt / System; tracks `"""` multi-line input |
| `Prompt`, `Terminal`, `Instance` | readline/readline.go:11,32,38 | Prompt strings (+alt/placeholder), raw-mode terminal, the line editor |
| `Buffer` | readline/buffer.go:12 | Rune buffer with cursor/display-width-aware editing |
| `History` | readline/history.go:15 | In-memory list + file persistence (`~/.ollama/history`) |
| `Progress`, `State` | progress/progress.go:20,25 | Multi-line renderer; `State` is anything with `String()` |
| `Bar`, `Spinner` | progress/bar.go:13, progress/spinner.go:10 | Progress bar with ETA/speed buckets; braille spinner |
| `questionFlag` | cmd/decide.go:~62 | pflag.Value implementing repeated `--ask/--choice/--level` |
| `LauncherState`, `IntegrationLaunchRequest`, `Runner`, `Editor` ... | cmd/launch/launch.go:23,126,145,151 | Launcher model + integration interfaces (many optional capability interfaces, :145-253) |
| `TUIAction` / `TUIActionKind` | cmd/tui/tui.go:330,338 | Result of the TUI menu (None / RunModel / LaunchIntegration) |
| `config` / `integration` | cmd/config/config.go:~27 | JSON persisted at `~/.ollama/config.json` (integrations, last_model, last_selection, onboarding_version) |

## Key functions / entry points
| name | file:line | what it does |
|---|---|---|
| `NewCLI` | cmd/cmd.go:2546 | Builds root command, all subcommands, flags, env-var usage docs; adds `launch.LaunchCmd` (:2843) |
| root `RunE` | cmd/cmd.go:2558-2578 | `--version`; if not an interactive terminal -> `cmd.Help()`; else `runWelcome()` then `runInteractiveTUI` |
| `RunHandler` | cmd/cmd.go:843 | `ollama run`: parse flags, show-or-pull model, infer thinking, branch to decision / embedding / speech / image(error) / interactive / one-shot |
| `generateInteractive` | cmd/interactive.go:34 | REPL loop using `readline.Instance` |
| `chat` / `generate` | cmd/cmd.go:2015 / 2142 | Streaming `/api/chat` and `/api/generate` calls with spinner + SIGINT cancel |
| `showOrPullModel` | cmd/cmd.go:823 | `Show`; on not-found, pulls (with cloud-suggestion fallback in cloud_suggest.go:83) |
| `pullModelWithProgress` | cmd/cmd.go:1772 | Pull with per-digest `progress.Bar`s |
| `CreateHandler` | cmd/cmd.go:309 | `ollama create`: Modelfile parse, blob upload (`createBlob` :575), safetensors paths (create_safetensors*.go), `--combine` manifest list |
| `loadOrUnloadModel` | cmd/cmd.go:649 | Preload model (spinner on stderr) before the REPL |
| `RunServer` | cmd/cmd.go:2274 | `ollama serve`: `initializeKeypair`, `net.Listen(envconfig.Host().Host)`, `server.Serve` |
| `initializeKeypair` | cmd/cmd.go:2292 | Creates `~/.ollama/id_ed25519(.pub)` (0600/0644) if missing |
| `checkServerHeartbeat` | cmd/cmd.go:2338 | PreRunE for most commands; Heartbeat, and on "refused"/"could not connect" calls `startApp` |
| `startApp` | start_darwin.go:15, start_windows.go:20, start_default.go:12 | OS-specific app start (see Behavior) |
| `waitForServer` | cmd/start.go:13 | Poll heartbeat every 500ms, 5s timeout (darwin/windows build tag) |
| `runInteractiveTUI` / `runInteractiveTUIStep` / `runLauncherAction` | cmd/cmd.go:2429 / 2468 / 2490 | Launcher menu loop |
| `inferThinkingOption` | cmd/cmd.go:2857 | Explicit user choice wins; else enable thinking iff model advertises capability, else nil |
| `runDecision` | cmd/decide.go:24 | Decision-model path (`--ask`, `--choice`, `--level`) |
| `runSpeech` | cmd/speech.go:27 | Speech-model synthesis/playback |
| `editInExternalEditor` | cmd/interactive.go:691 | Ctrl+G editor round-trip |
| `readline.New` / `Readline` | readline/readline.go:49(approx)/66 | Construct editor; read one line in raw mode |
| `progress.NewProgress` / `Add` / `Stop` / `StopAndClear` | progress/progress.go:40 / 101 / 79 / 86 | Render lifecycle |
| `ensureWelcome` / `runWelcome` | cmd/welcome.go:22 / 11 | First-run welcome gating via `config.NeedsWelcome` |

## Behavior & invariants
- **Server auto-start**: `checkServerHeartbeat` only tries `startApp` when the error text contains " refused" or "could not connect" (cmd/cmd.go:2343-2345); other errors are returned as-is.
  - macOS: resolves `os.Executable` symlink, requires path matching `^.*/Ollama\s?\d*.app`, else returns `errNotRunning`; launches via `/usr/bin/open -j -a <app> --args --fast-startup` then `waitForServer` (start_darwin.go:15-32).
  - Windows: refuses with "upgrade in progress..." if `OllamaSetup.exe` is running; looks for `ollama app.exe` next to the exe, then `%LOCALAPPDATA%\Ollama`, then PATH; starts it via cmd.exe with `--hide --fast-startup` (start_windows.go:20-60).
  - Other OS: always errors "run 'ollama serve' to start it" (start_default.go:12-14).
  - `waitForServer` times out after 5s (start.go:15) and is compiled only on darwin/windows (start.go:1).
- **Root command**: non-interactive stdin/stdout -> prints help instead of launching TUI (cmd.go:2567-2569, added in commit 9da7dfd5); welcome flow errors other than `launch.ErrCancelled` print to stderr but return nil (cmd.go:2571-2576).
- `serve` has alias `start` (cmd.go:2662); `login`/`logout` are hidden aliases of signin/signout (:2701,:2718); `runner` and `gpu-discover` are hidden (:2755,:2768); `runner` delegates to `mlxrunner.Execute(os.Args[2:])` (:2758).
- **`run` mode selection** (cmd.go:906-934, 1027): interactive REPL only if stdin is a TTY, stdout is a TTY, and no prompt args. Piped stdin disables ShowConnect and word-wrap and is prepended to the prompt (non-empty only; skipped for speech models, :960-975). Word wrap = `!--nowordwrap && stdout is TTY` (:926).
- `--think` has `NoOptDefVal = "true"` (cmd.go:~2641); values true/false/other string (e.g. high/medium/low) map to `api.ThinkValue` (:861-872). `--keepalive` parsed with `time.ParseDuration` (:880-888).
- Decision models dispatch to `runDecision` first (:1001); `--ask` on a non-decision model and `--voice` on a non-speech model error (:1004-1009). Embedding models require a prompt and honor `--truncate` / `--dimensions` (:1011-1031). Image models error: "image generation models are not currently supported" (:1025).
- Cloud auth: `*api.AuthorizationError` 401 prints sign-in instructions and returns nil (cmd.go:1040-1048, `handleCloudAuthorizationError` :760).
- **REPL** (interactive.go): Ctrl+D (io.EOF) exits; Ctrl+C (`ErrInterrupt`) prints "Use Ctrl + d or /bye to exit." (interactive.go:164) and, since commit 169626b4, also abandons any multiline state; Ctrl+G (`ErrEditPrompt`) hands current text to `$OLLAMA_EDITOR` -> `$VISUAL` -> `$EDITOR` -> platform default (interactive.go:170, 691-710). `"""` opens/closes multiline. Slash commands: `/set` (history, nohistory, wordwrap, nowordwrap, verbose, quiet, think, nothink, format, noformat, parameter, system), `/show`, `/load`, `/save`, `/clear`, `/list`, `/help` `/?`, `/exit` `/bye`; unknown ones print "Unknown command '...'. Type /? for help" (interactive.go:424, 493, 528). Bracketed-paste mode is enabled for the session (interactive.go:131). History disabled when `OLLAMA_NOHISTORY` (interactive.go:127).
- **readline**: raw mode set per `Readline()` call and restored in a deferred func (readline.go:66-95). Enter returns joined pasted lines, adds non-empty output to history (readline.go:317-330); Ctrl+J inserts newline in raw mode (:302); Ctrl+Z suspend via `handleCharCtrlZ` (:299, unix/windows variants); Ctrl+O const exists for expanding tool output (types.go:20). Placeholder is drawn grey when buffer is empty (not when pasting unless alt prompt).
- **History**: file `~/.ollama/history`, limit 100 entries (history.go:27), autosave on every Add, write via `.tmp` + rename, perms 0600 (history.go:125-151); `Save` is a no-op when disabled.
- **Progress**: render loop every 100ms (progress.go:~150); renders within synchronized-output escapes `\033[?2026h/l`, hides the cursor, only shows last `termHeight` states (progress.go:~118-140). `Stop()` is idempotent via `sync.Once`; `stop` waits on `loopDone` to avoid render races (progress.go:50-62). `StopAndClear` erases rendered lines. Spinners are stopped by `Progress.stop`. Default terminal size 80x24 (progress.go:14-15).
- **Launcher loop**: `runInteractiveTUI` ensures server first (cmd.go:2431), then loops `buildState -> runMenu -> runLauncherAction` until `continueLoop == false` (:2449-2456). `launch.ErrCancelled` from selection/integration just continues the loop (:2499-2501, 2518-2520). Integrations `chatgpt`, `codex-app`, `vscode` exit the loop after launch (`launcherActionExitsLoop`, :2537-2544). Last selection saved best-effort via `config.SetLastSelection` (:2485-2488).
- **TUI selectors** refuse non-terminals: "model selection requires an interactive terminal; use --model to run in headless mode" (cmd.go:94-96, 106-108). `init()` replaces launch package default selectors/sign-in/confirm/spinner with Bubble Tea implementations (cmd.go:62-90).
- **Config / welcome**: on Linux the welcome state lives in `~/.ollama/config.json` (onboarding_version); on other OSes in shared app onboarding state with a SQLite fallback (config/config.go:36-60). Config path `~/.ollama/config.json`, legacy `~/.ollama/config/config.json` migrated (config.go:83-99).

## Subdirectory summaries (brief)
- `cmd/launch` (~35 non-test files, largest: codex_app.go 2822 lines, launch.go 1729): "launch" command and integrations (claude, claude_desktop, codex, codex_app, hermes, openclaw, opencode, pi, qwen, kimi, droid, cline, vscode, omp, muse, poolside, copilot, deepseek_harness, ...); `registry.go`, `models.go`, `model_inventory.go`, `account.go` support model/account selection. `LaunchCmd(checkServerHeartbeat, runTUI)` at launch.go:282, usage `launch [INTEGRATION] [-- [EXTRA_ARGS...]]` (:289).
- `cmd/tui` (Bubble Tea): selector.go (1228 lines, single/multi selectors with filtering and live updates), tui.go (`RunMenu` :377), confirm.go, signin.go, spinner.go, welcome.go.
- `cmd/bench`: a separate `package main` (`go build ./cmd/bench`) benchmark tool: flags for models, epochs, TTFT, VRAM, benchstat/CSV output (bench/README.md, bench.go:24-40); also decision.go for decision-model benchmarking.
- `cmd/config`: JSON persistence of integration settings and last selection (config.go).
- `cmd/internal/fileutil`: file helpers (files.go, 176 lines; not read).

## Interactions
- Calls: `api.ClientFromEnvironment` (nearly every handler), `server.Serve` (cmd.go:2283), `mlxrunner.Execute` (:2758), `discover.RunNativeProbeCommand` (:2772), `create`, `manifest`, `parser`, `envconfig`, `format`, `progress`, `readline`, `cmd/launch`, `cmd/tui`, `cmd/config`.
- Called by: `main.go` only; `cmd/launch.LaunchCmd` receives `checkServerHeartbeat` and `runInteractiveTUI` callbacks from `NewCLI` (cmd.go:2843).
- `progress` is used by `loadOrUnloadModel`, `chat`, `generate`, `pullModelWithProgress`, `CreateHandler`.

## Configuration
- Env (documented in usage via `appendEnvDocs`, cmd.go:2374-2386, 2790-2826): run -> `OLLAMA_EDITOR`, `OLLAMA_HOST`, `OLLAMA_NOHISTORY`; serve -> DEBUG, HOST, CONTEXT_LENGTH, KEEP_ALIVE, MAX_LOADED_MODELS, MAX_TRANSFER_STREAMS, MAX_QUEUE, MODELS, NUM_PARALLEL, NO_CLOUD, NOPRUNE, ORIGINS, SCHED_SPREAD, FLASH_ATTENTION, KV_CACHE_TYPE, LLM_LIBRARY, GPU_OVERHEAD, IGPU_ENABLE, LLAMA_ARG_FIT(+_TARGET), LOAD_TIMEOUT; other commands -> `OLLAMA_HOST` only.
- Also `VISUAL`, `EDITOR`, `TERM` (word wrap initial default `TERM == xterm-256color`, cmd.go:846).
- `run` flags: keepalive, verbose, insecure, nowordwrap, format, think, hidethinking, truncate, dimensions, voice, ask/choice/level, hidden runner (cmd.go:2633-2655). `create` flags: -f, -q, --combine, --draft-quantize, --force, hidden --experimental (:2594-2600). `show` flags: license, modelfile, parameters, template, system, -v. Root flags: -v/--version, --verbose, --nowordwrap (:2582-2584).
- Files: `~/.ollama/id_ed25519(.pub)`, `~/.ollama/history`, `~/.ollama/config.json`.

## Error handling & edge cases
- `SilenceUsage`/`SilenceErrors` true on root; errors are printed by `cobra.CheckErr` in main.go (cmd.go:2552-2553; main.go:11).
- Non-terminal selection returns an error rather than hanging (cmd.go:94, 106).
- `checkServerHeartbeat` swallows nothing except the connect-refused case; on Linux the user always gets the "run 'ollama serve'" hint.
- Editor missing: "no editor configured, set OLLAMA_EDITOR ..." / "editor %q not found" (interactive.go:706-709).
- Thinking errors in REPL ("does not support thinking", "invalid think value") are special-cased (interactive.go ~ 458-460 relative; unverified exact line).
- Cloud 401s are converted into user-facing sign-in text, not errors (cmd.go:1040-1048).
- `launchInteractiveModel` wraps errors as "error loading model" / "error running model" (cmd.go:2418-2424).
- Windows: `console.ConsoleFromFile(os.Stdin)` called in `NewCLI` when stdout is a TTY (cmd.go:2549-2551) to enable VT handling.

## Tests
- `cmd/cmd_test.go` (53 tests): run handler (thinking, piped output plain, embeddings, speech voice, cloud auth/stub), show/list/ps rendering incl. runner alternates, create handler validation (GGUF quantize, adapters, manifest list), blob store, `runOptions.Copy` independence, `TestRunCommandHasNoAgentFlags`.
- `cmd/cmd_launcher_test.go`: root help vs launcher, launcher loop actions/cancel/GUI-exit behavior (`TestRunLauncherAction_GUIAppsExitTUILoop` :328).
- `cmd/interactive_test.go`: file-name extraction, quoted paths, WAV, external editor arg parsing/whitespace.
- Others: cloud_suggest_test, create_safetensors(_remote)_test, decide_test, speech_test, warn_thinking_test, welcome_test.
- `progress/progress_test.go`: Stop idempotent, stops rendering, reaps goroutines, spinner stops animating.
- `readline/` has no test files. `cmd/launch` has very large test suites (e.g. launch_test.go 4530 lines, openclaw_test.go 2778); `cmd/tui` and `cmd/bench` also have tests.

## Recent changes (git log -15 -- main.go cmd readline progress)
0c666ce5 omit bias/gamma vectors from verbose safetensors show; 5187f595 stabilize Pi catalog tests; 169626b4 leave multiline mode on Ctrl+C/Ctrl+G; 9da7dfd5 help for non-interactive bare invocation; 8a89b76c Pi metadata refresh after sign-in; f1ee5679 OpenCode thinking metadata; 1f23c723 ChatGPT CLI restore/restart; 5e983d4f Claude Code routing fix; 02480ca2 Kimi Code CLI support; f60dd206 restore the no-argument launcher; 32ce4379 Claude Desktop model picker; e9fde36d Pi auto models; 0c85e0af ChatGPT routing check; f9323416 model output limits for Claude Code; 174cb1dc ChatGPT disconnect retry. Direction: heavy churn in `cmd/launch` integrations and the launcher TUI.

## Facts suitable for quiz questions
1. `main.go` only calls `cobra.CheckErr(cmd.NewCLI().ExecuteContext(context.Background()))` (main.go:10-12).
2. `ollama serve` also answers to the alias `start` (cmd/cmd.go:2662).
3. `waitForServer` polls every 500ms with a 5s timeout (cmd/start.go:15-16).
4. On Linux, `startApp` just returns an error telling the user to run `ollama serve` (cmd/start_default.go:12-14).
5. REPL history is stored in `~/.ollama/history` with a limit of 100 entries (readline/history.go:27, 40-60).
6. History is saved by writing `history.tmp` then renaming it, mode 0600 (readline/history.go:125-151).
7. Ctrl+C in the REPL prints "Use Ctrl + d or /bye to exit." (cmd/interactive.go:164); Ctrl+G opens an external editor (interactive.go:170).
8. Editor lookup order: `OLLAMA_EDITOR`, then `VISUAL`, then `EDITOR`, then platform default (cmd/interactive.go:691-700).
9. Bare `ollama` in a non-TTY prints help rather than starting the launcher (cmd/cmd.go:2567-2569).
10. The launcher loop exits after launching `chatgpt`, `codex-app` or `vscode` (cmd/cmd.go:2537-2544).
11. `ollama run` on an image-generation model errors with "image generation models are not currently supported" (cmd/cmd.go:1025).
12. `progress.Progress` re-renders every 100 ms and uses synchronized-output escape `\033[?2026h` (progress/progress.go, `start`/`renderLocked`).

## Open questions
- Exact line numbers marked "~" or "approx" were not re-verified individually.
- `cmd/launch`, `cmd/tui`, `cmd/bench` internals were only skimmed; per-integration behavior is not specified here.
- Why `readline` has no tests (none found in `git ls-files`) is unknown.
- `cmd/internal/fileutil` purpose/users not examined.
