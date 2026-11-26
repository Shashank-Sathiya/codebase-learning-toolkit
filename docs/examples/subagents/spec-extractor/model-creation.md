# Spec: model-creation
_Paths: parser/, create/, server/create.go (+create_split_gguf.go), cmd/create_safetensors*.go, fs/gguf/, template/, docs/modelfile.mdx · commit b207a5a3 · files read: 17 (fully or in large part; the ~25 arch-specific create/*.go importers, MLX quant code, and fs/safetensors only skimmed by name)_

Skipped: `*_test.go` bodies (only test names read), template/*.gotmpl + *.json data files (44 entries in template/, summarized below), create/ per-architecture importers (gemma4, laguna, phonon, d3, pplx, clef, ...).
Note: `fs/` contains only `gguf/`, `safetensors/`, `util/bufioutil/` in this commit (no `fs/ggml`).

## Purpose
Turn a user's Modelfile (or `/api/create` request) into an Ollama model manifest. Pipeline: client parses the Modelfile into an `api.CreateRequest` (parser/), uploads referenced files as blobs, the server (server/create.go) decides the source type (existing model, GGUF, safetensors, manifest list), builds layers (model/projector/draft GGUF, template, system, license, params, messages) and writes a config layer + manifest. Safetensors sources go through a separate staged pipeline (create/) with optional MLX quantization. GGUF reading (fs/gguf) supplies architecture, file type, parameter count, chat template; template/ provides Go-template prompt rendering and a fuzzy lookup that maps a GGUF Jinja chat template to a built-in Go template.

## Key types
| name | file:line | role |
|---|---|---|
| Modelfile / Command | parser/parser.go:32, :436 | Ordered list of `{Name, Args}` commands; `FROM` is stored as Name `"model"` |
| ParserError | parser/parser.go:475 | Error with LineNumber |
| state (stateNil/Name/Value/Parameter/Message/Comment) | parser/parser.go:458-467 | Rune-level state machine states |
| modelLayer (GGUF, parameterCount, splitFile, splitLayers) | server/ (used at server/create.go:838-846, 1114-1119) | Layer + parsed GGUF metadata during create |
| splitGGUFCollector / splitGGUFKey | server/create_split_gguf.go:32, :25 | Groups `*-NNNNN-of-MMMMM.gguf` shards into one logical layer |
| PipelineOptions | create/pipeline.go:19 | Quantize, Parser, Renderer, Requires, DraftDir, DraftQuantize, Validation |
| ManifestWriter / ManifestInfo / LayerInfo | create/create.go:97, :89, :80 | Callback + data for writing the safetensors manifest |
| Classification / SourceKind | create/classify.go:35, :11 | SourceFloat / SourceBlockFP8 / SourcePrequantized + effective quantize type |
| TensorSpec / BlobSpec / Transform | create/plan.go:63, :76, :13 | Output blob plan; Transform names (repack_fp4, decode_fp8, stack_experts, ...) |
| Inventory / SourceTensor | create/inventory.go:31, :18 | Safetensors tensor inventory + config of a source dir |
| BlobStore / ManifestBlobStore | create/writer.go:17, :36 | Where blobs get written |
| ModelfileLayerOptions | create/manifest.go:47 | Template/System/License/Parameters/Messages overlay |
| gguf.File | fs/gguf/gguf.go:40 | Lazy streaming GGUF reader |
| gguf.Metadata | fs/gguf/metadata.go:14 | Closed-file snapshot: values, tensors, omitted keys, parameterCount |
| gguf.Model | fs/gguf/model.go:14 | Multi-shard logical model view |
| gguf.FileType | fs/gguf/file_type.go:4 | `general.file_type` enum (FileTypeUnknown = 1024) |
| template.Template / Values / named | template/template.go:96, :195, :58 | Parsed template wrapper; render inputs; built-in template index entry |
| modelfileConfig / createOptions | cmd/create_safetensors.go:23, :123 | CLI-side Modelfile extraction for local safetensors create |

## Key functions / entry points
| name | file:line | what it does |
|---|---|---|
| parser.ParseFile | parser/parser.go:487 | io.Reader -> *Modelfile; BOM/UTF-16 aware; errors with "no FROM line" if no FROM (:615) |
| Modelfile.CreateRequest(relativeDir) | parser/parser.go:58 | Commands -> api.CreateRequest; hashes local files (sha256) to build `Files`/`DraftFiles` maps |
| filesForModel | parser/parser.go:333 | Picks weight files in a dir by priority (see Behavior) |
| fileDigestMap / digestForFile | parser/parser.go:251, :314 | sha256 per file, concurrency GOMAXPROCS-1 (:292) |
| expandPath(s) | parser/parser.go:776, :190 | `~`, `~user`, relative-to-Modelfile, glob expansion |
| Server.CreateHandler | server/create.go:72 | POST /api/create: validate, detect type, stream progress; branches: manifest list / safetensors / From / Files |
| createSafetensorsModel | server/create.go:347 | Stage uploaded files in temp dir, run `create.Create` |
| convertModelFromFilesWithMediaType | server/create.go:666 | Files -> GGUF layers (sorted paths), split grouping, template autodetect |
| ggufLayersWithMediaType | server/create.go:1084 | Read GGUF metadata (maxArraySize=1), classify as model/projector/draft layer |
| createModel | server/create.go:825 | Add layers, fill ConfigV2, auto renderer/parser, ApplyModelfileLayers, write manifest |
| detectChatTemplate | server/model.go:99 | GGUF `tokenizer.chat_template` -> built-in Go template layer (+params layer for stop) |
| create.Create | create/pipeline.go:35 | Safetensors import: inventory -> infer config -> classify -> plan -> write blobs -> config blobs -> manifest |
| create.Classify | create/classify.go:43 | Decide source kind + effective quantization |
| create.Plan | create/plan.go:96 | Inventory+class+policy -> []BlobSpec |
| create.ApplyModelfileLayers | create/manifest.go:178 | Overlay template/system/license/params/messages onto layers |
| gguf.ReadFileMetadata | fs/gguf/metadata.go:24 | Open, read all KVs+tensors, validate tensor ranges, sum parameters |
| gguf.ReadModel | fs/gguf/model.go:24 | Aggregate several shard files |
| template.Parse / Execute / Named | template/template.go:145, :257, :72 | Parse, render, fuzzy-match built-in |
| cmd configFromModelfile / createModel | cmd/create_safetensors.go:50, :135 | Client-side local safetensors create path |

## Behavior & invariants
Modelfile grammar (parser)
- Valid commands (case-insensitive): from, license, template, system, adapter, draft, renderer, parser, parameter, message, requires, capability (parser/parser.go:730-737). Anything else -> ParserError "command must be one of ..." (:472, :525).
- `FROM` is stored as Name "model" (:535). `PARAMETER x v` stores Name = parameter name verbatim (not lowercased) (:546-547). `MESSAGE role text` is stored as Args `"role: text"` (:569-572); role must be system|user|assistant (:726-728).
- Values: bare (ends at whitespace/newline), `"..."`, or `"""..."""` multi-line (:689-708). Single quotes unsupported (TODO :690). Unterminated quote at EOF -> io.ErrUnexpectedEOF (:594-597). Comments start with `#` only at command position (:622).
- Input decoded with `unicode.BOMOverride(UTF8)` so UTF-16/BOM files parse (:496). Only printable runes are kept (:582).
- Round-trip: `Modelfile.String()`/`Command.String()` re-emit with `quote()` (triple-quote if value contains `"` and a newline/leading/trailing space) (:36, :441, :677).
- No FROM -> `errMissingFrom` (:470, :615).

Modelfile -> CreateRequest
- FROM: path-expanded and glob-matched; if the path does not exist (`os.ErrNotExist`) it is treated as a model name -> `req.From` (:75-78). Otherwise files are hashed into `req.Files` (:89-92).
- DRAFT must exist locally (error otherwise) and may not reference the same local path as FROM (:99-108, :218-229; error text "DRAFT must not reference the same local path as FROM").
- ADAPTER hashes into `req.Adapters` (:114-125) but the server rejects adapters: `errAdaptersUnsupported` "LoRA adapters are no longer supported" (server/create.go:50, :103-106).
- CAPABILITY validated via `model.Capability.IsValid()` (:137); REQUIRES must be valid semver, "v" prefix optional, stored without "v" (:141-150); LICENSE repeats append; TEMPLATE/SYSTEM/RENDERER/PARSER last-wins (:126-135).
- Parameters go through `api.FormatParams`; repeated keys with []string values (e.g. stop) accumulate (:160-173). Deprecated params (penalize_newline, low_vram, f16_kv, logits_all, vocab_only, use_mlock, mirostat, mirostat_tau, mirostat_eta) print a warning and are dropped (:45-55, :155-158).
- Directory sources: `filesForModel` priority = `model*.safetensors` (+ one-level nested) > `consolidated*.safetensors` > `pytorch_model*.bin` (must be application/zip) > `consolidated*.pth` > `*.gguf` > `*.bin` (:371-396); else `ErrModelNotFound`. Then adds `*.json`, `**/*.json`, `chat_template.jinja`, `tokenizer.model` (:402-431). Symlinks resolved; paths escaping the dir -> "insecure path" (:277-282).

Server create flow
- Rejects `typical_p` parameter (:84-87); validates capabilities, file paths (relative, no `\` or `:`, max 1024 files: :715-738, :56), digests, license shape, `--draft-quantize` without DRAFT (:97-100).
- Model name via `model.ParseName(cmp.Or(r.Model, r.Name))`; invalid -> 400 (:102-107).
- Source type detection: `.safetensors`/`.gguf` suffix, else sniff first 4 bytes `GGUF` or `FUGG` (:790-823); mixing types -> errMixedModelTypes (:781).
- Dispatch order inside goroutine: `r.List` (manifest list) -> safetensors -> `From` (copy base layers + config via parseFromModel, request Renderer/Parser/Requires override base: :248-258) -> `Files` (GGUF) -> else "neither 'from' or 'files' was specified" 400 (:168-275).
- `From` + cloud/remote host: stores `RemoteModel`/`RemoteHost` in config instead of layers (:223-236). DRAFT is not allowed with remote (:277-280).
- Quantize on GGUF/From is rejected: "create-time quantization is only supported for safetensors imports" (:743-745, :829-831). Allowed quant types: int4, int8, nvfp4, mxfp4, mxfp8 (:753).
- Old manifest blobs pruned after success unless `envconfig.NoPrune()` (:179, :197, :318).
- Panics in the worker goroutine are recovered and sent as "internal server error" (:337-342).
- GGUF model layer -> config: ModelFormat "gguf", ModelFamily = architecture, ModelType = HumanNumber(param count), FileType string (:859-868). Auto renderer/parser defaults for gemma4 (also sets stop `<turn|>` if unset), laguna, nemotron_h* (:869-889).
- Projector layer if `general.type` is projector/mmproj, or has `vision.block_count` but no `block_count`, or arch clip with encoder flags (:1101-1106, :1124-1137). Adapter GGUF (`general.type`=adapter) rejected (:1098).
- Draft layers use media type `manifest.MediaTypeImageDraft`; config.Draft records format/arch (:890-895).
- Split GGUF: files named `<prefix>-NNNNN-of-MMMMM.gguf` (regex server/create_split_gguf.go:18), grouped by `split.count` metadata (:102-110); requires Ollama >= 0.35.0 (:15, server/create.go:898-902).
- Layer overlay order in `ApplyModelfileLayers`: TEMPLATE replaces both `.prompt` and `.template` layers after `template.Parse` validation (create/manifest.go:179-190); SYSTEM replaces (:192-199); LICENSE appended (:205-210); PARAMETERS merged over inherited params layer, request wins (:212-250); MESSAGES replace (:252-263).
- Chat template autodetect only for the main (non-draft) GGUF: `detectTemplate=true` only in convertModelFromFiles (server/create.go:659, :663, :706). It takes the first GGUF layer with a non-empty chat template; if no match it silently keeps layers (server/model.go:109-113).

Safetensors pipeline (create/)
- Min Ollama version constant 0.19.0 (create/create.go:24); Phonon models bumped to >= 0.40.9 regardless of request (create/pipeline.go:86-88).
- Stages in Create: ReadInventory -> arch-specific prep (Phonon, LFM3 speech, Clef, Qwen3_5 d3/pplx) -> inferSafetensorsConfig -> validate requires -> validateMLXSource -> Classify -> quantize policy -> Plan -> draft layers -> WriteBlobs -> config JSON blobs (media type `application/vnd.ollama.image.json`) -> writeManifest (pipeline.go:41-172).
- Classification: float (quantizable on request), block-FP8 (auto -> mxfp8; F8_E5M2 unsupported), prequantized (copied through) (classify.go:13-17, :49-50).
- Quantization eligibility: only 2D `.weight` (or 3D stacked experts), not embed/norm/bias/audio_tower (create/create.go:99-122, :196). Alignment group sizes: nvfp4 16, int4/int8 64, else 32 (:149-156).
- Safetensors + FROM-model overlay is rejected (errSafetensorsFrom, server/create.go:351-353).
- Server stages uploaded blobs into a temp dir; metadata files capped at 64 MiB (`maxSafetensorsMetadataSize`, :56).
- Client (cmd): safetensors path used only if FROM dir has config.json + *.safetensors (create/create.go:54-77); requires exactly one FROM and at most one DRAFT (cmd/cmd.go:262-275); ADAPTER errors (cmd/create_safetensors.go:85-86).

GGUF reading (fs/gguf)
- Magic `GGUF` = little endian, `FUGG` = big endian; version must be >= 1 (gguf.go:80-95). Version 1 strings are null-terminated (:254-267).
- Value types 0-12 (uint8..float64) incl. arrays (nested arrays unsupported -> ErrUnsupported) (:22-36, :283-310).
- Limits: MaxStringLength 16 MiB, MaxArraySize 64 Mi elements, MaxTensorDims 4 (:15-20, :147-149).
- Key/values and tensors are read lazily (lazy[T]); errors can surface after Open (`File.Err`, :569-572). Tensor data offset = end of header aligned to `general.alignment` (default 32) (:102-109, :120-135).
- ReadFileMetadata: `maxArraySize` 0 -> default 1024, negative -> keep all; larger arrays are skipped and listed in `OmittedKeys` (metadata.go:10, :24-26, :41-43). Server calls it with 1 (server/create.go:1093).
- `Metadata.KeyValue` auto-prefixes the architecture (`<arch>.key`) unless key starts with `general.` or `tokenizer.`; `split.*` tried exactly first (metadata.go:71-88). Architecture default "unknown"; Kind from `general.type` (:142-148).
- Validation: every tensor's offset+size must fit in the file (gguf.go:536-567). Parameter count = sum of tensor element counts with overflow check (metadata.go:45-52).
- ReadModel aggregates shards; shards must have matching architecture and file type (model.go:56-60).
- FileType enum order mirrors llama.cpp ids (F32=0, F16=1, ... BF16=32, ..., Q2_0), Unknown=1024 (file_type.go:6-51).

Templates (template/)
- Built-ins embedded via `//go:embed *.gotmpl *.json` (template.go:26-28). index.json maps `{name, template(Jinja source)}`; `<name>.gotmpl` is the Go template; optional `<name>.json` holds `Parameters.Stop` (:30-66). CRLF normalized (:43).
- `Named(jinjaSource)` = Levenshtein nearest of all index entries; accepted only if distance < 100 (:79-91).
- `Parse` uses `missingkey=zero` with funcs json, currentDate, yesterdayDate, toTypeScriptType (:120-146). If the template uses neither `messages` nor `response` vars, `{{ .Response }}` is appended (:159-162).
- `Execute`: Prompt+Suffix => FIM-style render (:263); templates referencing `.Messages` get full chat (System, Messages, Tools, Think, ThinkLevel, IsThinkSet) (:272-281); otherwise legacy per-turn rendering with System/Prompt/Response, cutting everything after `.Response` for the final turn (:284-330).
- `DefaultTemplate` = `{{ .Prompt }}` (:94).

## Interactions
- CLI: cmd/cmd.go:228 `parser.ParseFile`; :392 `modelfile.CreateRequest(filepath.Dir(filename))`; :370 `safetensorsCreateOptions` decides local safetensors path vs API upload; `--quantize` on non-safetensors errors (cmd.go:380-381).
- Remote safetensors: cmd/create_safetensors_remote.go:32 uploads source files then sends api.CreateRequest (:256).
- server/create.go uses `create.*` (Create, ApplyModelfileLayers, LicenseStrings), `manifest.*` (BlobsPath, NewLayerFromLayer, WriteManifestWithMetadata), `gguf.ReadFileMetadata`, `compatmigrate.RewriteLlama3MetadataLayer` (:849) and `compatmigrate.RunnerForManifest` (:931), `mlx/quant`, `mlxrunner`.
- template/ is imported by create/manifest.go:180 (validation) and server/model.go:109 (autodetect).

## Configuration
- `envconfig.NoPrune()` disables blob pruning after create (server/create.go:179).
- Constants: maxCreateFiles 1024, maxSafetensorsMetadataSize 64 MiB (:55-58); splitGGUFMinOllamaVersion "0.35.0" (create_split_gguf.go:15); SafetensorsMinOllamaVersion "0.19.0".
- CLI flags: `--quantize`, `--draft-quantize`, `--combine` (cmd/cmd.go:322-357).
- Request fields: Quantize/Quantization (aliases via cmp.Or, server/create.go:390), Info overrides (applyCreateInfo :527), RemoteHost, List.

## Error handling & edge cases
- Bad-request classification is by `errors.Is` lists (server/create.go:263, :286, :310); other failures stream as `{"error":...}` without a status.
- Streaming is cancelled via request ctx (:151-157); `stream:false` waits for the final message (:329-331).
- Unknown/mixed file types -> errUnknownType/errMixedModelTypes (:711, :782). Safetensors passed to the GGUF path -> errOnlyGGUFSupported (:672-673).
- Runner detection failure only warns; keeps conservative ggml default (:929-935).
- Parser quirk: a bad char in a PARAMETER or MESSAGE name yields unexpected-EOF error; PARAMETER name chars limited to alnum/underscore (parser.go:647-655).
- Glob with no match falls back to the literal path (parser.go:200-202), so a non-existent FROM becomes a model name.

## Tests
- parser/parser_test.go (1351 lines): ParseFile (quoting, comments, messages, UTF-16, multibyte, round-trip format), CreateRequest incl. file/glob/draft rules, `filesForModel` (test names at :25-1018). parser/expandpath_test.go: `~` handling.
- template/template_test.go: Named, Parse, ParseError, Execute with messages/suffix, date funcs, collate, tool arg/property JSON rendering.
- server/create_test.go: path/digest validation, too-many-files, oversized safetensors metadata, panic recovery, remoteURL; create_fuzz_test.go fuzzing.
- create/*_test.go: quantization policy, classify, plan, writer, manifest, per-arch importers. fs/gguf tests: reader, metadata, tensor, model, keyvalue.
- cmd/create_safetensors_test.go and _remote_test.go.

## Recent changes (git log -15 on these paths)
Dominated by MLX/safetensors model support in create/: Inkling 2 Mini (cecac8bf), ripple preview (d63b7026), Qwen3.8 Flash Next (c053d1e9), CUDA device rejection (2e7b870f), AutoTrust decision (d666cdb2), LFM3 GGUF + speech (3fbc609b, f067033f), Phonon TTS (6ef847b8, 5e31438d, 675150d6), d3/Flint/PPLX decision models (f20eb3b3, f580b548, 8be580ad), q2_0 GGUF tensor/file types (cc3cacf2), "New model..." (00bef57a).

## Facts suitable for quiz questions
1. The Modelfile parser recognizes 12 commands: from, license, template, system, adapter, draft, renderer, parser, parameter, message, requires, capability (parser/parser.go:730-737).
2. `FROM` is stored internally as command name `"model"` (parser/parser.go:535).
3. A FROM path that does not exist on disk is treated as a model name (`req.From`) (parser/parser.go:75-78).
4. MESSAGE args are stored as `"role: content"`; valid roles are system, user, assistant (parser/parser.go:569-572, :726).
5. Multi-line values use triple double-quotes; single quotes are an unimplemented TODO (parser/parser.go:689-708).
6. `ollama create` rejects ADAPTER: "LoRA adapters are no longer supported" (server/create.go:50, :103).
7. GGUF magic `GGUF` is little-endian and `FUGG` is big-endian (fs/gguf/gguf.go:81-84).
8. Default GGUF tensor alignment is 32 unless `general.alignment` is set (fs/gguf/gguf.go:120-124).
9. `Metadata.KeyValue` prefixes the architecture to keys except those starting with `general.` or `tokenizer.` (fs/gguf/metadata.go:80-82).
10. Chat-template autodetect accepts a Levenshtein distance below 100 (template/template.go:87).
11. If a template lacks `.Messages`/`.Response`, Parse appends `{{ .Response }}` (template/template.go:159-162).
12. Create-time quantization (int4/int8/nvfp4/mxfp4/mxfp8) is only supported for safetensors, not GGUF (server/create.go:743-753).
13. Split GGUF imports require Ollama >= 0.35.0 (server/create_split_gguf.go:15).

## Open questions
- `docs/modelfile.mdx` documents FROM/PARAMETER/TEMPLATE/SYSTEM/LICENSE/MESSAGE/CAPABILITY/REQUIRES but, per grep, never mentions ADAPTER, DRAFT, RENDERER or PARSER, and the TOC (lines 7-23) omits REQUIRES although a `### REQUIRES` section exists (:234). Docs vs code gap.
- Docs list only a subset of PARAMETER names; the list in api.FormatParams (outside this area) was not read, so the exact accepted set and case-sensitivity of parameter names is unverified.
- `server/model.go`, `manifest/`, `compatmigrate/`, `api.FormatParams`, `applyCreateInfo` internals and `createManifestList` (server/create.go:947+) were out of scope or only skimmed.
- Whether `parseFromModel` copies the base template/system layers (which `ApplyModelfileLayers` then replaces) was not read (unverified).
- Exact count of built-in templates in index.json was not counted (44 files in template/ overall).
