# Spec: app-build-test
_Paths: app/, CMakeLists.txt, CMakePresets.json, Dockerfile, scripts/, .github/workflows/, docs/development.md, integration/, CONTRIBUTING.md, AGENTS.md, SECURITY.md, go.mod · commit b207a5a3 · files read: ~30 (many partially)_

Skipped: app/ui/app/src (142 React files, only package.json/structure inspected), app/ui/app/public SVG/PNG assets, vendored app/webview (webview.h, WebView2.h) and app/dialog, release.yaml/test-llamacpp-update.yaml bodies beyond headers, most of build_windows.ps1 (1332 lines) and cmake/local.cmake bodies (979 lines). Line numbers cited are from files opened.

## Purpose
Describes how Ollama is built (Go binary + native llama.cpp/MLX payload via CMake superbuild, Docker, per-OS scripts), what CI runs, how tests are layered (unit `go test ./...` vs tagged integration suite), contribution rules, and the structure of the Windows/macOS desktop app in `app/`.

## Key types (table: name · file:line · role)
| name | file:line | role |
|---|---|---|
| `server.Server` | app/server/server.go:28 | Supervises the `ollama serve` child process (store, bin path, log, dev flag) |
| `server.InferenceCompute` / `InferenceInfo` | app/server/server.go:35,44 | GPU/compute info reported to UI (library, variant, driver, VRAM) |
| `ui.Server` | app/ui/ui.go (Handler at :194) | Local HTTP API + SPA host for the webview; has `Token`, `Dev` fields |
| `updater.Updater` | app/updater/updater.go:326 | Background update check/download (Windows/macOS only, `//go:build windows \|\| darwin` :1) |
| `updater.UpdateResponse` | app/updater/updater.go:48 | JSON reply from update endpoint |
| `store.Store` / `database` | app/store/store.go, app/store/database.go:59 | SQLite-backed settings/chats/messages; `currentSchemaVersion = 19` (database.go:17) |
| `appMove` | app/cmd/app/app.go:48 | Result enum for "move to /Applications and restart" flow (`MoveCompleted` checked at :145) |

## Key functions / entry points (table: name · file:line · what it does)
| name | file:line | what |
|---|---|---|
| `main` (desktop app) | app/cmd/app/app.go:60 | Parses args (`serve` rejected, `background`, `hidden/-j/--hide`, `--fast-startup`, `-dev`), sets up slog+rotating log, upgrade cleanup, single-instance handling, UI server, ollama server, updater |
| `server.(*Server).Run` | app/server/server.go:178 | Loop: start `ollama serve`, write pid file, restart on exit; on exit code 1 (non-dev, once) tries `reapServers` for port conflicts |
| `server.(*Server).cmd` | app/server/server.go:230 | Builds child cmd and env from settings (Expose, Browser, Models, ContextLength, cloud) |
| `server.resolvePath` | app/server/server.go:54 | Finds the `ollama` binary, app bundle first |
| `ui.(*Server).Handler` | app/ui/ui.go:194 | Builds mux: `/api/v1/*` app routes, proxy of selected `/api/*` to ollama, SPA fallback |
| `ui.appHandler` | app/ui/app.go:19 | Serves embedded React `app/dist`, falls back to `index.html` for client-side routing |
| `startBackgroundUpdaterChecker` | app/updater/updater.go:359 | Initial delay then hourly check; downloads only if `AutoUpdateEnabled` |
| `parseURLScheme` / `dispatchURLSchemeRequest` | app/cmd/app/app.go:510,543 | Handles `ollama://` URL scheme (connect/open/apps) |
| `cmake/local.cmake` `ollama_add_llama_server_build`, `ollama_add_mlx_build` | cmake/local.cmake:482,571 | Create ExternalProject builds for each backend |
| `scripts/build_windows.ps1` steps | build_windows.ps1:369-1294 | Named functions (cpu, cuda12, cuda13, rocm7, vulkan, mlxCuda13, ollama, app, deps, sign, installer, zip, clean) runnable by name as args |

