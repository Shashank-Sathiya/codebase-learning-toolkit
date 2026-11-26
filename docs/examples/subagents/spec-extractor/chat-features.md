# Spec: chat-features
_Paths: server/prompt.go, model/renderers/, model/parsers/, thinking/, tools/, harmony/, format/ · commit b207a5a3 · files read: ~22 (fully: server/prompt.go, renderer_resolution.go, renderers/renderer.go, renderers/thinking.go, parsers/parsers.go, thinking/parser.go, thinking/template.go, tools/tools.go; partly: routes.go ChatHandler, qwen3.go, harmony parser, inkling2.go, llama_server.go)_

Skipped: ~50 per-model renderer/parser files (read only the registries and qwen3 as a representative), `*_test.go`, `model/renderers/testdata/*.jinja2` reference templates. `format/` is NOT about structured output (see Purpose).

## Purpose
Turns an `/api/chat` request into a model prompt and turns raw model output back into structured `{content, thinking, tool_calls}`.
- Prompt side: either a Go text/template (`m.Template`) or a named Go "renderer" (`m.Config.Renderer`), selected in `renderPrompt` (server/prompt.go:146-167).
- Truncation: `chatPrompt` drops oldest messages until the tokenized prompt fits `NumCtx`, always keeping system messages and the last message (server/prompt.go:20-103).
- Output side: a per-model "builtin parser" (`model/parsers`, selected by `Config.Parser`, or harmony for gpt-oss) or, as fallback, template-derived heuristics: `thinking.Parser` for `<think>` tags and `tools.Parser` for tool calls (server/routes.go:3292-3360).
- Structured output (`format`: `"json"` or a JSON schema) is NOT implemented in these packages. `req.Format` is passed to the runner, where llama_server turns it into a grammar or `json_schema` (llm/llama_server.go:1771-1797). Parsers only influence it via `ThinkingClose()` and optional `StructuredOutputFrames` (server/routes.go:2917-2929).
- `format/` is only human-readable number/bytes/time formatting (format/format.go:15-34: `HumanNumber`); it is used e.g. to parse "31B" parameter counts (server/renderer_resolution.go:86).

## Key types
| name | file:line | role |
|---|---|---|
| `Renderer` interface (`Thinking()`, `Render(msgs, tools, think)`, `LeadingBOS()`) | model/renderers/renderer.go:10-14 | one implementation per model family |
| `RendererRegistry` / `Register` | model/renderers/renderer.go:16-38 | external registrations take priority over the built-in switch |
| `Parser` interface (`Init`, `Add`, `PreservedTokens`, `ThinkingClose`, `HasToolSupport`, `HasThinkingSupport`) | model/parsers/parsers.go:12-29 | streaming output parser contract |
| `PassthroughParser` | model/parsers/parsers.go:124-148 | returns everything as content, no tools/thinking |
| `Qwen3Parser` (state machine) | model/parsers/qwen3.go:34-43 | representative: thinking -> content -> `<tool_call>` states (qwen3.go:13-21) |
| `HarmonyMessageHandler` / `HarmonyParser` | harmony/harmonyparser.go:36, 265 | gpt-oss channel parser; also implements `parsers.Parser` |
| `FunctionNameMap` | harmony/harmonyparser.go:380 | renames user tool names to harmony-valid names and back |
| `thinking.Parser` | thinking/parser.go:47-52 | generic `<think>`-style tag splitter with 5-state machine (parser.go:10-28) |
| `tools.Parser` | tools/tools.go:20-27 | template-derived tool-call detector (states tools.go:12-18) |
| `model.Thinking{Values, Default}` | types/model/thinking.go:11 | what thinking levels a model advertises |
| `model.StructuredOutputFrames` | types/model/structured.go:6 | markers (thinking open/close, content open) for framed structured output |
| `chatExecutionMode` (Native / Rendered) | server/routes.go:2953-2958 | whether llama-server's own jinja is used or Ollama renders |

