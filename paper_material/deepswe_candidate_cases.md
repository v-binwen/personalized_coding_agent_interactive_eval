# DeepSWE Candidate Cases

Static selector over downloaded raw DeepSWE tasks. This does not run Docker.

- Source root: `src/harbor/deepswe-raw/tasks`
- Total tasks scanned: `113`
- Score = feasibility score + UX-gap potential score.
- Infra risk is shown for local validation planning; it is not used to reject research-worthy tasks.
- Oracle solution patch size is not used.

## Dataset Distribution

### Languages

- `typescript`: `35`
- `python`: `34`
- `go`: `34`
- `rust`: `5`
- `javascript`: `5`

### Categories

- `feature_request`: `106`
- `bugfix`: `4`
- `enhancement`: `3`

## Top 30 By Selection Score

| Rank | Task | Lang | Repo | Score | UX gap | Feas. | Infra risk | Title | Why suitable |
|---:|---|---|---|---:|---:|---:|---:|---|---|
| 1 | `httpx-multipart-response-parsing` | `python` | `encode/httpx` | 133 | 92 | 41 | 13 | Add multipart response parsing to HTTPX | UX-gap signal: header; UX-gap signal: headers; UX-gap signal: response; UX-gap signal: async |
| 2 | `langchain-request-coalescing` | `python` | `langchain-ai/langchain` | 130 | 84 | 46 | 22 | Add request coalescing to `Runnable` | UX-gap signal: request; UX-gap signal: api; UX-gap signal: config; UX-gap signal: coalescing |
| 3 | `fastapi-deprecation-response-headers` | `python` | `fastapi/fastapi` | 115 | 86 | 29 | 20 | Add deprecation, sunset, and successor headers to FastAPI routes | UX-gap signal: deprecation; UX-gap signal: deprecated; UX-gap signal: header; UX-gap signal: headers |
| 4 | `ofetch-per-origin-circuit-breaker` | `typescript` | `unjs/ofetch` | 111 | 83 | 28 | 22 | Add a per-origin circuit breaker to ofetch | UX-gap signal: error message; UX-gap signal: response; UX-gap signal: request; UX-gap signal: cli |
| 5 | `abs-module-cache-flags` | `go` | `abs-lang/abs` | 110 | 83 | 27 | 8 | Harden module loading, cache introspection, and script flags | UX-gap signal: api; UX-gap signal: cli; UX-gap signal: cache; UX-gap signal: caching |
| 6 | `effect-sse-httpapi-streaming` | `typescript` | `Effect-TS/effect` | 105 | 81 | 24 | 8 | Add SSE streaming endpoints to HttpApi | UX-gap signal: header; UX-gap signal: headers; UX-gap signal: response; UX-gap signal: cli |
| 7 | `httpx-deterministic-cookie-store` | `typescript` | `encode/httpx` | 100 | 73 | 27 | 8 | Add a deterministic CookieStore with modern Set-Cookie parsing | UX-gap signal: header; UX-gap signal: headers; UX-gap signal: response; UX-gap signal: request |
| 8 | `bandit-incremental-cache-control` | `python` | `PyCQA/bandit.git` | 96 | 62 | 34 | 12 | Add incremental cache controls to Bandit | UX-gap signal: cli; UX-gap signal: config; UX-gap signal: cache; UX-gap signal: caching |
| 9 | `mnamer-daemon-watch-lifecycle` | `python` | `jkwill87/mnamer` | 91 | 61 | 30 | 18 | Validate daemon watch, status, and log lifecycle | UX-gap signal: cli; UX-gap signal: config; UX-gap signal: async; UX-gap signal: batch |
| 10 | `onedump-dump-encryption-pipeline` | `go` | `liweiyi88/onedump` | 86 | 61 | 25 | 8 | Add transparent encryption to dump uploads | UX-gap signal: header; UX-gap signal: config; UX-gap signal: stream; UX-gap signal: streaming |
| 11 | `clack-async-autocomplete-options` | `typescript` | `bombshell-dev/clack` | 86 | 64 | 22 | 12 | Add async autocomplete options and fetch lifecycle handling | UX-gap signal: config; UX-gap signal: cache; UX-gap signal: caching; UX-gap signal: async |
| 12 | `gql-incremental-graphql-delivery` | `python` | `graphql-python/gql` | 84 | 52 | 32 | 12 | Add GraphQL incremental delivery with @defer and @stream | UX-gap signal: response; UX-gap signal: concurrent; UX-gap signal: async; UX-gap signal: stream |
| 13 | `aiomonitor-task-snapshots-diff` | `python` | `aio-libs/aiomonitor` | 83 | 49 | 34 | 8 | Add task snapshots, inspection, and diffing to aiomonitor | UX-gap signal: header; UX-gap signal: headers; UX-gap signal: api; UX-gap signal: cli |
| 14 | `arktype-json-schema-refs-dependencies` | `typescript` | `arktypeio/arktype` | 83 | 61 | 22 | 8 | Add JSON Schema refs and dependency keywords | UX-gap signal: error message; UX-gap signal: format; UX-gap signal: schema; UX-gap signal: parser |
| 15 | `cliffy-config-file-parsing` | `typescript` | `c4spar/cliffy` | 83 | 59 | 24 | 14 | Add config file parsing to Cliffy commands | UX-gap signal: cli; UX-gap signal: config; UX-gap signal: cache; UX-gap signal: sync |
| 16 | `helm-array-merge-strategies` | `go` | `helm/helm` | 82 | 57 | 25 | 12 | Add configurable array merge strategies to Helm value coalescing | UX-gap signal: warning; UX-gap signal: cli; UX-gap signal: config; UX-gap signal: coalescing |
| 17 | `query-persist-restored-query-state` | `typescript` | `TanStack/query` | 82 | 54 | 28 | 13 | Preserve restored query state in persisted snapshots | UX-gap signal: cache; UX-gap signal: deterministic; UX-gap signal: pagination; UX-gap signal: invalid |
| 18 | `happy-dom-deterministic-intersectionobserver` | `typescript` | `capricorn86/happy-dom` | 79 | 47 | 32 | 8 | Implement a deterministic IntersectionObserver in Happy DOM | UX-gap signal: async; UX-gap signal: sync; UX-gap signal: parsing; UX-gap signal: deterministic |
| 19 | `fd-deterministic-multi-key-sorting` | `rust` | `sharkdp/fd` | 78 | 60 | 18 | 8 | Add deterministic multi-key sorting to fd | UX-gap signal: cli; UX-gap signal: batch; UX-gap signal: render; UX-gap signal: parsing |
| 20 | `scc-bounded-memory-spilling` | `go` | `boyter/scc.git` | 77 | 56 | 21 | 13 | Add bounded-memory spilling to SCC aggregation | UX-gap signal: request; UX-gap signal: cli; UX-gap signal: config; UX-gap signal: stream |
| 21 | `fastapi-implicit-head-options` | `python` | `fastapi/fastapi` | 77 | 52 | 25 | 16 | Add implicit HEAD and automatic OPTIONS responses to FastAPI routes | UX-gap signal: header; UX-gap signal: headers; UX-gap signal: response; UX-gap signal: api |
| 22 | `updo-policy-alerting` | `go` | `Owloops/updo` | 76 | 60 | 16 | 8 | Add policy-based alerting for failures, latency, and SSL expiry | UX-gap signal: header; UX-gap signal: headers; UX-gap signal: response; UX-gap signal: cli |
| 23 | `happy-dom-abort-pending-body-reads` | `typescript` | `capricorn86/happy-dom` | 76 | 44 | 32 | 13 | Abort pending body reads on shutdown | UX-gap signal: response; UX-gap signal: request; UX-gap signal: async; UX-gap signal: parsing |
| 24 | `actionlint-action-pinning-lint` | `go` | `rhysd/actionlint` | 75 | 54 | 21 | 15 | Add action pinning linting for actions and reusable workflows | UX-gap signal: error message; UX-gap signal: cli; UX-gap signal: config; UX-gap signal: lint |
| 25 | `vulture-persistent-analysis-cache` | `python` | `jendrikseipp/vulture` | 71 | 41 | 30 | 12 | Add a persistent analysis cache to Vulture | UX-gap signal: warning; UX-gap signal: cli; UX-gap signal: cache; UX-gap signal: concurrent |
| 26 | `abs-stepped-slices` | `go` | `abs-lang/abs` | 70 | 45 | 25 | 8 | Add stepped slices for arrays and strings | UX-gap signal: format; UX-gap signal: parsing; UX-gap signal: parser; UX-gap signal: preserve |
| 27 | `kea-atomic-signal-selectors` | `typescript` | `keajs/kea.git` | 69 | 41 | 28 | 8 | Add atomic signal selectors to Kea | UX-gap signal: api; UX-gap signal: config; UX-gap signal: render; UX-gap signal: invalid |
| 28 | `pebble-durability-wait-apis` | `go` | `cockroachdb/pebble` | 68 | 43 | 25 | 12 | Add durability callbacks and wait APIs for sync writes | UX-gap signal: api; UX-gap signal: cli; UX-gap signal: config; UX-gap signal: sync |
| 29 | `awilix-async-container-initialization` | `typescript` | `jeffijoe/awilix` | 68 | 44 | 24 | 17 | Add dependency-aware async initialization to the container | UX-gap signal: error message; UX-gap signal: api; UX-gap signal: concurrency; UX-gap signal: async |
| 30 | `dynamodb-toolbox-lazy-recursive-schemas` | `typescript` | `dynamodb-toolbox/dynamodb-toolbox` | 68 | 50 | 18 | 13 | Add lazy recursive schemas with DTO and JSON Schema export | UX-gap signal: cache; UX-gap signal: format; UX-gap signal: schema; UX-gap signal: serialization |

