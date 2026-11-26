# Spec: registry-storage
_Paths: server/images.go, server/download.go, server/upload.go, server/auth.go, manifest/, types/model/, transfer/, auth/, envconfig/ · commit b207a5a3 · files read: 14 (name.go, paths.go, layer.go, manifest.go [parts], auth/auth.go, server/auth.go, server/images.go [parts], server/download.go [parts], server/upload.go [parts], transfer/transfer.go, transfer/redirect.go [parts], envconfig/config.go [parts], cmd/cmd.go initializeKeypair, api/client.go)_
_Skipped: *_test.go bodies (only test names listed), types/model/testdata fuzz corpus, transfer/sparse_*.go. Line numbers are 1-based from the working tree at the commit above._

## Purpose
Defines how a model is named (`host/namespace/model:tag`), how manifests and
content-addressed blobs are laid out under `OLLAMA_MODELS`, and how models are
pulled from / pushed to an OCI/Docker-v2-style registry (default
`registry.ollama.ai`), including bearer-token auth that is obtained by signing a
challenge with the user's ed25519 SSH key (`~/.ollama/id_ed25519`).

## Key types
| name | file:line | role |
|---|---|---|
| `model.Name` | types/model/name.go:93 | Parsed name: Host, Namespace, Model, Tag, ProtocolScheme |
| `manifest.Manifest` | manifest/manifest.go:43 | Manifest JSON (schema v2) or manifest list or list-child reference; private fields cache path/digest/name |
| `manifest.Layer` | manifest/layer.go:12 | `{mediaType,digest,size,from?,name?}`; `Status` is not serialized (`json:"-"`) |
| `registryOptions` | server/images.go:57 | Insecure, Username/Password, Token, optional CheckRedirect |
| `registryChallenge` | server/auth.go:107 | Parsed `WWW-Authenticate` Realm/Service/Scope |
| `blobDownload` / `blobDownloadPart` | server/download.go:42,58 | Resumable multi-part download state, keyed by digest in `blobDownloadManager` (:40) |
| `blobUpload` / `blobUploadPart` | server/upload.go:30,344 | Multi-part upload state, keyed by digest in `blobUploadManager` (:28) |
| `transfer.Blob`, `DownloadOptions`, `UploadOptions`, `AuthChallenge` | transfer/transfer.go:35,~50,~66,~92 | Parallel whole-blob transfer API for tensor models |

## Key functions / entry points
| name | file:line | what it does |
|---|---|---|
| `model.ParseName` | types/model/name.go:140 | `Merge(ParseNameBare(s), DefaultName())` - fills defaults |
| `model.ParseNameBare` | name.go:146 | Splits right-to-left: tag (after last ":" if it is after last "/"), model, namespace, then host with optional `scheme://` |
| `Name.IsFullyQualified` | name.go:268 | Validates host, namespace, model, tag (not digest) |
| `Name.Filepath` | name.go:292 | `host/namespace/model/tag`; panics if not fully qualified |
| `Name.DisplayShortest` | name.go:231 | Omits default host and default namespace; always includes `:tag` |
| `Name.BaseURL` | name.go:317 | `scheme://host` of the registry |
| `manifest.BlobsPath` | manifest/paths.go:400 | Validates digest, maps `sha256:` to `sha256-`, creates dir, returns `<models>/blobs/sha256-<hex>`; `""` returns the blobs dir |
| `manifest.V2PathForName` | paths.go:78 | `<models>/manifests-v2/<host>/<ns>/<model>/<tag>` (canonical host `ollama.com`) |
| `manifest.resolveManifestPath` | paths.go:96 | Resolution order: digest-reference name, then v2 path, then legacy `manifests/` (both default-host spellings) |
| `manifest.WriteManifestData` | manifest.go:1099 | Writes manifest bytes as blob, symlinks (Windows: copies) v2 name to it, removes legacy entry |
| `manifest.WriteManifestList` | manifest.go:1111 | Writes a `manifest.list.v2` document pointing at per-runner child manifests |
| `manifest.RemoveNamed` / `RemoveUnreferencedBlobs` | manifest.go:259 / :602 | Delete a name, GC blobs not reachable from any named manifest |
| `manifest.NewLayer*` | layer.go:39,90,134 | Hash into blobs dir (temp file then rename, chmod 0644, touch mtime) |
| `server.PullModel` | server/images.go:1193 | Pull manifest, select child if list, download layers, verify sha256, write manifest, prune old layers |
| `server.PushModel` | images.go:1047 | Upload missing layers then PUT manifest |
| `server.makeRequestWithRetry` / `makeRequest` | images.go:1692 / :1767 | HTTP with one 401 re-auth retry; applies redirect policy |
| `server.getAuthorizationToken` | server/auth.go:138 | Signs challenge and fetches bearer token from realm |
| `auth.Sign` / `auth.GetPublicKey` / `auth.NewNonce` | auth/auth.go:53,21,44 | ed25519 signing helpers |
| `envconfig.Models/Host/Remotes` | envconfig/config.go:113,22,166 | Storage dir, listen/connect host, allowed remote hosts |
| `transfer.Download` / `transfer.Upload` | transfer/transfer.go:~150,~158 | Validate digests then run parallel transfer |