## Key functions / entry points
| name | file:line | what it does |
|---|---|---|
| `chatPrompt` | server/prompt.go:23 | truncate + tag images + render; returns prompt and media |
| `imageTaggedMessages` | server/prompt.go:105 | builds `MediaData` per image; for template models inserts `[img-N]` markers (replacing a `[img]` placeholder or prefixing) |
| `renderPrompt` | server/prompt.go:146 | renderer path if `Config.Renderer != ""`, else `m.Template.Execute` with `template.Values` |
| `resolveRendererName` / `resolveGemma4Renderer` | server/renderer_resolution.go:21, 34 | maps legacy `gemma4` to `gemma4-small`/`gemma4-large` by name (e2b/e4b vs 12b/26b/31b), then by `ModelType` param count (>=12B is large), default small |
| `RenderWithRenderer` / `rendererForName` | model/renderers/renderer.go:40, 57 | lookup by name; unknown name returns error `unknown renderer %q` |
| `ResolveThinking` | model/renderers/thinking.go:31 | normalizes the requested `think` against the model's advertised levels |
| `ParserForName` | model/parsers/parsers.go:49 | returns a fresh parser by name, nil if unknown |
| `ChatHandler` | server/routes.go:3045 | orchestrates everything below |
| `parserNameForModel`, `shouldUseHarmony` | server/routes.go:92, 80 | `Config.Parser` wins; else harmony for gpt-oss models whose template contains `<|start|>` and `<|end|>` |
| `filterThinkTags` | server/routes.go:3702 | for qwen3 / deepseek-r1, strips `<think>` blocks from assistant messages before the final user message |
| `truncateNativeChatMessages` | server/routes.go:3591 | same truncation algorithm for native (llama-server jinja) mode using `ApplyChatTemplate` |
| `prepareStructuredOutput` | server/routes.go:2917 | returns thinking-close strings + optional frames (only when format set and parser implements `StructuredOutputFrames`) |
| `thinking.InferTags` | thinking/template.go:250 | guesses open/close think tags from a Go template (see invariants) |
| `thinking.TemplateSupportsThinking` | thinking/template.go:186 | raw-template (jinja) check for `<think>`+`</think>` or `content.split('</think>')` |
| `tools.NewParser` / `parseTag` | tools/tools.go:41, tools/template.go:17 | tool-call tag = first text node inside the template's `.ToolCalls` branch, else `{` |