## Diverse Shortlist

This list limits repeated languages and repositories so it is better for experiment planning than the raw top-30.

| Rank | Task | Lang | Repo | Score | UX gap | Feas. | Infra risk | Title | Why suitable |
|---:|---|---|---|---:|---:|---:|---:|---|---|
| 1 | `httpx-multipart-response-parsing` | `python` | `encode/httpx` | 133 | 92 | 41 | 13 | Add multipart response parsing to HTTPX | UX-gap signal: header; UX-gap signal: headers; UX-gap signal: response; UX-gap signal: async |
| 2 | `langchain-request-coalescing` | `python` | `langchain-ai/langchain` | 130 | 84 | 46 | 22 | Add request coalescing to `Runnable` | UX-gap signal: request; UX-gap signal: api; UX-gap signal: config; UX-gap signal: coalescing |
| 3 | `fastapi-deprecation-response-headers` | `python` | `fastapi/fastapi` | 115 | 86 | 29 | 20 | Add deprecation, sunset, and successor headers to FastAPI routes | UX-gap signal: deprecation; UX-gap signal: deprecated; UX-gap signal: header; UX-gap signal: headers |
| 4 | `ofetch-per-origin-circuit-breaker` | `typescript` | `unjs/ofetch` | 111 | 83 | 28 | 22 | Add a per-origin circuit breaker to ofetch | UX-gap signal: error message; UX-gap signal: response; UX-gap signal: request; UX-gap signal: cli |
| 5 | `abs-module-cache-flags` | `go` | `abs-lang/abs` | 110 | 83 | 27 | 8 | Harden module loading, cache introspection, and script flags | UX-gap signal: api; UX-gap signal: cli; UX-gap signal: cache; UX-gap signal: caching |
| 6 | `effect-sse-httpapi-streaming` | `typescript` | `Effect-TS/effect` | 105 | 81 | 24 | 8 | Add SSE streaming endpoints to HttpApi | UX-gap signal: header; UX-gap signal: headers; UX-gap signal: response; UX-gap signal: cli |
| 7 | `httpx-deterministic-cookie-store` | `typescript` | `encode/httpx` | 100 | 73 | 27 | 8 | Add a deterministic CookieStore with modern Set-Cookie parsing | UX-gap signal: header; UX-gap signal: headers; UX-gap signal: response; UX-gap signal: request |
| 8 | `bandit-incremental-cache-control` | `python` | `PyCQA/bandit.git` | 96 | 62 | 34 | 12 | Add incremental cache controls to Bandit | UX-gap signal: cli; UX-gap signal: config; UX-gap signal: cache; UX-gap signal: caching |
| 9 | `mnamer-daemon-watch-lifecycle` | `python` | `jkwill87/mnamer` | 91 | 61 | 30 | 18 | Validate daemon watch, status, and log lifecycle | UX-gap signal: cli; UX-gap signal: config; UX-gap signal: async; UX-gap signal: batch |
| 10 | `onedump-dump-encryption-pipeline` | `go` | `liweiyi88/onedump` | 86 | 61 | 25 | 8 | Add transparent encryption to dump uploads | UX-gap signal: header; UX-gap signal: config; UX-gap signal: stream; UX-gap signal: streaming |
| 11 | `clack-async-autocomplete-options` | `typescript` | `bombshell-dev/clack` | 86 | 64 | 22 | 12 | Add async autocomplete options and fetch lifecycle handling | UX-gap signal: config; UX-gap signal: cache; UX-gap signal: caching; UX-gap signal: async |
| 12 | `gql-incremental-graphql-delivery` | `python` | `graphql-python/gql` | 84 | 52 | 32 | 12 | Add GraphQL incremental delivery with @defer and @stream | UX-gap signal: response; UX-gap signal: concurrent; UX-gap signal: async; UX-gap signal: stream |
| 13 | `aiomonitor-task-snapshots-diff` | `python` | `aio-libs/aiomonitor` | 83 | 49 | 34 | 8 | Add task snapshots, inspection, and diffing to aiomonitor | UX-gap signal: header; UX-gap signal: headers; UX-gap signal: api; UX-gap signal: cli |
| 14 | `arktype-json-schema-refs-dependencies` | `typescript` | `arktypeio/arktype` | 83 | 61 | 22 | 8 | Add JSON Schema refs and dependency keywords | UX-gap signal: error message; UX-gap signal: format; UX-gap signal: schema; UX-gap signal: parser |
| 15 | `cliffy-config-file-parsing` | `typescript` | `c4spar/cliffy` | 83 | 59 | 24 | 14 | Add config file parsing to Cliffy commands | UX-gap signal: cli; UX-gap signal: config; UX-gap signal: cache; UX-gap signal: sync |
| 16 | `helm-array-merge-strategies` | `go` | `helm/helm` | 82 | 57 | 25 | 12 | Add configurable array merge strategies to Helm value coalescing | UX-gap signal: warning; UX-gap signal: cli; UX-gap signal: config; UX-gap signal: coalescing |
| 17 | `query-persist-restored-query-state` | `typescript` | `TanStack/query` | 82 | 54 | 28 | 13 | Preserve restored query state in persisted snapshots | UX-gap signal: cache; UX-gap signal: deterministic; UX-gap signal: pagination; UX-gap signal: invalid |
| 18 | `happy-dom-deterministic-intersectionobserver` | `typescript` | `capricorn86/happy-dom` | 79 | 47 | 32 | 8 | Implement a deterministic IntersectionObserver in Happy DOM | UX-gap signal: async; UX-gap signal: sync; UX-gap signal: parsing; UX-gap signal: deterministic |
| 19 | `fd-deterministic-multi-key-sorting` | `rust` | `sharkdp/fd` | 78 | 60 | 18 | 8 | Add deterministic multi-key sorting to fd | UX-gap signal: cli; UX-gap signal: batch; UX-gap signal: render; UX-gap signal: parsing |
| 20 | `scc-bounded-memory-spilling` | `go` | `boyter/scc.git` | 77 | 56 | 21 | 13 | Add bounded-memory spilling to SCC aggregation | UX-gap signal: request; UX-gap signal: cli; UX-gap signal: config; UX-gap signal: stream |
| 21 | `fastapi-implicit-head-options` | `python` | `fastapi/fastapi` | 77 | 52 | 25 | 16 | Add implicit HEAD and automatic OPTIONS responses to FastAPI routes | UX-gap signal: header; UX-gap signal: headers; UX-gap signal: response; UX-gap signal: api |
| 22 | `updo-policy-alerting` | `go` | `Owloops/updo` | 76 | 60 | 16 | 8 | Add policy-based alerting for failures, latency, and SSL expiry | UX-gap signal: header; UX-gap signal: headers; UX-gap signal: response; UX-gap signal: cli |
| 23 | `actionlint-action-pinning-lint` | `go` | `rhysd/actionlint` | 75 | 54 | 21 | 15 | Add action pinning linting for actions and reusable workflows | UX-gap signal: error message; UX-gap signal: cli; UX-gap signal: config; UX-gap signal: lint |
| 24 | `vulture-persistent-analysis-cache` | `python` | `jendrikseipp/vulture` | 71 | 41 | 30 | 12 | Add a persistent analysis cache to Vulture | UX-gap signal: warning; UX-gap signal: cli; UX-gap signal: cache; UX-gap signal: concurrent |
| 25 | `sqlite-utils-safe-import-checkpoints` | `python` | `simonw/sqlite-utils` | 67 | 39 | 28 | 13 | Add safe import checkpoints and invariant validation | UX-gap signal: api; UX-gap signal: cli; UX-gap signal: format; UX-gap signal: schema |
| 26 | `bandit-interprocedural-taint-checks` | `python` | `PyCQA/bandit.git` | 66 | 28 | 38 | 12 | Add interprocedural taint checks for Bandit injection sinks | UX-gap signal: request; UX-gap signal: taint; UX-gap signal: format; UX-gap signal: render |
| 27 | `testem-bail-on-test-failure` | `javascript` | `testem/testem` | 65 | 41 | 24 | 21 | Add bail-on-test-failure handling to Testem | UX-gap signal: error message; UX-gap signal: warning; UX-gap signal: cli; UX-gap signal: config |
| 28 | `textual-richlog-follow-state` | `python` | `Textualize/textual` | 65 | 27 | 38 | 8 | Restore RichLog follow-state parity and expand reflow behavior | UX-gap signal: render; UX-gap signal: no longer; UX-gap signal: preserve; requirement wording: must x5 |
| 29 | `yjs-map-conflict-detection` | `javascript` | `yjs/yjs` | 57 | 25 | 32 | 13 | Add deterministic map conflict detection to Y.Map writes | UX-gap signal: config; UX-gap signal: deterministic; UX-gap signal: policy; requirement wording: must x5 |
| 30 | `boa-hierarchical-evaluation-cancellation` | `rust` | `boa-dev/boa` | 40 | 22 | 18 | 8 | Add hierarchical evaluation cancellation to Boa | UX-gap signal: api; UX-gap signal: cancellation; requirement wording: must x23; requirement wording: return x6 |