## Behavior & invariants
### Naming
- Defaults: host `registry.ollama.ai`, namespace `library`, tag `latest`, scheme `https` (types/model/name.go:38-43).
- Name grammar (comment): host up to 350 chars may contain `:`/`.`; namespace/model/tag up to 80 chars; namespace forbids `.`; `:` allowed only in host (and digest) (name.go:118-132, 333-372). First char must be alphanumeric or `_` (name.go:350,374-376).
- A separator with an empty part yields the sentinel `"!MISSING!"` so validation fails (name.go:36, 386-396).
- A tag is detected only if the last ":" comes after the last "/" so `host:port/ns/model` is not misread as a tag (name.go:150-153).
- `IsValid()` currently equals `IsFullyQualified()`; digest checking was removed (name.go:257-264).
- `Name.String()` omits scheme; `EqualFold` ignores scheme and compares host/ns/model/tag case-insensitively (name.go:212,309).
- `ParseNameFromFilepath` requires exactly 4 path segments (name.go:182-197).

### On-disk layout (under `envconfig.Models()`)
- `blobs/sha256-<64 hex>`: content-addressed; digest regex `^sha256[:-][0-9a-fA-F]{64}$` (manifest/paths.go:32,400-420).
- `manifests/<host>/<ns>/<model>/<tag>`: legacy tree (paths.go:23,65-76).
- `manifests-v2/<host>/<ns>/<model>/<tag>`: new tree; each entry is a symlink (relative) to a manifest *blob*; on Windows or symlink failure it is a file copy (manifest.go:1248-1285; "Avoid symlinks on windows" at :1273).
- v2 host mapping: both `registry.ollama.ai` and `ollama.com` count as the default public host; v2 files use `ollama.com`; logical names normalize to `registry.ollama.ai` (paths.go:225-243,305-307). `:` in host is escaped as `%3A` in v2 dir names (paths.go:275-281).
- Windows cannot represent `host:port` in the legacy tree, so legacy lookups skip such names (paths.go:300-303).
- Manifest blobs are written content-addressed; existing identical blob is reused (manifest.go:1287-1300).
- `manifestStoreMu` serializes manifest writes and blob GC (manifest.go:24,1144,603).
- Writing v2 removes legacy entries unless a `...PreserveLegacy` variant is used (manifest.go:1099-1120,1156-1160).
- `WriteLegacyAnchor` writes a legacy manifest with extra layers for manifest-blob digests so an older daemon's GC will not delete them on downgrade (manifest.go:1163-1168; used at images.go:1565-1575).
- A "digest reference name" such as `sha256-<hex>` or a 12-64 hex prefix under default host/namespace/`latest` resolves directly to a local blob (paths.go:309-370, regexp :19).

### Manifest formats
- Single manifest: `schemaVersion 2`, mediaType `application/vnd.docker.distribution.manifest.v2+json`, config layer + layers, optional `runner`/`format` (manifest.go:32,1057-1065).
- Manifest list: mediaType `application/vnd.ollama.manifest.list.v2+json`, children in `manifests` (manifest.go:33,64-75). A child is serialized as a bare reference `{mediaType,digest,runner,format}` (manifest.go:60-89).
- Runner values `mlx|ggml|llamacpp`; formats `safetensors|gguf` (manifest.go:35-40).
- Runner preference when selecting a child: darwin/arm64 = mlx, llamacpp, ggml; otherwise llamacpp, ggml, mlx (manifest.go:854-860). Explicit runner narrows to just that runner (:868-875).
- Layer media types are `application/vnd.ollama.image.{model,projector,adapter,embed,template,system,license,params,messages,tensor,json,draft}`; config is `application/vnd.docker.container.image.v1+json` (manifest/layer.go:21-37).

