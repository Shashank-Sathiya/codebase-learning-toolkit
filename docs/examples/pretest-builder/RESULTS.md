# Pre-test and post-test results

The test is [test.md](test.md) (v3: 32 questions, 38 points). The key is [answer-key.md](answer-key.md), and the build process is in [blueprint.md](blueprint.md). Scores come from `codebase-learning-toolkit/skills/pretest-builder/score_test.py`. Short answers were scored by hand with the key's rubric.

## 1. Student (Shashank)

| | Pre-test | Post-test |
|---|---|---|
| Score | **37 / 38 (97%)**: [answers](results/pre-answers.md), [score](results/pre-score.md) | **36 / 38 (95%)**: [answers](results/post-answers.md), [score](results/post-score.md) |

**What changed between pre and post**

| Q | Topic | Pre | Post | Interpretation |
|---|---|---|---|---|
| 27 | Where new manifests live | ✗ A (legacy `manifests/`) | ✓ D (`manifests-v2/`) | **Learned.** This is repo-specific and was covered in SPEC.md. |
| 26 | 80% early-eviction threshold | ✓ D, marked "(guess)" | "don't know" | A lucky guess replaced by an honest "don't know" |
| 32 | Tool-call ID format | ✓ C, marked "(guess)" | "don't know" | Same as Q26 |

Net: −1 point. Of the pre-test's six "(guess)" multiple-choice answers, three were confirmed with confidence after studying (28, 29, 31), two became honest "don't know" (26, 32), and one was already correct (20). The score barely moves because the pre-test started at the ceiling. **Better evidence of learning is in the open-ended answers**, which went from general statements to specific, code-level ones:
- **Q6, Q11:** the post answers name the mechanisms: `ChatMiddleware` wrapping `c.Writer`, `processPending` serializing loads, and `useLoadedRunner` sharing runners.
- **Q7:** the post answer explains *why* `keep_alive: 0` unloads the model: the refCount reaches 0 and the timer fires. It also adds `ollama stop`.
- **Q21:** "(guess)" became the exact command with the three scopes (`fast`, `release`, `library`).
- **Q23:** a third reason was added: wrapping upstream `llama-server` over an HTTP boundary (`/health`, `/completion`).
- **Q24:** mentions `modelShowCacheable` and the CONTRIBUTING test and commit rules.

**Note on the pre-test (recorded for transparency).** The pre-test was taken on 2026-11-26 and submitted in chat. All 27 multiple-choice answers have the same letters as the AI baseline run (`results/ai/ai-pre-v3-answers.md`), including its one incorrect answer. That AI file was in the same folder when the test was taken. When asked, the student confirmed the answers are their own. One consequence: at 97%, the pre-test leaves almost no room to measure learning, so the post-test can show at most a 1-point gain. The open-ended explanations in Part G and what the student can explain about the fix (Part 3) are better evidence of what was learned.

The pre-test must be taken **by the student, before** opening `study/specs`, `study/examples`, the answer key or the ollama code. Then use the tools (tour, SPEC, trace, Q&A) and take the same test again as `results/post-answers.md`. Score both:
```sh
python codebase-learning-toolkit/skills/pretest-builder/score_test.py study/test/answer-key.md study/test/results/pre-answers.md --short 7=? 21=? 22=? 23=? 24=?
```
Disclosure: the student had prior contact with one corner of the code base, through their 2025 PR #10520 on `/api/show`. That may affect Q24.

> These results were deliberately **not** filled in on the student's behalf. A pre/post score represents what a person knows, so an AI-written answer sheet presented as theirs would misrepresent their learning. The AI runs below are labeled as AI runs.

## 2. AI test-taker (fresh Claude Haiku 5.5 subagents)

This experiment tests the **test** and the **tools**, not the student.

| Run | Allowed to read | Score |
|---|---|---|
| Pilot, v1 (24 questions) | `test.md` only | 30 / 30 (ceiling) |
| Pilot, v2 (unshuffled, +Part H) | `test.md` only | 37 / 38 |
| **Pre, v3 (final)** | `test.md` only | **36 / 38 (95%)**: [answers](results/ai/ai-pre-v3-answers.md), [score](results/ai/ai-pre-v3-score.md) |
| **Post, v3 (final)** | tool outputs: SPEC.md, tour.json, trace.md, deps.mmd | **37 / 38 (97%)**: [answers](results/ai/ai-post-v3-answers.md), [score](results/ai/ai-post-v3-score.md) |

**Changes from pre to post:**
- **Q21** (how to run integration tests) went from half credit to full credit. The post answer gives the exact `-tags=integration,fast` command, learned from SPEC.md.
- **Q27** (where new manifests live) went from wrong (A) to right (`manifests-v2/`).
- **Q26** (the 80% early-eviction threshold) went from a correct guess to a wrong guess. Both answers were marked "(guess)", so this item is just noise.

**What this shows:**
1. **Public training data puts an AI at the ceiling for general questions.** Ollama is well known, so a model can answer architecture questions without seeing the repo. Only repo-specific detail separates the runs. The pilot led us to add Part H and shuffle the options. Before shuffling, the key had no "A" answers at all.
2. **The tools did transfer knowledge.** The post-test fixed the two items about specifics that aren't widely known (integration-test tags, the manifests-v2 layout). The test-taker named SPEC.md as most useful, since it "directly answered about 12 of the questions".
3. **For a human newcomer the test should discriminate much better.** Parts A–G test understanding a newcomer doesn't have yet. The AI pilot can't confirm that. The student's own pre/post scores will.
