# Post-test answers

_Taken on 2026-11-26 after studying the tool outputs (guided tour, SPEC.md, path trace, layers diagram). Submitted by the student in chat. The two unnumbered bullet answers that followed Q22 are recorded as 23 and 24._

1. B
2. B - On Linux, `startApp` returns an error instructing the user to run `ollama serve` rather than starting a background daemon or desktop app.
3. A
4. B
5. A
6. A - `ChatMiddleware` rewrites OpenAI-format requests into `api.ChatRequest`, runs `ChatHandler`, and wraps `c.Writer` to translate chunks back.
7. Send a `POST /api/chat` or `POST /api/generate` request with `"keep_alive": 0` (or run `ollama stop <model>`). When the request finishes and `refCount` reaches 0, the keep-alive timer fires immediately and unloads the model.
8. A
9. A
10. B
11. A - `processPending` serializes model loads one at a time, while `useLoadedRunner` lets concurrent requests share already-loaded runners.
12. B
13. B
14. D
15. C
16. B
17. A
18. A
19. D - Structured output formats are converted into a grammar or JSON-schema constraint enforced by the inference engine during token decoding.
20. C - Commit titles must follow `<package>: <lowercase description>` continuing "This changes Ollama to...", avoiding prefixes like `fix:`.
21. Run unit tests with `go test ./...`. Integration tests require passing `-tags=integration,<scope>` (where `<scope>` is `fast`, `release`, or `library`), such as `go test -tags=integration,fast -v -count 1 ./integration/` (plus having the server running beforehand on Windows).
22. (b) -> (d) -> (a) -> (e) -> (c) - Decode the request body, obtain/load a runner from the scheduler, truncate and render messages into a prompt, send the prompt to `/completion`, and parse/stream output chunks back.
23. Crash and memory isolation: inference engines use native C/C++/GPU bindings (`llama-server`, MLX); keeping them out-of-process prevents segfaults, driver hangs, or OOMs from crashing the main Go server. Clean GPU/VRAM reclamation: killing a child process guarantees the OS immediately frees all VRAM and native allocations upon unload or eviction. Loose engine coupling: Ollama can wrap upstream `llama-server` over a clean local HTTP boundary (`/health`, `/completion`) rather than maintaining tight in-process cgo state.
24. `api/types.go` (`ShowResponse`): defines the shared wire contract across the server, Go client, and CLI, so the new JSON field and struct tag must be added there. `server/routes.go` (`ShowHandler`) and `CONTRIBUTING.md` rules: `ShowHandler` populates `ShowResponse` (and interacts with `modelShowCacheable`), and `CONTRIBUTING.md` requires behavior tests (`go test ./...`) and a `<package>: <lowercase description>` commit title.
25. C
26. don't know
27. D
28. A
29. D
30. C
31. A
32. don't know
