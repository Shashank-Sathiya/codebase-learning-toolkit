# Spec: http-api
_Paths: api/, server/routes.go (+ server/cloud_proxy.go, inference_request_log.go), middleware/, openai/, anthropic/, docs/api.md · commit b207a5a3 · files read: ~12 (partial reads of large files; routes.go ~1,000 of 3,727 lines)_

Skipped: all *_test.go bodies (only names/sizes noted), docs/api.md (not cross-checked line by line; 1872 lines), openai/responses*.go internals, anthropic/trace.go internals. The only non-test server/routes*.go file is routes.go.

## Purpose
Ollama's HTTP surface: a gin server exposing a native `/api/*` JSON/NDJSON API, OpenAI-compatible `/v1/*` endpoints and an Anthropic-compatible `/v1/messages` endpoint (server/routes.go:2411-2459). `api/` holds the shared wire types and the Go client; `middleware/` converts OpenAI/Anthropic requests into native `api.ChatRequest`/`GenerateRequest` bodies and rewrites the native response writer's output back to the foreign format; `openai/` and `anthropic/` hold the pure conversion logic.

## Key types
| name | file:line | role |
|---|---|---|
| StatusError | api/types.go:26 | HTTP error with StatusCode/Status/ErrorMessage (`json:"error"`) |
| AuthorizationError | api/types.go:46 | 401 error carrying `signin_url` |
| GenerateRequest | api/types.go:65 | /api/generate body (model, runner, prompt, suffix, system, think, logprobs...) |
| ChatRequest | api/types.go:139 | /api/chat body; `Stream *bool` (true by default), Format raw JSON, KeepAlive, Tools |
| Message / ToolCall / Tool | api/types.go:205 / 229 / 313 | chat message and tool-calling types |
| ChatResponse / GenerateResponse | api/types.go:646 / 1123 | streamed/final responses |
| Options | api/types.go:695 | runtime options (NumCtx etc.); defaults via DefaultOptions (1341) |
| ShowRequest / ShowResponse | api/types.go:910 / 927 | /api/show; `Verbose`, `AllManifests`; Tensors only when verbose |
| PullRequest / PushRequest / ProgressResponse | api/types.go:978 / 1000 / 992 | model transfer + progress stream |
| ListResponse / ListModelResponse / ProcessResponse | api/types.go:1012 / 1053 / 1048 | /api/tags, /api/ps |
| EmbedRequest / EmbeddingRequest | api/types.go:768 / 808 | /api/embed (new) vs /api/embeddings (legacy) |
| Duration | api/types.go:1387 | keep_alive parser accepting number-of-seconds or Go duration string |
| ThinkValue (alias of model.ThinkValue) | api/types.go:1371 | bool or level string |
| Client | api/client.go:38 | Go client (base URL + http.Client) |
| ChatWriter / CompleteWriter / ResponsesWriter / AnthropicWriter | middleware/openai.go, middleware/anthropic.go | gin.ResponseWriter wrappers (embed BaseWriter) that translate native output |
| openai.ChatCompletionRequest, ResponsesRequest | openai/openai.go, openai/responses.go | OpenAI wire types |
| anthropic.MessagesRequest | anthropic/anthropic.go | Anthropic wire type |

