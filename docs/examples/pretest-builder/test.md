# Ollama Codebase Test (pre-test / post-test)

_Repository: ollama/ollama @ `b207a5a3` (2026-11-25). 32 questions, 38 points._
_v2: Part H (Q25–32) was added after a pilot run showed that Parts A–G alone were too easy to measure learning. See `blueprint.md`._

**Instructions.** Answer from what you know right now. Don't look at the code,
docs, the web or an AI assistant, and don't guess wildly. If you don't know,
write **"don't know"**. That makes the pre/post comparison honest. Write your
answers in `results/pre-answers.md` (later `results/post-answers.md`) as
`1. B`, `2. ...` etc. Questions 1–19 and 25–32 are worth 1 point each, 20–22
are worth 2 points each, and 23–24 are worth 2.5 points each.

---

## Part A — Big picture

**1.** When you type `ollama run llama3 "hi"` in a terminal, how does the `ollama` CLI get the answer?
- A. It directly launches a `llama-server` process and talks to it
- B. It sends HTTP requests to a running Ollama server, which does the work
- C. It talks to the desktop app over a gRPC socket
- D. It loads the model weights into the CLI process and runs inference itself

<!-- area: cli, level: understand -->

**2.** On **Linux**, what happens if you run `ollama run …` and no Ollama server is running?
- A. The CLI falls back to an embedded engine
- B. The CLI fails with an error telling you to run `ollama serve`
- C. The CLI starts `ollama serve` in the background automatically
- D. The CLI launches the desktop app

<!-- area: cli, level: recall -->

**3.** What is the default address the Ollama server listens on?
- A. `127.0.0.1:11434`
- B. `127.0.0.1:3000`
- C. `localhost:5000`
- D. `0.0.0.0:8080`

<!-- area: http-api, level: recall -->

**4.** Which Go web framework does the Ollama server use to define its HTTP routes?
- A. Echo
- B. Gin
- C. Only `net/http` from the standard library
- D. Fiber

<!-- area: http-api, level: recall -->

## Part B — HTTP API

**5.** If a client sends `POST /api/chat` and does **not** include a `stream` field, what does it get back?
- A. A stream of newline-delimited JSON objects (NDJSON)
- B. Server-Sent Events (`text/event-stream`)
- C. An error: `stream` is required
- D. A single JSON object once generation is complete

<!-- area: http-api, level: recall -->

**6.** How does Ollama implement the OpenAI-compatible `POST /v1/chat/completions` endpoint?
- A. Middleware converts the OpenAI request into Ollama's native chat request, the native chat handler runs, and the response is converted back
- B. It's handled by the desktop app, not the server
- C. It forwards the request to api.openai.com
- D. A separate, independent implementation of chat in the `openai` package

<!-- area: http-api, level: understand -->

**7.** *(short answer)* How can a client (or the CLI) make the server unload a model from memory **immediately**, using the API?

<!-- area: http-api/scheduler, level: apply -->

## Part C — Loading and running models

**8.** By default, how long does a model stay loaded in memory after its last request?
- A. 5 minutes
- B. 30 seconds
- C. Forever, until the server stops
- D. 1 hour

<!-- area: scheduler, level: recall -->

**9.** For a GGUF model, where does the actual neural-network inference run?
- A. In a separate `llama-server` child process that the Ollama server talks to over HTTP on 127.0.0.1
- B. On ollama.com's cloud by default
- C. Inside the Go server process, through cgo bindings to llama.cpp
- D. In the desktop app

<!-- area: scheduler/engines, level: understand -->

**10.** A request arrives for model X, but X doesn't fit in memory next to the models already loaded. What does the scheduler do?
- A. Returns an "out of memory" error to the client
- B. Evicts one or more loaded models, preferring idle ones, then loads X
- C. Swaps the loaded models' weights to disk
- D. Loads X on the CPU only, never touching the GPU

<!-- area: scheduler, level: understand -->

**11.** Which statement about concurrency in the scheduler is true?
- A. Only one model can be *loading* at a time, but requests to already-loaded models can run in parallel
- B. Each request starts its own fresh runner process
- C. Only one request can be processed at a time across all models
- D. Many models can be loading at the same time, one goroutine each

<!-- area: scheduler, level: understand -->

**12.** Ollama ships two inference engines. Which pair is it, and what decides which one a model uses?
- A. PyTorch and llama.cpp; decided by model size
- B. llama.cpp (`llama-server`) and MLX (`mlxrunner`); decided mainly by the model's weight format (GGUF vs safetensors)
- C. vLLM and MLX; decided by the operating system only
- D. llama.cpp and ONNX Runtime; decided by the user's GPU vendor

<!-- area: engines, level: understand -->

## Part D — Models, names and storage

**13.** The model name `llama3` is short for which fully qualified name?
- A. `huggingface.co/meta/llama3:main`
- B. `registry.ollama.ai/library/llama3:latest`
- C. `ollama.com/models/llama3:default`
- D. `hub.docker.com/ollama/llama3:latest`

<!-- area: registry, level: recall -->

**14.** How are downloaded models stored on disk?
- A. As a compressed tarball per model version
- B. In a SQLite database
- C. One `.gguf` file per model named after the model
- D. As content-addressed blob files (named by their SHA-256 digest) plus manifest files that list which blobs make up each model

<!-- area: registry, level: understand -->