## Behavior & invariants
- Prompt selection: a non-empty `Config.Renderer` always wins over the template (server/prompt.go:147). Renderer models do not get `[img-N]` tags added by `imageTaggedMessages` (server/prompt.go:121-123, 135) because renderers emit their own image tags (`RenderImgTags=true` set at server init, server/routes.go:130).
- Template path passes `Think` (bool), `ThinkLevel` (string), `IsThinkSet` to the template (server/prompt.go:157-163).
- Truncation loop (only when `truncate`, default true unless `req.Truncate` is false; forced false for MLX models): for i from 0, render `system messages from msgs[:i]` + `msgs[i:]`, tokenize, and stop at the first i where tokens <= `opts.NumCtx` (server/prompt.go:35-73; routes.go:3320-3323). The last message is always kept even if it still overflows (prompt.go:68-72).
- Only `Role == "system"` messages from the dropped prefix are re-prepended; they are placed before the retained messages (prompt.go:39-44, 85). System messages in the retained part are not duplicated.
- Image budget: if `m.ProjectorPaths != nil`, each image counts as a fixed 768 tokens (heuristic, explicit TODO) (prompt.go:30, 57-61). Images count only for retained messages.
- Cost note: truncation re-renders and re-tokenizes the whole prompt for each candidate start index (O(n) tokenize calls) (prompt.go:37-54). `TestChatPromptTokenizeCalls` exists for this (prompt_test.go:280).
- `mllama` models reject more than one image per message (prompt.go:110-112).
- Inkling2 on MLX with media uses `RenderInkling2WithImages` and records `TagOffsets` per media item (prompt.go:86-95).
- System prompt injection: `chatMessagesForRequest` prepends `m.System` as a system message unless the first request message is already system; model-baked `m.Messages` come first (server/routes.go:3680-3698). For `inkling2`, role `developer` is rewritten to `system` (routes.go:3688-3693).
- Thinking resolution in ChatHandler: `think = renderers.ResolveThinking(requested, thinking)` (routes.go:3235). If the model has advertised levels: omitted or unsupported name -> default; `false` on a model that cannot turn thinking off -> lowest advertised level `Values[0]` (renderers/thinking.go:31-49). Harmony advertises `low/medium/high`, default `medium` (thinking.go:11-16); `"max"` is mapped to `"high"` for harmony (routes.go:3277-3283).
- Thinking on a model without the thinking capability: HTTP 400 `"%q does not support thinking"` when `think` is true, unless context key `relax_thinking` is set, in which case it is reset to nil (routes.go:3243-3254).
- Builtin parser flow: `Init(tools, lastMessage, think)` may rewrite tools (harmony renames them) and sees the last message for prefill; processed tools go to the renderer (routes.go:3303-3326). Each streamed chunk goes through `parser.Add(content, done)`; tool calls get IDs `call_` + 8 random chars from `[a-z0-9]` (routes.go:2872-2878, 3412-3414). A chunk with no content/thinking/calls is dropped unless `Done` or logprobs present (routes.go:3416-3421). A parser error cancels generation and emits an error frame (routes.go:3401-3405, 3478-3481).
- Fallback (no builtin parser): `thinkTagParser` is only created if `think` is true and `InferTags` finds both tags; if the prompt already ends with the opening tag, the parser is pre-fed the opening tag (routes.go:3345-3355). Tool parser is created only if tools were requested and the builtin parser lacks tool support (routes.go:3357-3360).
- `thinking.Parser` rules: leading whitespace ignored while looking for the opener; if text arrives that is not the opener (or a prefix of it), thinking is considered skipped and the text is returned untouched (thinking/parser.go:79-109). Whitespace after the opener and after the closer is eaten (parser.go:110-154). Partial closing tag at the buffer end is held back (parser.go:134-141).
- `InferTags`: finds a `.Thinking` field inside a `range .Messages`; takes the nearest enclosing ListNode's first and last TextNode (trimmed) as open/close tag (thinking/template.go:245-306). Heuristic, known TODO (template.go:273).
- `tools.Parser`: tag found by bytes search with partial-suffix buffering (tools.go:110-124). For tag `{` or `[`, tool calls are only recognized if the content before the tag is whitespace; otherwise state becomes Done and everything is plain content (tools.go:72-80). For `{`/`[` tags the call ends when brackets balance, ignoring brackets in strings (tools.go:349-392). `Content()` returns the buffered text only if the tag is `{`/`[` and no call was parsed (tools.go:394-404).
- Tool-call/content emission in the non-builtin path: if the tool parser returns content it is sent; else if calls, content is cleared and calls get IDs; else content is held back, and flushed at `Done` via `toolParser.Content()` (routes.go:3446-3468).
- Qwen3 parser: thinking starts in state CollectingThinking if the model supports thinking and think is true (or nil with `defaultThinking`) because the prompt already ends with `<think>` (qwen3.go:19-21, 69-85). `ThinkingClose()` returns `</think>` only while in thinking state (qwen3.go:56-61). `qwen3` registration has no thinking support, `qwen3-thinking` has and defaults on (parsers.go:58-61).
- Harmony: tool calls are always one at a time at message end, so parsing is deferred until `done`; invalid JSON args yields an error (harmony/harmonyparser.go:432-453). `ThinkingClose()` lists the `<|end|><|start|>assistant<|channel|>final...<|message|>` spellings and returns nil on content prefill (harmonyparser.go:469-481). `<|call|>` is intentionally not preserved so llama-server stops on it (harmonyparser.go:483-493).
- Structured output + thinking: if a parser returns `ThinkingClose` strings and the request has a grammar/schema, the schema is converted to a grammar and wrapped by `thinkingGrammar` so the format applies only after thinking ends (llm/llama_server.go:1789-1797). `format` of `"json"` uses `grammarJSON`; an object starting with `{` is a schema; anything else errors `invalid format` (llama_server.go:1773-1786). `null` and `""` mean unset (routes.go:2920).
- `StructuredOutputFrames` is only implemented by some parsers (inkling2 found at model/parsers/inkling2.go:100); it inspects the tail of the rendered prompt to decide whether the thought or answer frame is open (inkling2.go:103-121).

