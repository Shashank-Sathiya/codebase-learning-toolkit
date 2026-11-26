---
name: pretest-builder
description: Write a knowledge test about a codebase in stages — first translate the code into per-area specification files, then write questions only from those specs, with a separate answer key that cites file:line — so a learner can take it before and after exploring the repo and measure what they learned. Use when the user asks for a pre-test, post-test, quiz, or assessment about a codebase.
---

# pretest-builder

The test must be **grounded** (every answer traceable to code) and
**fair to a newcomer** (answerable after studying the repo, not trivia).
Building it in stages keeps good data in context: the questions are written
from compact spec files, not from scattered grep output.

## Stage 1 — specs (delegate)
Pick 6–10 areas that together cover the project (e.g. CLI, HTTP API, model
format, scheduler, runner, inference engine, build). For each area launch the
`spec-extractor` subagent (in parallel) with the area's paths. Each returns
`specs/<area>.md` with cited facts. Read them all.

## Stage 2 — blueprint
Write `test/blueprint.md`: a table of areas × cognitive level, aiming for
~20–25 questions:

| Level | Share | Example stem |
|---|---|---|
| Recall (where/what) | 30% | "Which directory holds the HTTP route handlers?" |
| Understand (how) | 40% | "What happens to a request when the model isn't loaded?" |
| Apply/trace | 20% | "Order these steps of `ollama run`…" |
| Reason (why/trade-off) | 10% | "Why does the server spawn a separate runner process?" |

## Stage 3 — questions
Write `test/test.md` (questions only, no answers, no hints in stems):
- Mostly multiple choice (4 options, plausible distractors drawn from real
  names in the repo), plus 3–5 short-answer and 1 ordering question.
- Number questions; tag each with area and level in an HTML comment
  `<!-- area: scheduler, level: understand -->` so scoring can be broken down.
- No question may depend on a single obscure line; each should reflect
  something a contributor would need to know.

## Stage 4 — answer key
Write `test/answer-key.md` separately: correct answer, 1–2 sentence
explanation, and **citation file:line** for each. Re-open every citation to
verify. Spec citations marked `~`/`approx` are leads, not evidence. Never copy
one into the key without opening the file (in testing, about 1 in 25 was off). Include a scoring rubric for short answers (full/half/zero credit).

## Stage 4b: pilot
Give the test to a fresh AI subagent that may read only `test.md`. If it
scores more than 80% from prior knowledge alone, add harder repo-specific
items. Check the distribution of correct letters. Shuffle options with a
fixed seed so the key isn't guessable (in testing, v1 had no 'A' answers at all).
Score runs with `score_test.py`.

## Stage 5 — administer & score
- Give the learner **only `test/test.md`**. Do not show the key or specs, and
  do not discuss the code with them until they submit pre-test answers.
- Learner writes answers in `test/results/pre-answers.md` (later
  `post-answers.md`).
- Score with the key → `test/results/pre-score.md`: per-question
  correct/incorrect, totals by area and level. After the post-test, produce
  `test/results/comparison.md` with a pre vs post table and which areas
  improved.

Keep the same test for pre and post so the comparison is valid; don't
reveal which questions were missed until after the post-test if the learner
wants a clean measurement.
