---
name: guided-tour
description: Build an interactive guided tour of a codebase — an ordered sequence of stops, each showing a real code excerpt with a narrated explanation, a "check yourself" question, and links to related stops — rendered as a single self-contained HTML page. Use when the user wants a tour, walkthrough, onboarding path, or "show me around" for a repository.
---

# guided-tour

A tour is a **story**: it follows the thing the project does, from the
outside in, so each stop builds on the last.

## Output
- `tour/tour.json` — the content (schema below)
- `tour/tour.html` — built with
  `python <skill>/build_tour.py tour/tour.json --repo <repo> --out tour/tour.html`
  The builder pulls the cited lines from the repo, so excerpts are always real.

## tour.json schema

```json
{
  "title": "Ollama in 12 stops",
  "repo": "ollama/ollama",
  "commit": "b207a5a3",
  "audience": "new contributor who knows Go basics",
  "chapters": [
    {
      "title": "1. Front door: the CLI",
      "stops": [
        {
          "id": "cli-root",
          "title": "Where commands are registered",
          "file": "cmd/cmd.go",
          "lines": [1500, 1540],
          "narration": "Markdown, 60–150 words: what to notice in these lines and why it matters.",
          "look_for": ["the RunE field", "how flags are bound"],
          "check": {"q": "Which function runs for `ollama run`?", "a": "RunHandler", "explain": "…"},
          "next_hint": "The CLI is only a client — next we follow its HTTP call."
        }
      ]
    }
  ]
}
```

## Procedure

1. **Pick the storyline.** Use the project's core use case (e.g. "a user runs
   a model and gets a reply"). If a `SPEC.md` or path trace exists, reuse it.
2. **Draft 4–6 chapters, 8–16 stops total.** Order: entry point → public
   interface → orchestration → core engine → data formats → extension points
   / tests. One stop = one idea, 10–40 lines of code.
3. **For each stop open the file and choose exact line numbers.** Never
   guess. Excerpts should start at a declaration or meaningful line.
4. **Narrate** what the reader should notice, linking back to earlier stops
   ("this is the `ChatRequest` we saw decoded in stop 4").
5. **Add a check question** per stop with a short answer + explanation; these
   double as a self-quiz.
6. **Build** the HTML and open it. Verify every excerpt renders non-empty and
   starts where the narration expects (the builder warns on empty ranges).

The page supports ←/→ keys, a chapter sidebar, reveal-answer buttons and
progress saved in `localStorage`.