### Pull (server/images.go:1193-1344)
1. Parse name; reject `http://` scheme unless `Insecure` (`errInsecureProtocol`) (:1214-1216, errors var :54).
2. Build `deleteMap` from blobs referenced by the previous local manifest, for pruning afterward (:1197-1212).
3. GET `{base}/v2/{ns}/{model}/manifests/{tag}` with `Accept: <list>, <manifest>` (:1655-1660).
4. If a list: `pullSelectedManifest` picks the child by runner preference, downloads the child manifest blob via transfer, verifies it, rejects nested lists (:1432-1480).
5. If plain manifest and a runner is requested, mismatch with declared `mf.Runner` errors (`ErrNoCompatibleManifest`) (:1228-1240).
6. `requiresMLX` gate; `checkModelRequires` compares config `requires` to the running version via semver, ignoring prereleases suffix and `0.0.0` dev builds (:1243-1257,1374-1430).
7. Layers = `mf.Layers` + config. If any layer is `application/vnd.ollama.image.tensor` use `pullWithTransfer`; else per-blob `downloadBlob` (:1259-1280).
8. Verify sha256 of every non-cache-hit blob; on `errDigestMismatch` delete the blob (:1291-1316, `verifyBlob` :1870). A cache-hit flag is ANDed across duplicate digests so a config sharing a layer's digest cannot skip verification (:1281-1290).
9. `WriteManifestData`, then downgrade anchor, then prune the old unreferenced blobs unless `OLLAMA_NOPRUNE` (:1318-1340).

### Push (images.go:1047-1127)
- Reads local manifest; list manifests push all child layers/manifests (`pushLayersForManifestList` :1129); tensor models use `pushWithTransfer` (:1595); otherwise `uploadBlob` per layer then `PUT .../manifests/{tag}` with Content-Type of the manifest.
- `uploadBlob` does `HEAD .../blobs/{digest}`; if present, skips (server/upload.go:369-385). Otherwise `POST .../blobs/uploads/` (with `?mount=<digest>&from=<ns/model>` if `layer.From` set); `201 Created` means cross-repo mount succeeded (upload.go:55-93).

### Blob download/upload (server/)
- Part count target 16; part size clamped to [100 MB, 1000 MB] for both download and upload (download.go:100-104, upload.go:49-53). Part sizes use `format.MegaByte`.
- Partial files: `<blob>-partial` (sparse, truncated to total) and `<blob>-partial-N` JSON state files; resumed by Globbing `Name+"-partial-*"` (download.go:131-140,219-232).
- Download flow: HEAD for Content-Length, then a GET with a discovery redirect check to find the CDN `directURL` (30 s timeout, exponential backoff) (download.go:219-262). Parts download via errgroup limited to 16, each retried up to `maxRetries = 6` with `2^try` s sleep; stalls (`errPartStalled`) do not consume retries; `ENOSPC`/cancel abort at once (download.go:32,282-318). On success partial files removed and `-partial` renamed to final blob (download.go:322-334).
- Upload mount: `http.StatusCreated` on initial POST marks completed (upload.go:72-79).

### Redirect / SSRF policy
- Default `makeRequest` redirect policy: max 10 hops, same host, or both ends in `allowedRedirectHosts` = ollama.com, ollama.ai, hf.co, huggingface.co (suffix match); `--insecure` allows any (images.go:1743-1750 area, list at :1735). Otherwise `errBlockedRedirect`.
- `transfer.ValidateRedirectTarget` additionally resolves hostnames and rejects non-public IPs unless `allowPrivate`; its allow list adds `cloudflarestorage.com` (transfer/redirect.go:137-143,160). `transfer` default client never auto-follows redirects (`http.ErrUseLastResponse`) (transfer/transfer.go defaultClient).