## Key functions / entry points
| name | file:line | what it does |
|---|---|---|
| Server.GenerateRoutes | server/routes.go:2360 | builds gin engine, CORS, host check, all routes |
| Serve | server/routes.go:2482 | starts server on a net.Listener |
| GenerateHandler | server/routes.go:308 | /api/generate |
| ChatHandler | server/routes.go:3045 | /api/chat; also backend for /v1/chat/completions, /v1/responses, /v1/messages |
| ShowHandler | server/routes.go:1761 | /api/show (also backend for /v1/models/:model) |
| ListHandler | server/routes.go:2163 | /api/tags (also /v1/models) |
| PullHandler | server/routes.go:1496 | /api/pull, streaming progress |
| PushHandler / DeleteHandler / CopyHandler | server/routes.go:1565 / 1719 / 2173 | other model management |
| EmbedHandler / EmbeddingsHandler | server/routes.go:1098 / 1434 | embeddings |
| PsHandler | server/routes.go:2823 | running models |
| streamResponse / waitForStream | server/routes.go:2635 / 2608 | NDJSON stream vs single JSON for progress endpoints |
| normalizeRunner | server/routes.go:226 | canonicalizes runner names/aliases |
| allowedHostsMiddleware | server/routes.go:2322 | Host-header allow-list |
| cloudPassthroughMiddleware | server/cloud_proxy.go:74 | forwards cloud-model POSTs to ollama.com |
| withInferenceRequestLogging | server/inference_request_log.go:49 | optional request-body logging wrapper |
| ChatMiddleware / CompletionsMiddleware / EmbeddingsMiddleware / ListMiddleware / RetrieveMiddleware | middleware/openai.go:449 / 363 / 398 / 330 / 342 | OpenAI adapters |
| ResponsesMiddleware | middleware/openai.go:1222 | OpenAI Responses adapter |
| AnthropicMessagesMiddleware | middleware/anthropic.go:782 | Anthropic adapter |
| FromChatRequest / FromCompleteRequest / FromResponsesRequest / FromMessagesRequest | openai/openai.go:622 / 881, openai/responses.go:651, anthropic/anthropic.go:325 | foreign request -> api request |
| ToChatCompletion / ToStreamChunks / ToResponse / ToMessagesResponse | openai/openai.go:324 / 399, openai/responses.go:1370, anthropic/anthropic.go:726 | native response -> foreign |
| ClientFromEnvironment / NewClient | api/client.go:74 / 81 | construct client |
| Client.Generate / Chat / Pull / Push / Create / List / Show / Embed ... | api/client.go:277-545 | typed wrappers over do/stream |