## Interactions
- Called by: `ChatHandler` (server/routes.go:3045; chatPrompt call at 3324), `GenerateHandler` also calls `chatPrompt` and `ParserForName` (routes.go:547, 687). OpenAI/Anthropic compat layers reach this through the same handlers (unverified).
- Calls: `m.Template.Execute` (template package), `renderers.RenderWithRenderer`, `r.Tokenize` / `LlamaServer.ApplyChatTemplate` (llm), `r.Completion` with `PreservedTokens`, `ToolCallTag`, `LeadingBOS`, `ThinkingClose`, `FormatFrames` (routes.go:3374-3390).
- `Parser.PreservedTokens()` tells llama-server not to strip structural special tokens from detokenized output (parsers.go:19-21). `toolParser.Tag()` is sent as `ToolCallTag` (routes.go:2890-2895).
- `usesOllamaRenderedChat`: if the model has a Renderer, a Parser, is harmony, or uses a Go template, Ollama renders and llama-server's jinja is disabled (`DisableJinja`); otherwise native mode with llama-server's chat template (routes.go:2968-2990). MLX models are always "rendered" mode (routes.go:2960-2966).

## Configuration
- Model config fields: `Config.Renderer`, `Config.Parser`, `Config.ModelFamily`, `Config.ModelType`, `Config.ModelFamilies` (contains `mllama`).
- Request fields: `think` (bool or string level), `truncate` (default true), `format`, `tools`, `shift`, `debug_render_only` (returns rendered prompt without inference, routes.go:3329-3340).
- Env: `OLLAMA_GO_TEMPLATE` via `envconfig.GoTemplate` and `PreferChatTemplate` decide Go-template vs jinja (routes.go:3004-3012 region, `shouldUseGoTemplate`). Details in unverified territory beyond that function. `OLLAMA_EXPERIMENT=client2` is unrelated here.
- Constants: image token estimate 768 (prompt.go:30); gemma4 large threshold 12_000_000_000 params (renderer_resolution.go:18).
- Renderer names built in: ~35 names (renderer.go:61-141), e.g. `qwen3-coder`, `qwen3.5`, `deepseek3.1`, `gemma4*`, `lfm2/lfm3*`, `nemotron-3*`, `olmo3*`, `glm-4.7`, `cohere`, `laguna`, `glimmer`, `inkling2`. Parser names: ~30 (parsers.go:55-117) including `passthrough` and `harmony`. The two name sets differ (e.g. parser `qwen3`, `qwen3-thinking`, `ministral`, `deepseek3`, `harmony` have no renderer entry here).

## Error handling & edge cases
- Unknown renderer name -> error `unknown renderer "x"` (renderer.go:42-44); `LeadingBOSForRenderer` returns "" for unknown (renderer.go:48-55). Unknown parser name -> nil, which falls back to template heuristics (routes.go:3307-3308 then 3345+).
- Empty messages -> returns an empty assistant response with `done_reason: "load"` (loads model only) (routes.go:3228-3237 area; `DoneReason: "load"`).
- Prompt render or tokenize error -> HTTP 500 `chat prompt error` (routes.go:3325-3328).
- `top_logprobs` must be 0..20 else 400 (routes.go:3068-3071).
- Truncation never drops below the last message; a single oversized message is sent anyway and left to the runner (prompt.go:68-72). Native truncation additionally skips when `NumCtx <= 0` or only one message (routes.go:3592-3594).
- `optionsForPrompt` clamps `NumCtx` to the runner's actual `ContextLength()` for truncation decisions (routes.go:2939-2951).
- Thinking parser `Add` after a partial tag keeps buffering; a stream that ends mid-tag relies on `Done` handling in the caller (routes.go:3434-3438).