### Auth / signing
- Key: `~/.ollama/id_ed25519`, hard-coded name (auth/auth.go:19,27,59). Generated at `serve` startup by `initializeKeypair` (OpenSSH PEM, mode 0600; pub key 0644) if absent (cmd/cmd.go:2292-2330, called :2275).
- `auth.Sign` returns `<base64 pubkey blob>:<base64 signature>` (auth/auth.go:83-84). `NewNonce` = base64url (no padding) of N random bytes (auth.go:44-51).
- Registry 401 flow: `makeRequestWithRetry` parses `www-authenticate` (`Bearer realm=...,service=...,scope=...`), calls `getAuthorizationToken`, stores token in `regOpts.Token`, retries once; a second 401 yields `errUnauthorized` (images.go:1692-1742, 1858-1868).
- Token request: realm URL + `service`, one `scope` per space-separated scope, `ts` (unix secs), `nonce` (16 bytes); signed payload is `GET,<url>,<base64(hex(sha256("")))>` sent in the `Authorization` header (server/auth.go:113-158).
- Realm host must equal original request host, otherwise error "realm host ... does not match" (server/auth.go:144-147). Token comes from `api.TokenResponse.Token` (auth.go:179-184).
- Later requests use `Authorization: Bearer <token>`, else Basic auth if user+password set (images.go:1781-1787).
- The same `auth.Sign` is reused for ollama.com API calls (api/client.go:89, server/cloud_proxy.go:415, anthropic/anthropic.go:1349, app tools).

## Interactions
- Called from HTTP routes: `PullModel` at server/routes.go:1547, `PushModel` at :1607; `server/model.go:32` pulls implicitly.
- `manifest` imports `envconfig` and `types/model` (manifest/paths.go:12-13); `transfer` imports `manifest` for `ValidateDigest` (transfer/transfer.go:~18, :~176).
- `server` bridges to `transfer` via `downloadWithTransfer` (images.go:1502) and `pushWithTransfer` (:1595), injecting `getAuthorizationToken` as the `GetToken` refresh callback.
- `PruneLayers` (images.go:988) walks blobs, skips ones newer than `layerPruneGracePeriod = 1h` (images.go:42,1011), deletes invalid-named files, then calls `manifest.RemoveUnreferencedBlobs`.
- `CopyModel` (images.go:915) copies manifest bytes (narrowing manifest lists to locally present children, :942) - no blob duplication.

## Configuration
| var | default | effect | file:line |
|---|---|---|---|
| `OLLAMA_MODELS` | `$HOME/.ollama/models` | Root for `blobs/`, `manifests/`, `manifests-v2/` | envconfig/config.go:113-124 |
| `OLLAMA_HOST` | `http://127.0.0.1:11434` | Bind/connect URL; bare `ollama.com` becomes `https://ollama.com:443`; default port 80/443 for explicit http/https; invalid port falls back with a warning | config.go:22-60 |
| `OLLAMA_REMOTES` | `ollama.com` | Comma list of allowed remote model hosts | config.go:166-174 |
| `OLLAMA_NOPRUNE` | false | Skip pruning blobs on startup/pull | config.go:226; images.go:1334 |
| `OLLAMA_MAX_TRANSFER_STREAMS` | 4 | Body-bearing concurrency for tensor transfers | config.go:287; images.go:~1640 |
| `OLLAMA_ORIGINS`, `OLLAMA_AUTH` (`UseAuth`), `OLLAMA_NO_CLOUD` | | CORS / auth toggle / cloud off | config.go:86,232,238 |
- `envconfig.Var` trims whitespace then surrounding `"` and `'` (config.go:378-380).
- Transfer constants: concurrency 64 each way, `maxRetries` 6, resume threshold 64 MB, default stall timeout 10 s (transfer/transfer.go constants; transfer/download.go:493). Server downloader stall timeout 30 s (download.go:106). Transfer UA `ollama-transfer/1.0`; server UA `ollama/<ver> (<arch> <os>) Go/<ver>` (images.go:1795).

## Error handling & edge cases
- 404 from registry maps to `os.ErrNotExist`; other >=400 return `"<code>: <body>"` (images.go:1727-1738).
- `ErrInvalidDigestFormat`, `ErrAmbiguousDigestPrefix` (paths.go:17-18); invalid names yield `os.ErrNotExist` from path funcs (paths.go:66,98).
- Dangling v2 symlink on Windows or POSIX falls back to legacy lookup (paths.go:118-133; manifest/downgrade_test.go:100).
- `OpenVerifiedManifest` / `readVerifiedManifest` check that the file resolves inside the root and that the blob hash matches its filename digest (manifest.go:1398-1500,1616-1690; `TestParseNamedManifestRejectsUnsafeSymlinks`).
- `checkPullRequires` ignores malformed versions and dev build `0.0.0` (images.go:1412-1431).
- Failed config fetch while checking `requires` is non-fatal (images.go:1385-1395).
- Pull with a bad existing manifest only warns (images.go:1204).
- `PruneLayers` logs and returns nil if GC errors (images.go:1037-1040).