## Behavior & invariants
### Build system
- Go toolchain: `go 1.26.10` (go.mod:3); CI derives Go version from it (`awk '/^go / ...' go.mod` test.yaml:156; `go-version-file` test.yaml:419). Key deps: gin v1.12.0, cobra v1.7.0, bubbletea v1.3.10 (TUI), lipgloss, go-sqlite3 v1.14.52 (app store, needs CGO), testify, go-cmp, klauspost/compress (go.mod:5-30).
- Root `CMakeLists.txt` is only an orchestration entrypoint; GGML inference is provided by `llama-server` built from `llama/server/CMakeLists.txt` via FetchContent from pinned llama.cpp (CMakeLists.txt:39-42); CMake >= 3.24 (:1), C++17 with GNU extensions for MLX (:35-37), default Release, shared libs ON (:26-33), RPATH `$ORIGIN` / `@loader_path` (:44-52). All outputs land in `build/lib/ollama` (:54-63). It includes `cmake/local.cmake` (:70).
- Pins: `LLAMA_CPP_VERSION` = `b12651`, `MLX_VERSION`/`MLX_C_VERSION` = git SHAs (files at repo root). CI cache key `enginehash` = those three joined (test.yaml:60).
- Backends are selected by cache vars: `OLLAMA_LLAMA_BACKENDS` in `cuda_v12;cuda_v13;rocm_v7_1;rocm_v7_2;vulkan;cuda_jetpack6` (local.cmake:9-10; unknown value is FATAL_ERROR local.cmake:913-914); `OLLAMA_MLX_BACKENDS` in `cuda_v13;metal_v3;metal_v4` (local.cmake:11).
- Default build: CPU-only everywhere except macOS arm64 which builds Metal MLX (docs/development.md:21). `ollama_default_mlx_backends` picks `metal_v4` iff host macOS >= 26.2 AND SDK >= 26.2, else `metal_v3` (local.cmake:104-120). `metal_v4` without 26.2 SDK is an error (local.cmake:960-962).
- ROCm: `rocm_v7_1` is Windows-only, `rocm_v7_2` Linux-only (local.cmake:459-470). Both currently share build settings (comment ~local.cmake:872).
- Go binary is built by custom target `ollama-go` (`go build -trimpath -ldflags "-s -w -X version.Version=... -X server.mode=release"`, CGO_ENABLED=1) to `./ollama` or `./ollama.exe` (local.cmake:728-762); `ollama-local` is the ALL aggregate and the installable component (local.cmake:829-836).
- CMakePresets.json defines only `Default` (binaryDir `build`, installDir `dist`, Release, MSVC static runtime `MultiThreaded`) and `MLX Metal` (`OLLAMA_MLX_BACKENDS=metal_v3;metal_v4`, target `ollama-mlx-backends`) (CMakePresets.json:3-31).
- AGENTS.md is a 21-line build quickstart: `cmake -B build . && cmake --build build --parallel 8 && ./ollama serve`; Go-only iteration: `go build .` / `go run . serve` (AGENTS.md:5-18).
- Docs for GPU: `-DOLLAMA_LLAMA_BACKENDS="cuda_v13;vulkan"`; narrow arches with `CMAKE_CUDA_ARCHITECTURES=native`, `CMAKE_HIP_ARCHITECTURES=gfx1100`; `GGML_*` options pass through (docs/development.md:35-58). Vulkan on Windows needs `VULKAN_SDK` env (:87-96). MLX CUDA needs CUDA 13+ and cuDNN 9+ (:124-131); local MLX sources via `OLLAMA_MLX_SOURCE` / `OLLAMA_MLX_C_SOURCE` (:135-156). Windows ARM has no accelerators (:100).
- Runtime library search order: `../lib/ollama`, `./lib/ollama`, `.`, `build/lib/ollama`, `dist/<platform>/lib/ollama` (docs/development.md:180-185).
### Docker / Linux packaging
- Dockerfile: bases are AlmaLinux 8 (amd64 uses `rocm/dev-almalinux-8:${ROCMVERSION}-complete`) with CMake 3.31.2 + Ninja 1.12.1 (Dockerfile:5-8,16-41); defaults ROCm 7.2.1, JetPack r36.4.0, Vulkan 1.4.321.1, CUDA 12.8 and 13.0 (:5-9,50,55).
- Per-backend stages `llama-server-{cpu,cuda_v12,cuda_v13,rocm_v7_2,vulkan}`, a self-contained `jetpack-6` stage (arm64), an `mlx` stage (CUDA 13), and a `build` Go stage (:84-258). Arch assembly stages: `amd64` = cpu+cuda12+cuda13+vulkan+mlx; `arm64` = cpu+cuda12+cuda13+jetpack6; `rocm` = cpu+rocm_v7_2 (:264-279). `FLAVOR` build-arg (default `${TARGETARCH}`) picks which assembly goes into the final image (:3,292).
- Final image: `ubuntu:24.04`, apt `ca-certificates libvulkan1 libopenblas0`, binary in `/usr/bin`, libs in `/usr/lib/ollama`, `OLLAMA_HOST=0.0.0.0:11434`, `EXPOSE 11434`, `ENTRYPOINT ["/bin/ollama"] CMD ["serve"]` (Dockerfile:296-320).
- `scripts/build_linux.sh` runs `docker buildx build --target archive` and tars into `ollama-linux-{amd64,arm64}.tar.zst`, `-amd64-rocm`, `-amd64-mlx`, `-arm64-jetpack6`; warns above 2 GiB GitHub asset limit (build_linux.sh:25-67). `build_docker.sh` builds/pushes image `ollama/ollama:$VERSION` plus `-rocm` variant on amd64 (build_docker.sh:~14-35). `env.sh` derives `VERSION` from `git describe` and sets `GOFLAGS` with version ldflags (env.sh:3-4).
### macOS / Windows packaging
- `build_darwin.sh` (309 lines): builds shared sources once, then per-arch (`arm64`, `amd64`) `cmake ... --target ollama-local --target ollama-mlx-backends`; subcommands `build package app sign`; codesigns with `APPLE_IDENTITY`, notarizes via `notarytool`, builds `Ollama.dmg` via `create-dmg.sh`, staples (build_darwin.sh:23-48,175-181,247-288).
- `build_windows.ps1`: no args = run all steps in order cpu, cpuArm64, cuda12, cuda13, cuda13Arm64IfAvailable (non-arm host), rocm7, vulkan, mlxCuda13, ollama, ollamaArm64, app, appArm64, deps, sign, installer, zip; or pass step names (build_windows.ps1:1296-1330). Installer is Inno Setup (`app/ollama.iss`; app/README.md:54-56).
### CI (.github/workflows)
- 7 workflows: test, release, latest, test-install, test-llamacpp-update, test-tokenizer, test-xgrammar.
- `test.yaml` triggers on pull_request except docs/** and README.md (test.yaml:13-18); PR concurrency cancels previous runs (:3-11) (note the `$${{` typo in the group expression at :10, unverified impact).
- Jobs: `changes` (path filters -> `changed` for native/cmake/.github files, `app_changed`, `go_mod_changed`, `enginehash`) (:21-60); `patches` (verify llama.cpp patches apply, ubuntu+windows) (:62-79); `linux` matrix CPU/CUDA13 (container nvidia/cuda:13.0.0)/ROCm 7.2.1/Vulkan/MLX CUDA 13 building superbuild targets and asserting expected payload files exist (:81-182); `windows` matrix CPU/CUDA/ROCm 7.1/Vulkan/MLX CUDA 13 using Ninja + VS 2022 dev shell (:183-382); `go_mod_tidy` (`go mod tidy --diff`) (:383-388); `go_license` only when go.mod changed (:390-405); `test` on ubuntu/macos/windows (:407-474); `race` on ubuntu/macos (:476-514).
- `test` job steps: npm ci in app/ui/app, install `tscriptify`, UI vitest (ubuntu only, `npm test`), verify MLX generated wrappers are current via `git diff --exit-code` (ubuntu), `go generate ./...`, verify `app/ui/app/codegen/gotypes.gen.ts` unchanged (ubuntu), `go test -count=1 -bench=. -benchtime=1x ./...` (benchmarks smoke-run once) (:438-468), `go test -tags updater_live ./app/...` on macOS/Windows only when app changed (:470-472), then golangci-lint (:474). `race` job builds the UI first because `app/ui` embeds `app/dist` (:506-514).
- Integration tests are NOT run by any workflow (grep for "integration" in .github/workflows only hits an unrelated URL, release.yaml:434).
- `test-install`: runs `scripts/install.sh` on ubuntu/macos when install.sh changes (test-install.yaml:4-22). `test-llamacpp-update`: on PRs touching `LLAMA_CPP_VERSION`, builds unsigned artifacts with version `0.0.0-llamacpp-<sha7>` (test-llamacpp-update.yaml:1-45). `test-tokenizer`: `go test -race ./mlxrunner/tokenizer/...`, fails if any `--- SKIP` (test-tokenizer.yaml:34-41). `test-xgrammar`: macOS standalone build of pinned xgrammar, verifies only `_ollama_xgrammar_*` symbols exported, fails on SKIP (test-xgrammar.yaml:54-75).
- `release.yaml` triggers on tags `v*` (release.yaml:3-6); jobs: setup-environment, darwin-build (macos-26-xlarge, Xcode 26.4.1, `-mmacosx-version-min=14.0`, signing secrets), windows-depends/windows-build/windows-app, linux-depends, docker-build-push/docker-merge-push, release (needs darwin-build, windows-app, docker-build-push; checks required artifacts incl. OllamaSetup.exe, install.ps1, install.sh, ollama-windows-{amd64,arm64}.zip; writes sha256sum.txt) (release.yaml:13-840). `latest.yaml` on release `released` retags images as latest via `scripts/tag_latest.sh` (latest.yaml:3-24).
### Tests layout
- Unit tests: standard `go test ./...` (docs/development.md:170-176). Integration tests live in `integration/` behind build tag `integration` plus a scope tag: `fast`, `release`, `library`; `reg_required_test.go` is `integration && !fast && !release && !library && !create` (reg_required_test.go:1). Scope wiring in `reg_fast_test.go`, `reg_release_test.go`, `reg_library_test.go` (integration/README.md:5-19).
- Commands: `go test -tags=integration,fast -v -count 1 ./integration/`; `release` uses `-timeout 30m`; `library` uses `-timeout 120m` and needs ~2.5 TiB disk (README.md:7-17).
- Two modes: default on Unix starts a server on a random port and shuts it down; on Windows the server must ALWAYS be running on `OLLAMA_HOST`; `OLLAMA_TEST_EXISTING` (non-empty) targets an existing/remote server (README.md:21-24; utils_test.go:160,334). `OLLAMA_TEST_LOG_SERVER=1` prints managed server log (README.md:26). Harness expects `../ollama` binary at tree root (`filepath.Abs("../ollama")` utils_test.go:210; README.md:31). `OLLAMA_TEST_MODEL` overrides default model lists to test a new architecture (utils_test.go:34-37; README.md:34-45).
- Test topics (file names): api, audio, basic, chat cases, compatibility model matrix, concurrency, max_queue, context, create, embed, jinja generate, llm_image, migration, mlx_batching, quantization, structured_output, thinking, tools (+routes, stress), vision (+ocr), systemone.
### Contribution rules (CONTRIBUTING.md)
- Commit title format `<package>: <short description>`; package = most affected Go package, else directory name; root single files may use file name; description starts lowercase and continues "This changes Ollama to..." (CONTRIBUTING.md:50-63). Good: `llm/backend/mlx: support the llama architecture`; bad: `feat:`, `fix:`, `chore:` prefixes (:65-74).
- "Please include tests. Strive to test behavior, not implementation." (:76-78). New dependencies added sparingly with justification (:80-84).
- Non-trivial changes (not bug fix/small doc) need an issue first (:27-36). Harder to review: new features (API fields/env vars), refactors, big docs (:15-19). May be rejected: breaking API compat (incl. OpenAI-compatible API), UX friction, maintenance burden (:21-25).
- SECURITY.md: report via GitHub advisories, no public issues; contact hello@ollama.com (SECURITY.md:7,25).
### Desktop app architecture (app/, 263 tracked files)
- Layout: `cmd/app` (main, platform glue in `app_darwin.*`, `app_windows.go`, Claude Desktop/Codex integrations), `server` (child `ollama serve` supervisor), `ui` (Go HTTP API + embedded React SPA in `ui/app`), `store` (SQLite + migrations), `updater`, `tools` (browser/web search/fetch with URL & cloud policy), `webview` (vendored webview_go + WebView2 on Windows), `wintray` (Win32 tray), `dialog`, `auth`, `logrotate`, `darwin/Ollama.app` (bundle plist, LaunchAgent), `ollama.iss`/`ollama.rc` (Windows installer/resources), `cmd/squirrel`, `format`, `version`, `assets`.
- Process model: app starts an internal HTTP listener on `127.0.0.1:0` (random port) with a `uuid` token (app.go:~190-200); dev mode uses fixed `127.0.0.1:3001` (app.go:~190). UI requests must carry cookie `token` equal to the server token unless `Dev` (ui.go:~207-222; 403 `Token is required`). Dev mode also sets `OLLAMA_CORS=1` and requires Vite on :5173 (app.go:~208-230; app/README.md:37-49). The app launches a separate `ollama serve` child (server.go:178-250) and proxies selected `/api/*` routes (`tags`, `show`, `version`, `status`, `me`, `signout`, model-recommendations) to it (ui.go:310-317). App's own REST API under `/api/v1/` covers chats, settings, cloud, inference-compute, integrations (ui.go:286-300).
- Frontend: React 19, Vite 6, TanStack Router+Query, Tailwind 4, vitest, Storybook (ui/app/package.json:6-19,23-31,75-80). Go types are generated to TS via `go:generate tscriptify ... responses/types.go -> app/codegen/gotypes.gen.ts` and `npm --prefix ./app run build` (ui/ui.go:41-42); built output is embedded with `//go:embed app/dist` (ui/app.go:15), so UI must be built before Go compiles `app/ui`.
- Settings -> env mapping for the child: Expose->`OLLAMA_HOST=0.0.0.0`, Browser->`OLLAMA_ORIGINS=*`, Models->`OLLAMA_MODELS` (only if path exists), ContextLength->`OLLAMA_CONTEXT_LENGTH`, cloud disabled->`OLLAMA_NO_CLOUD=1` else `0` (server.go:243-267).
- `app` has `//go:build windows || darwin` on updater/ui; Linux has no desktop app.

## Interactions
- Desktop app main wires `server.New`, `updater.Updater`, `ui.Server`, `tools.NewRegistry`, `store.Store` (app.go:~206-250). Release workflow's darwin job calls `scripts/build_darwin.sh` after generating Go license via `ollama-go-license` target (release.yaml:78-82). CI `linux`/`windows` jobs call `cmake -S . -B <dir>` then build named superbuild targets (`ollama-local`, `ollama-llama-server-<backend>`, `ollama-mlx-cuda_v13`) (test.yaml:165-171, 351-359). Dockerfile `build` stage consumes GOFLAGS from `env.sh`/build_docker (Dockerfile:242; env.sh:4).

## Configuration
- CMake cache: `OLLAMA_LLAMA_BACKENDS`, `OLLAMA_MLX_BACKENDS`, `OLLAMA_VERSION` (leading `v` stripped, local.cmake:12,31), `OLLAMA_GO_EXTRA_LDFLAGS`, `OLLAMA_PAYLOAD_INSTALL_PREFIX`, `OLLAMA_MLX_PAYLOAD_INSTALL_PREFIX`, `OLLAMA_BINARY_MLX_C_LIBRARY`/`OLLAMA_BINARY_XGRAMMAR_LIBRARY`/`OLLAMA_BINARY_MLX_RUNNER_DIR` (packager binaries; mutually exclusive with `OLLAMA_MLX_BACKENDS`, local.cmake:138-139), `OLLAMA_BUILD_PARALLEL`, `OLLAMA_GO_OUTPUT`, `OLLAMA_GO_LICENSE_TARGETS`, `GO_EXECUTABLE`, `OLLAMA_MLX_SOURCE`/`OLLAMA_MLX_C_SOURCE` (env).
- Docker build args: `FLAVOR`, `ROCMVERSION`, `JETPACK6VERSION`, `CMAKEVERSION`, `NINJAVERSION`, `VULKANVERSION`, `CUDA12VERSION`, `CUDA13VERSION`, `OLLAMA_MLX_BUILD_JOBS`, `OLLAMA_MLX_NVCC_THREADS`, `MLX_CUDA_RAM_MB`, `APT_MIRROR` (Dockerfile:3-9,190-193; env.sh:17-31).
- Script env: `VERSION`, `PLATFORM` (default `linux/arm64,linux/amd64`), `DOCKER_ORG`, `FINAL_IMAGE_REPO`, `PUSH` (env.sh:3-8); `OLLAMA_BUILD_PARALLEL`/`OLLAMA_BUILD_LOAD` (build_darwin.sh:41-42); `OLLAMA_MLX_CUDA_VERSION` (build_windows.ps1:~797).
- App: `OLLAMA_DEBUG`, `OLLAMA_APP_DB_PATH` (dev only, app.go:~203), updater vars `UpdateCheckURLBase = https://ollama.com/api/update`, interval 1h, initial delay 3s (updater.go:35-38).

## Error handling & edge cases
- CMake: unsupported backend/OS combos fail at configure with FATAL_ERROR (local.cmake:459-470, 913, 940-966); missing Go executable makes `ollama-go` target fail with message (local.cmake:~757-764).
- `ollama serve` crash loop: only one reap attempt for exit code 1 outside dev mode; otherwise logs and restarts after `restartDelay` (server.go:~186-222).
- Updater: download dir/filename sanitised (`safeUpdateFilename`, `ensurePathInDir`, updater.go:271,296); update downloaded only when `AutoUpdateEnabled` (:~395-399).
- Windows second instance forwards `ollama://` URL to the first and exits (app.go:~120-135). After an upgrade (marker file) app skips move prompt and starts hidden (app.go:~137-150).
- Tests that depend on native libs skip when missing; CI treats skips as failures for xgrammar/tokenizer (test-xgrammar.yaml:70-75; test-tokenizer.yaml:38-41).
- Integration on Windows requires pre-started server (README.md:23).

## Tests
- Unit: `*_test.go` throughout app/ (server_test, store tests incl. `schema_test.go` + frozen `testdata/schema.sql` v2 schema used to verify migrations (store/schema.sql:1-2), updater tests per OS, `updater_live_test.go` behind tag `updater_live` and `windows||darwin` (updater_live_test.go:1), wintray eventloop test, ui_test, tools url/cloud policy tests). UI: vitest (`npm test`) plus browser mode (`test:browser`) (package.json:15-16).
- CI generated-file checks: `gotypes.gen.ts`, `mlx/generated.{h,c}` and `mlx/include/mlx/c` must be clean after generation (test.yaml:448-462).
- Integration: see Tests layout above; not wired to CI.

## Recent changes (git log, paths of this area)
- 900e1469 llama.cpp bump to b12651 + remove jetpack5 support (#19865)
- cecac8bf mlxrunner: add Inkling 2 Mini (#19799); afc7c060 install: support preview channel (#19801)
- 0b243a14 mlxrunner default parallelism from memory (#19785); 9a4b136e cmake: support compatible binary MLX-C and XGrammar (#19688)
- ab9295d0 mlx: support concurrent generation (#19197); eaf3f285 windows: CUDA 13.5 / SM 103 for ARM64 (#19580)
- a6d33251 llama.cpp b12111 (#19530); 174cb1dc app: ChatGPT disconnect retry (#19336); 6db7be24 ci: pin buildx to workaround deadlock (#19373)
Direction: engine moved from vendored ggml in-tree to pinned llama.cpp `llama-server` plus MLX; CMake superbuild is now the build entrypoint; app integrates third-party clients (Claude Desktop, Codex, ChatGPT).

## Facts suitable for quiz questions
1. go.mod requires Go 1.26.10 and CI reads it with `go-version-file` / awk on go.mod (go.mod:3; test.yaml:156,419).
2. Valid `OLLAMA_LLAMA_BACKENDS` values: cuda_v12, cuda_v13, rocm_v7_1, rocm_v7_2, vulkan, cuda_jetpack6 (cmake/local.cmake:9-10).
3. On macOS arm64 the default MLX backend is `metal_v4` only if host and SDK are both >= 26.2, else `metal_v3` (cmake/local.cmake:104-120).
4. `rocm_v7_1` is Windows-only and `rocm_v7_2` Linux-only (cmake/local.cmake:459-470; CI uses 7.1 on Windows, 7.2.1 on Linux: test.yaml:100,212).
5. Integration tests need `-tags=integration` plus one of `fast`, `release`, `library`; `library` needs ~2.5 TiB disk and 120m timeout (integration/README.md:5-17).
6. CONTRIBUTING commit titles are `<package>: <short description>` with a lowercase description; `feat:`/`fix:`/`chore:` are explicit bad examples (CONTRIBUTING.md:52-74).
7. The Docker runtime image is ubuntu:24.04, exposes 11434, entrypoint `/bin/ollama serve`, `OLLAMA_HOST=0.0.0.0:11434` (Dockerfile:296-320).
8. The desktop app's UI server binds `127.0.0.1:0` with a random UUID token cookie; in `-dev` mode it uses fixed port 3001 and requires Vite on 5173 (app.go:~190-225; app/README.md:44-49).
9. Desktop app store schema is at version 19 (app/store/database.go:17).
10. CI `test` job runs `go test -count=1 -bench=. -benchtime=1x ./...` (benchmarks run once to catch bit rot) and a separate `race` job runs `go test -race` on ubuntu and macOS (test.yaml:464-468,476-514).
11. Release workflow triggers on tags `v*` and the darwin release build runs on `macos-26-xlarge` with Xcode 26.4.1 and min macOS 14.0 (release.yaml:3-6,30,40,48-51).
12. `CMakePresets.json` has only two configure presets: `Default` and `MLX Metal` (CMakePresets.json:3-19).

## Open questions
- Exact line numbers marked `~` for app.go/ui.go/server.go were from partial reads; re-verify before quoting.
- Why `concurrency.group` in test.yaml:10 uses `$${{` and `github.pull_request.number` (not a valid context; likely always falls to run_id) - not verified.
- Which workflow, if any, runs integration tests (none found in .github/workflows; maybe external/internal CI) - unknown.
- Contents of `llama/server/CMakeLists.txt`, `cmake/mlx/`, and `.github/scripts/prepare_mlx_darwin.sh` not read (out of assigned paths).
- Frontend src (142 files) and `app/tools`, `app/auth`, Claude Desktop/Codex integration code only listed, not read in depth.
- `install.sh`/`install.ps1` behavior (preview channel) not read.