## Behavior & invariants
- Route table (server/routes.go:2401-2459): `/api/{pull,push,tags(GET/HEAD),show,delete,me,balance,usage,signout,create,blobs/:digest(POST/HEAD),copy,ps,generate,chat,embed,embeddings,version(GET/HEAD),status}`, `/api/experimental/{web_search,web_fetch,model-recommendations}`, `/v1/{chat/completions,completions,embeddings,models,models/:model,responses,responses/compact,audio/{transcriptions,translations,speech},messages,systemone}`, plus `/` (GET/HEAD "Ollama is running") and a Codex desktop proxy under `proxy.CodexDesktopPathPrefix` (routes.go:2408).
- `DELETE /api/user/keys/:encodedKey` is routed to SignoutHandler and marked deprecated (routes.go:2423-2424).
- gin `HandleMethodNotAllowed = true` (routes.go:2394). Global middleware is only CORS then allowedHostsMiddleware (routes.go:2395-2398).
- Streaming is the default: handlers switch to a single JSON only when `req.Stream != nil && !*req.Stream` (routes.go:430, 854, 1557, 3172). Streaming content type is `application/x-ndjson`, non-streaming `application/json; charset=utf-8` (routes.go:429-432, 3171-3175).
- Progress endpoints use a channel; `streamResponse` writes one JSON per line (routes.go:2635-2682). An error before any bytes are written becomes a normal JSON error with status (default 500), otherwise an `{"error":...}` line is appended (routes.go:2645-2665). `waitForStream` returns the last ProgressResponse or the first error (routes.go:2608-2633).
- Missing body gives 400 "missing request body" (routes.go:313-316, 1764-1767, 3052-3055).
- `think` is bound as raw JSON then parsed separately so errors can be rewritten (routes.go:310-327, 3047-3064).
- `top_logprobs` must be 0..20 else 400 (routes.go:329-332, 3068-3071).
- Cloud-sourced model refs are proxied to cloud with model replaced by base name and runner cleared (routes.go:342-352, 3079-3090).
- Model not found: 404 `model '%s' not found`; ErrNoCompatibleManifest and invalid name give 400; others 500 (routes.go:362-373, 3098-3108).
- A local model whose config has RemoteHost+RemoteModel is hidden as 404 when addressed as local (routes.go:381-384, 3115-3118); remote forwarding requires host in `envconfig.Remotes()` (else 400 "this server cannot run this remote model") and cloud not disabled (else 403) (routes.go:386-402).
- For remote models the local manifest's Template/System/Options fill unset request fields (routes.go:404-423).
- Chat with empty messages and keep_alive == 0 expires the runner and returns an empty assistant message (routes.go:3117-3125 region, `s.sched.expireRunner(m)`).
- normalizeRunner: "" ok; mlx/mlxrunner; ggml; llama.cpp aliases (llama-cpp, llama_cpp); else error `unknown runner` (routes.go:226-238).
- Pull normalizes names (incl. `:cloud` legacy suffix handling, marked TEMP), invalid gives 400 InvalidModelNameErrMsg; invalidates show-cache on success (routes.go:1509-1550).
- Show accepts `model` or deprecated `name`; neither gives 400 "model is required" (routes.go:1771-1778). Tensors populated only if `Verbose` (routes.go:2057-2060).
- Delete removes the manifest then GGUF metadata; 404 if absent (routes.go:1719-1760).
- CORS: AllowWildcard, AllowBrowserExtensions; allowed headers include Authorization, Content-Type, OpenAI-Beta and x-stainless-*; origins from envconfig.AllowedOrigins (routes.go:2364-2391).
- allowedHostsMiddleware: skipped if listener addr is nil or non-loopback; otherwise Host must be loopback/private/unspecified/local IP or pass allowedHost(); OPTIONS from an allowed host returns 204; else 403 (routes.go:2322-2358).
- OpenAI middlewares replace `c.Request.Body` with converted native JSON and wrap `c.Writer` (middleware/openai.go:449-490). Empty `messages` gives 400 "[] is too short - 'messages'" (middleware/openai.go:456-459). Chat ids are `chatcmpl-<rand>` (middleware/openai.go:482), completion ids `cmpl-<rand>` (middleware/openai.go:~385).
- Anthropic middleware requires model, positive max_tokens, non-empty messages (400 via anthropic.NewError), and sets gin key `relax_thinking` (middleware/anthropic.go:787-815). Streaming sets SSE headers; web_search tools on cloud models give 403 when cloud is disabled (middleware/anthropic.go:~820-845).
- Responses streaming writes SSE `event: X\ndata: Y\n\n` (middleware/openai.go, ResponsesWriter.writeEvent).
- /v1/responses chain: logging, compaction middleware, cloud passthrough, ResponsesMiddleware, ChatHandler (routes.go:2451).
- Cloud passthrough applies only to POST; zstd request bodies are decompressed with 8 MiB decoder memory and a 20 MiB body cap (server/cloud_proxy.go:80-90, 36); cloud models get the model field rewritten and are proxied, except web-search requests, which stay local (cloud_proxy.go:~110-133).
- Client stream: `Accept: application/x-ndjson`; scanner buffer max 8 MiB (`maxBufferSize`, api/client.go ~168); an `error` field in a streamed line aborts with that error. Requests are signed when `envconfig.UseAuth()` or host is ollama.com (api/client.go ~108).
- Duration.UnmarshalJSON: numbers are seconds, strings use time.ParseDuration, negative becomes MaxInt64 (infinite); MarshalJSON emits `-1` for negative (api/types.go:1389-1425).

## Interactions
- Handlers call the scheduler (`s.sched.expireRunner`), `manifest.RemoveNamed` (routes.go:1744), `internalcloud.Status`, `envconfig`, and `lookupThinking` (server/model_thinking.go:107), which is passed to the middlewares (routes.go:2446).
- middleware imports `openai`, `anthropic`, `api`; openai/anthropic import `api` and `types/model`.
- The CLI and other Go consumers call the server through `api.Client` (api/client.go:277-545).

## Configuration
OLLAMA_HOST (envconfig/config.go:25), OLLAMA_ORIGINS (config.go:87), OLLAMA_KEEP_ALIVE (config.go:131), OLLAMA_REMOTES (config.go:168), OLLAMA_NO_CLOUD (config.go:238), OLLAMA_DEBUG_LOG_REQUESTS (config.go:220; enables inference request logging, server/inference_request_log.go:49-53), cloud base-URL override env `cloudProxyBaseURLEnv` (server/cloud_proxy.go:~60), context length default via `envconfig.ContextLength()` in DefaultOptions (api/types.go:1360).