## Tests
- server/prompt_test.go: `TestChatPrompt` (truncation table), `TestChatPromptTokenizeCalls`, renderer image-tag tests (GLM-OCR, tool images, explicit placeholders, LFM3), Inkling image offsets after truncation, dynamic gemma4 renderer resolution.
- model/renderers/*_test.go: per-model golden tests plus `*_reference_test.go` comparing against upstream jinja templates in `testdata/` (e.g. gemma4_reference_test.go, 2116 lines).
- model/parsers/*_test.go: per-parser streaming tests (largest: gemma4_test.go 1503, qwen3coder_test.go 1329, lfm2_test.go 1272); parsers_test.go covers shared helpers.
- thinking/parser_test.go (`TestExtractThinking`, `TestThinkingStreaming`), thinking/template_test.go; tools/tools_test.go (1364 lines), tools/template_test.go; harmony/harmonyparser_test.go (538 lines).

## Recent changes (git log, last 15 for these paths)
Dominated by new-model support and MLX runner work: Inkling 2 (23b94a2d, cecac8bf), disabled thinking mapped to lowest supported level (56326191), ripple (d63b7026), MiMo V2.6 renderer (355eaee3), LFM3 (3fbc609b, f067033f), gemma renderer updates (f52b9e74), Flint (f580b548, 3295b3e9), d3 decision models (f20eb3b3, c185cf5d), qwen3coder closing-tag fix (64a901e7), tool schema keyword preservation (a5864fcb).

## Facts suitable for quiz questions
1. A non-empty `Config.Renderer` takes precedence over the Go template in `renderPrompt` (server/prompt.go:147).
2. Truncation keeps all earlier `system` messages and always at least the last message (server/prompt.go:39-44, 68-72).
3. Each image is estimated at 768 tokens for truncation, only when the model has projector paths (server/prompt.go:30, 57).
4. `truncate` defaults to true and is forced false for MLX models (server/routes.go:3320-3323).
5. Structured output (`format`) is converted to a grammar/json_schema in llm/llama_server.go, not in the renderers/parsers packages (llm/llama_server.go:1771-1786).
6. `format/` contains only number/bytes/time humanizers; `HumanNumber` renders 1e9 as "1B" (format/format.go:15-22).
7. gpt-oss uses the harmony parser when its template contains `<|start|>` and `<|end|>` (server/routes.go:80-90); `Config.Parser` overrides this (routes.go:92-97).
8. Tool call IDs are `call_` + 8 random chars from `[a-z0-9]` (server/routes.go:2872-2878).
9. The generic tool parser derives its tag from the first text node in the template's `.ToolCalls` branch, defaulting to `{` (tools/template.go:17-45).
10. For tag `{` or `[`, a tool call is only recognized when preceded solely by whitespace (tools/tools.go:72-80).
11. `ResolveThinking` maps `think:false` to `Values[0]` when the model cannot disable thinking (model/renderers/thinking.go:38-40).
12. Legacy renderer `gemma4` resolves to `gemma4-large` for names containing 12b/26b/31b, or `ModelType` >= 12B parameters (e2b/e4b names give small); default is small (server/renderer_resolution.go:18, 57-75).

## Open questions
- Exact `server/prompt_test.go` truncation expectations were not read in detail (only test names).
- Which per-model renderers/parsers pair up (names differ between the two registries) was not mapped; most renderer/parser files were not read.
- How `GenerateHandler` uses `chatPrompt`/parsers beyond the cited lines, and how OpenAI/Anthropic compat maps `response_format` to `format`, were not verified.
- `template.Values`/Go-template rendering details (template package) and `thinkingGrammar`/`schemaGrammar` internals are outside this area and unread.
- Env-var precedence for `OLLAMA_GO_TEMPLATE` vs `PreferChatTemplate` only skimmed (`shouldUseGoTemplate`).