## Tests
- types/model/name_test.go: part parsing, validity, filepath allocs, `DisplayShortest`, namespace validation; fuzz corpus in testdata.
- manifest/manifest_test.go (~35 tests): symlink v2 storage, digest references, manifest lists and runner selection, migration, removal/GC with locking, Windows copy behavior, unsafe symlinks. manifest/downgrade_test.go: legacy anchor/prune keeping list blobs.
- server/auth_test.go: challenge parse, URL building, cross-domain realm rejection. server/download_test.go: redirects, stalls. server/images_test.go: pull/push of manifest lists, copy narrowing, redirect policies, `requires` checks, prune grace period.
- transfer/transfer_test.go, redirect_test.go. envconfig/config_test.go: Host, Origins, Bool/Uint, KeepAlive, etc. auth/ has no tests.

## Recent changes (git log, these paths)
Most recent commits touching these paths are mostly model-support work (e.g. cecac8bf Inkling 2 Mini, f067033f LFM3, 6ef847b8 Phonon). Storage-relevant: 4d2e2501 transfer proxy support for redirect targets; 9d353328 reuse verified manifests in inference routes; a896fdf0 avoid symlinks on Windows; 991421d4 allow RC builds to pull matching `min_version`; d9dec150 reduce model lookup overhead. Direction: manifests-v2 content-addressed layout, manifest lists with per-runner children (MLX vs GGML), hardened redirect/SSRF handling.

## Facts suitable for quiz questions
1. Default registry host, namespace and tag are `registry.ollama.ai`, `library`, `latest` (types/model/name.go:38-41).
2. Host max length is 350; other parts max 80 (name.go:333-342).
3. Blob files are named `sha256-<hex>` in `<OLLAMA_MODELS>/blobs` (manifest/paths.go:400-409).
4. New manifests live in `manifests-v2`, and are symlinks to manifest blobs (paths.go:23; manifest.go:1248-1285); the on-disk v2 host for the public registry is `ollama.com` (paths.go:26,235-243).
5. Manifest-list media type is `application/vnd.ollama.manifest.list.v2+json` (manifest.go:33).
6. Default runner preference on darwin/arm64 is mlx, llamacpp, ggml (manifest.go:854-857).
7. Parallel parts: 16 target parts, 100 MB min, 1000 MB max (server/download.go:100-104).
8. A 201 on `POST blobs/uploads/?mount=` means the blob was mounted from another repo (server/upload.go:72-79).
9. Auth uses `~/.ollama/id_ed25519`; signature format is `<pubkey>:<sig>` (auth/auth.go:27,83-84).
10. The token request signs `GET,<url>,<base64(hex(sha256("")))>` and rejects realm hosts that differ from the registry host (server/auth.go:144-150).
11. Orphan blobs younger than 1 hour are not pruned by `PruneLayers` (server/images.go:42,1011).
12. Cross-host redirects are allowed only among ollama.com, ollama.ai, hf.co, huggingface.co (suffix match) unless `--insecure` (server/images.go:1735-1750).

## Open questions
- `OLLAMA_AUTH` / `envconfig.UseAuth` is defined (config.go:232) but I found no consumer in `server/*.go`; where is it enforced? (unverified)
- `manifest.MigrateManifestLinks` (manifest.go:1565): no non-test caller found by grep; its use at startup not confirmed.
- transfer/transfer.go's package comment says "in x/" and refers to a TODO to integrate into server/download.go; the package is now top-level `transfer/` - comment appears stale.
- Exact line numbers marked `~` (transfer option structs, `Download`/`Upload`, MaxTransferStreams call site) and the redirect-policy block in `makeRequest` were read but approximated; re-check before quoting.
- Full details of `readVerifiedManifest`/`openManifestFileLocked` symlink validation (manifest.go:1435-1690) and `namedManifestRefs` enumeration were only skimmed.
- Pull of `OLLAMA_MODELS` containing relative paths is not normalized in `Models()`; behavior unverified.