## Error handling & edge cases
- Native error body: `{"error": "..."}`; OpenAI errors use openai.NewError (openai/openai.go:249); Anthropic uses anthropic.NewError (anthropic/anthropic.go:39).
- 401 becomes AuthorizationError with signin_url in the client (api/client.go checkError, lines 41-48).
- Non-JSON error bodies become the message verbatim (api/client.go:52-55 and stream path).
- Cloud disabled gives 403 with `internalcloud.DisabledError(op)` (routes.go:388-391).
- Unknown runner gives 400 (routes.go:354-359).
- Both `model` and legacy `name` supported on show/delete/pull (routes.go:1771-1778, 1731, 1509).

## Tests
- server/: routes_test.go (2571 lines; model lookup, runner selection, ps), routes_generate_test.go, routes_create_test.go, routes_list_test.go, routes_delete_test.go, routes_cloud_test.go, routes_remote_test.go, routes_options_test.go, routes_harmony_streaming_test.go, routes_web_experimental_test.go, routes_debug_test.go, routes_parse_error_test.go, routes_request_log_test.go, routes_reporting_test.go, routes_generate_renderer_test.go (names/sizes only; bodies not read).
- api/: types_test.go (1150), client_test.go (576). middleware/: openai_test.go (1842), anthropic_test.go (3153), responses_*_test.go, web_search_test.go. openai/: openai_test.go, responses_test.go, responses_compact*_test.go, thinking_test.go. anthropic/: anthropic_test.go, deferred_tools_test.go.

## Recent changes (git log -- api server/routes.go middleware openai anthropic)
cecac8bf mlxrunner Inkling 2 Mini; a5864fcb api: preserve unmodeled tool schema keywords; 56326191 map disabled thinking to lowest supported level; 361b3e17 deferred tool loading for Claude Code; 6362e0a3 empty array for /v1/models with no models; e968efb6 forward truncation in Responses; c1db5f9e don't override model sampler defaults; 8861adaa preserve readable Responses input; 816c36ac preserve failures in Responses streams.

## Facts suitable for quiz questions
1. Streaming is the default for chat/generate/pull; disabled only when `stream` is explicitly false (server/routes.go:430, 3172).
2. Streaming responses use Content-Type `application/x-ndjson` (server/routes.go:2636).
3. `top_logprobs` outside 0..20 yields HTTP 400 (server/routes.go:329-332).
4. `/v1/messages` (Anthropic) rejects `max_tokens <= 0` (middleware/anthropic.go:~798).
5. `/v1/chat/completions`, `/v1/responses` and `/v1/messages` all terminate in `ChatHandler` (server/routes.go:2446, 2451, 2459).
6. `/v1/completions` terminates in `GenerateHandler` (server/routes.go:2447).
7. normalizeRunner accepts aliases `mlxrunner`, `llama.cpp`, `llama-cpp`, `llama_cpp` (server/routes.go:226-238).
8. The Go client stream scanner buffer is capped at 8 MiB (api/client.go, `maxBufferSize`).
9. Cloud passthrough zstd decoding is capped at 8 MiB decoder memory and 20 MiB body (server/cloud_proxy.go:36, ~85).
10. `keep_alive` numbers are seconds; negative means effectively infinite (api/types.go:1405-1425).
11. A chat request with no messages and keep_alive 0 unloads the model (server/routes.go:3117-3125 region).
12. `DELETE /api/user/keys/:encodedKey` is a deprecated alias to SignoutHandler (server/routes.go:2423-2424).

## Open questions
- Citations marked `~` were estimated from sed ranges, not individually verified.
- Embed/Embeddings, Create, Push, Ps, SystemOne, audio handlers and responses compaction were not read in depth.
- docs/api.md was not diffed against the code; documented vs actual endpoint parity is unknown (e.g. `/api/balance`, `/api/usage`, `/v1/systemone`).
- Semantics of `lookupThinking` / `relax_thinking` inside ChatHandler were not traced.
- show-cache (`modelCaches.show`) TTL/invalidation beyond pull was not examined.