**15.** How does Ollama authenticate to the registry when you push a model?
- A. OAuth device flow through GitHub
- B. No authentication; pushes are anonymous
- C. It signs a challenge with a private key stored at `~/.ollama/id_ed25519` and exchanges it for a bearer token
- D. Username and password in `~/.ollama/config.json`

<!-- area: registry, level: understand -->

**16.** In a Modelfile, which instruction names the base model or weights file to build from?
- A. `BASE`
- B. `FROM`
- C. `IMPORT`
- D. `MODEL`

<!-- area: model-creation, level: recall -->

**17.** Which of these is **not** a valid Modelfile instruction?
- A. `CONTEXT`
- B. `PARAMETER`
- C. `SYSTEM`
- D. `TEMPLATE`

<!-- area: model-creation, level: recall -->

## Part E — Chat features

**18.** A chat conversation grows longer than the model's context window. What does Ollama do by default?
- A. Drops the oldest messages until it fits, but always keeps system messages and the latest message
- B. Asks the model to summarize the earlier conversation
- C. Cuts the latest message short so that it fits
- D. Returns an error asking the client to shorten the conversation

<!-- area: chat, level: understand -->

**19.** When a request sets `"format": "json"` or passes a JSON schema, how does Ollama make the output follow it?
- A. It validates the output afterwards and retries on failure
- B. Structured output isn't supported
- C. It adds "respond in JSON" to the prompt and hopes for the best
- D. It converts the format into a grammar / JSON-schema constraint that the inference engine enforces while decoding

<!-- area: chat, level: understand -->

## Part F — Contributing (2 points each)

**20.** Which commit title follows Ollama's CONTRIBUTING guidelines?
- A. `Hide Tensors Field (#1234)`
- B. `[server] Fix tensors`
- C. `server: hide tensors field in show response when verbose is false`
- D. `fix: hide tensors in show response`

<!-- area: build/contrib, level: recall -->

**21.** *(short answer)* How do you run Ollama's unit tests, and what extra step do the integration tests need?

<!-- area: build/contrib, level: apply -->

**22.** *(ordering)* Put these steps of handling `POST /api/chat` in order:
- (a) The chat messages are rendered into a single prompt (with truncation if needed)
- (b) The JSON request body is decoded in the chat handler
- (c) The raw model output is parsed into content / thinking / tool calls and streamed back
- (d) The scheduler finds or loads a runner for the model
- (e) The prompt is sent to the runner's completion endpoint

<!-- area: http-api/chat/scheduler, level: trace -->

## Part G — Reasoning (2.5 points each)

**23.** *(short answer)* Why might Ollama's designers run inference in a **separate child process** rather than inside the main server process? Give at least two reasons.

<!-- area: scheduler/engines, level: reason -->

**24.** *(short answer)* Suppose you want to add a new field to the JSON returned by `/api/show`. Name **two** places in the code base, or project rules, you would need to look at or respect, and explain why.

<!-- area: http-api/contrib, level: reason -->

## Part H — Repository-specific details (1 point each)

**25.** The scheduler has to evict a loaded model to make room. Which one does it pick first?
- A. The one using the most VRAM
- B. The one that was loaded longest ago
- C. An idle one (no active requests), preferring the shortest keep-alive (session duration)
- D. A random one

<!-- area: scheduler, level: recall -->

**26.** Before a load, the scheduler evicts other models early if the new model's predicted memory exceeds what share of free memory?
- A. 50%
- B. 95%
- C. 100%: it only evicts after a load fails
- D. 80%

<!-- area: scheduler, level: recall -->

**27.** Where are newly written model manifests stored on disk?
- A. In `manifests/<host>/<namespace>/<model>/<tag>` as JSON files
- B. Inside the model's largest blob file
- C. In a SQLite database in `~/.ollama`
- D. In `manifests-v2/`, as links to manifest blobs (copies on Windows)

<!-- area: registry, level: recall -->

**28.** For gpt-oss models, which component turns the raw output into thinking, content and tool calls?
- A. The "harmony" parser
- B. Nothing: raw text is returned
- C. The CLI, after the response arrives
- D. The generic `<think>`-tag parser

<!-- area: chat, level: recall -->

**29.** How is the MLX runner process started?
- A. As a Python process
- B. As a goroutine inside the server; no new process
- C. As a separate `mlx-server` binary that ships with Ollama
- D. By re-running the same `ollama` binary with a hidden `runner` subcommand

<!-- area: engines, level: recall -->

**30.** What does `OLLAMA_KEEP_ALIVE=-1` do?
- A. Falls back to the default of 5 minutes
- B. Unloads models immediately after each request
- C. Keeps models loaded indefinitely
- D. It's rejected as invalid

<!-- area: scheduler, level: recall -->

**31.** When a chat's messages are truncated to fit the context window, how are attached images counted?
- A. As a fixed estimate of 768 tokens per image, when the model has a vision projector
- B. By actually running them through the vision encoder
- C. They aren't counted
- D. As their size in bytes divided by 4

<!-- area: chat, level: recall -->

**32.** What do tool-call IDs that Ollama generates look like?
- A. `tool_<function name>`
- B. Sequential integers (`1`, `2`, …)
- C. `call_` followed by 8 random lowercase letters or digits
- D. A UUIDv4

<!-- area: chat, level: recall -->