## Laptop Validation Order

This reorders the diverse shortlist by local validation convenience after preserving UX-oriented selection.

| Rank | Task | Lang | Repo | Score | UX gap | Feas. | Infra risk | Title | Why suitable |
|---:|---|---|---|---:|---:|---:|---:|---|---|
| 1 | `httpx-multipart-response-parsing` | `python` | `encode/httpx` | 133 | 92 | 41 | 13 | Add multipart response parsing to HTTPX | UX-gap signal: header; UX-gap signal: headers; UX-gap signal: response; UX-gap signal: async |
| 2 | `langchain-request-coalescing` | `python` | `langchain-ai/langchain` | 130 | 84 | 46 | 22 | Add request coalescing to `Runnable` | UX-gap signal: request; UX-gap signal: api; UX-gap signal: config; UX-gap signal: coalescing |
| 3 | `abs-module-cache-flags` | `go` | `abs-lang/abs` | 110 | 83 | 27 | 8 | Harden module loading, cache introspection, and script flags | UX-gap signal: api; UX-gap signal: cli; UX-gap signal: cache; UX-gap signal: caching |
| 4 | `effect-sse-httpapi-streaming` | `typescript` | `Effect-TS/effect` | 105 | 81 | 24 | 8 | Add SSE streaming endpoints to HttpApi | UX-gap signal: header; UX-gap signal: headers; UX-gap signal: response; UX-gap signal: cli |
| 5 | `fastapi-deprecation-response-headers` | `python` | `fastapi/fastapi` | 115 | 86 | 29 | 20 | Add deprecation, sunset, and successor headers to FastAPI routes | UX-gap signal: deprecation; UX-gap signal: deprecated; UX-gap signal: header; UX-gap signal: headers |
| 6 | `httpx-deterministic-cookie-store` | `typescript` | `encode/httpx` | 100 | 73 | 27 | 8 | Add a deterministic CookieStore with modern Set-Cookie parsing | UX-gap signal: header; UX-gap signal: headers; UX-gap signal: response; UX-gap signal: request |
| 7 | `ofetch-per-origin-circuit-breaker` | `typescript` | `unjs/ofetch` | 111 | 83 | 28 | 22 | Add a per-origin circuit breaker to ofetch | UX-gap signal: error message; UX-gap signal: response; UX-gap signal: request; UX-gap signal: cli |
| 8 | `bandit-incremental-cache-control` | `python` | `PyCQA/bandit.git` | 96 | 62 | 34 | 12 | Add incremental cache controls to Bandit | UX-gap signal: cli; UX-gap signal: config; UX-gap signal: cache; UX-gap signal: caching |
| 9 | `onedump-dump-encryption-pipeline` | `go` | `liweiyi88/onedump` | 86 | 61 | 25 | 8 | Add transparent encryption to dump uploads | UX-gap signal: header; UX-gap signal: config; UX-gap signal: stream; UX-gap signal: streaming |
| 10 | `aiomonitor-task-snapshots-diff` | `python` | `aio-libs/aiomonitor` | 83 | 49 | 34 | 8 | Add task snapshots, inspection, and diffing to aiomonitor | UX-gap signal: header; UX-gap signal: headers; UX-gap signal: api; UX-gap signal: cli |
| 11 | `arktype-json-schema-refs-dependencies` | `typescript` | `arktypeio/arktype` | 83 | 61 | 22 | 8 | Add JSON Schema refs and dependency keywords | UX-gap signal: error message; UX-gap signal: format; UX-gap signal: schema; UX-gap signal: parser |
| 12 | `clack-async-autocomplete-options` | `typescript` | `bombshell-dev/clack` | 86 | 64 | 22 | 12 | Add async autocomplete options and fetch lifecycle handling | UX-gap signal: config; UX-gap signal: cache; UX-gap signal: caching; UX-gap signal: async |
| 13 | `mnamer-daemon-watch-lifecycle` | `python` | `jkwill87/mnamer` | 91 | 61 | 30 | 18 | Validate daemon watch, status, and log lifecycle | UX-gap signal: cli; UX-gap signal: config; UX-gap signal: async; UX-gap signal: batch |
| 14 | `gql-incremental-graphql-delivery` | `python` | `graphql-python/gql` | 84 | 52 | 32 | 12 | Add GraphQL incremental delivery with @defer and @stream | UX-gap signal: response; UX-gap signal: concurrent; UX-gap signal: async; UX-gap signal: stream |
| 15 | `happy-dom-deterministic-intersectionobserver` | `typescript` | `capricorn86/happy-dom` | 79 | 47 | 32 | 8 | Implement a deterministic IntersectionObserver in Happy DOM | UX-gap signal: async; UX-gap signal: sync; UX-gap signal: parsing; UX-gap signal: deterministic |
| 16 | `helm-array-merge-strategies` | `go` | `helm/helm` | 82 | 57 | 25 | 12 | Add configurable array merge strategies to Helm value coalescing | UX-gap signal: warning; UX-gap signal: cli; UX-gap signal: config; UX-gap signal: coalescing |
| 17 | `fd-deterministic-multi-key-sorting` | `rust` | `sharkdp/fd` | 78 | 60 | 18 | 8 | Add deterministic multi-key sorting to fd | UX-gap signal: cli; UX-gap signal: batch; UX-gap signal: render; UX-gap signal: parsing |
| 18 | `cliffy-config-file-parsing` | `typescript` | `c4spar/cliffy` | 83 | 59 | 24 | 14 | Add config file parsing to Cliffy commands | UX-gap signal: cli; UX-gap signal: config; UX-gap signal: cache; UX-gap signal: sync |
| 19 | `query-persist-restored-query-state` | `typescript` | `TanStack/query` | 82 | 54 | 28 | 13 | Preserve restored query state in persisted snapshots | UX-gap signal: cache; UX-gap signal: deterministic; UX-gap signal: pagination; UX-gap signal: invalid |
| 20 | `updo-policy-alerting` | `go` | `Owloops/updo` | 76 | 60 | 16 | 8 | Add policy-based alerting for failures, latency, and SSL expiry | UX-gap signal: header; UX-gap signal: headers; UX-gap signal: response; UX-gap signal: cli |
| 21 | `scc-bounded-memory-spilling` | `go` | `boyter/scc.git` | 77 | 56 | 21 | 13 | Add bounded-memory spilling to SCC aggregation | UX-gap signal: request; UX-gap signal: cli; UX-gap signal: config; UX-gap signal: stream |
| 22 | `fastapi-implicit-head-options` | `python` | `fastapi/fastapi` | 77 | 52 | 25 | 16 | Add implicit HEAD and automatic OPTIONS responses to FastAPI routes | UX-gap signal: header; UX-gap signal: headers; UX-gap signal: response; UX-gap signal: api |
| 23 | `actionlint-action-pinning-lint` | `go` | `rhysd/actionlint` | 75 | 54 | 21 | 15 | Add action pinning linting for actions and reusable workflows | UX-gap signal: error message; UX-gap signal: cli; UX-gap signal: config; UX-gap signal: lint |
| 24 | `vulture-persistent-analysis-cache` | `python` | `jendrikseipp/vulture` | 71 | 41 | 30 | 12 | Add a persistent analysis cache to Vulture | UX-gap signal: warning; UX-gap signal: cli; UX-gap signal: cache; UX-gap signal: concurrent |
| 25 | `textual-richlog-follow-state` | `python` | `Textualize/textual` | 65 | 27 | 38 | 8 | Restore RichLog follow-state parity and expand reflow behavior | UX-gap signal: render; UX-gap signal: no longer; UX-gap signal: preserve; requirement wording: must x5 |
| 26 | `bandit-interprocedural-taint-checks` | `python` | `PyCQA/bandit.git` | 66 | 28 | 38 | 12 | Add interprocedural taint checks for Bandit injection sinks | UX-gap signal: request; UX-gap signal: taint; UX-gap signal: format; UX-gap signal: render |
| 27 | `sqlite-utils-safe-import-checkpoints` | `python` | `simonw/sqlite-utils` | 67 | 39 | 28 | 13 | Add safe import checkpoints and invariant validation | UX-gap signal: api; UX-gap signal: cli; UX-gap signal: format; UX-gap signal: schema |
| 28 | `testem-bail-on-test-failure` | `javascript` | `testem/testem` | 65 | 41 | 24 | 21 | Add bail-on-test-failure handling to Testem | UX-gap signal: error message; UX-gap signal: warning; UX-gap signal: cli; UX-gap signal: config |
| 29 | `yjs-map-conflict-detection` | `javascript` | `yjs/yjs` | 57 | 25 | 32 | 13 | Add deterministic map conflict detection to Y.Map writes | UX-gap signal: config; UX-gap signal: deterministic; UX-gap signal: policy; requirement wording: must x5 |
| 30 | `boa-hierarchical-evaluation-cancellation` | `rust` | `boa-dev/boa` | 40 | 22 | 18 | 8 | Add hierarchical evaluation cancellation to Boa | UX-gap signal: api; UX-gap signal: cancellation; requirement wording: must x23; requirement wording: return x6 |

## Recommended Raw Validation Command

Run candidate cases one at a time or in very small batches on a laptop:

```bash
harbor run --path src/harbor/deepswe-raw/tasks/<task_id> \
  --jobs-dir data/jobs \
  --job-name deepswe-raw-<task_id>-oracle-<date> \
  --n-concurrent 1 \
  --agent oracle \
  --yes
```
