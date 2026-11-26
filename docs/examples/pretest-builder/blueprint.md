# Test blueprint (pretest-builder, Stage 2)

The test was written in stages, following the `pretest-builder` skill:

1. **Specs.** Eight `spec-extractor` subagent runs, in parallel, one per area. Each wrote a cited spec to `../specs/`, with 8–13 "quiz-ready" facts:
   - cli
   - http-api
   - scheduler-runner
   - registry-storage
   - model-creation
   - chat-features
   - inference-engines
   - app-build-test
2. **Blueprint** (this file): an area × level grid. Quiz-ready facts that were too trivial were dropped, for example "457 MiB minimum memory" and "Levenshtein distance < 100". The test keeps what a contributor needs to know.
3. **Questions** in `test.md`, written only from the specs.
4. **Answer key** in `answer-key.md`. Each key citation was re-opened in the repository on 2026-11-26. One spec citation was wrong: spec model-creation said `server/create.go:50` for the ADAPTER error, but the error is at `:42`. That question was left out.

| Area | Recall | Understand | Apply/Trace | Reason | Total |
|---|---|---|---|---|---|
| CLI | 2 | 1 | | | 3 |
| HTTP API | 3 | 1 | 1 (Q7) | ½ (Q24) | 5.5 |
| Scheduler / runner | 1 | 3 | | ½ (Q23) | 4.5 |
| Inference engines | | 1 | | ½ (Q23) | 1.5 |
| Registry / storage | 1 | 2 | | | 3 |
| Model creation | 2 | | | | 2 |
| Chat features | | 2 | | | 2 |
| Build / contributing | 1 | | 1 (Q21) | ½ (Q24) | 2.5 |
| Cross-cutting trace | | | 1 (Q22) | | 1 |
| **Count** | 10 (42%) | 10 (42%) | 3 (12%) | 2 (8%) | 24 |

Areas that were used less, and why:
- `app/`: the desktop UI is peripheral to contributing to the server.
- mlxrunner internals: too deep for a newcomer test.
