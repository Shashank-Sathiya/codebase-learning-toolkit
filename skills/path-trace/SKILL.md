---
name: path-trace
description: Given a question about how code behaves at runtime ("what happens when I run `ollama run llama3`", "how does a request reach the model"), produce a step-by-step execution path trace with file:line for every hop, saved as JSON plus a Mermaid sequence diagram that can be examined or visualized. Use for "trace", "walk me through the call path", "what calls what", or "follow this request".
---

# path-trace

Output two artifacts in `traces/<slug>/`:

- `trace.json` — machine-readable hops (schema below)
- `trace.md` — numbered walkthrough + Mermaid `sequenceDiagram`

## trace.json schema

```json
{
  "question": "What happens when a client POSTs /api/chat?",
  "commit": "b207a5a3",
  "entry": "server/routes.go:1650",
  "hops": [
    {
      "id": 1,
      "actor": "server",                 // package / process / component
      "function": "(*Server).ChatHandler",
      "location": "server/routes.go:1650-1702",
      "action": "Decodes api.ChatRequest, validates model name",
      "data": "api.ChatRequest",         // what flows along this hop
      "next": [2],                       // ids; >1 for branches
      "branch": null,                    // condition if conditional
      "process_boundary": false          // true for HTTP/RPC/subprocess hops
    }
  ],
  "notes": ["Streaming responses are written by ..."],
  "unresolved": ["Interface X has 3 implementations; followed Y because ..."]
}
```

## Procedure

1. **Find the entry point** for the question: CLI command handler, HTTP route,
   exported API, event handler. Cite it.
2. **Follow the happy path** call by call. At each hop open the callee and
   record: function, file:line range, what it does to the data, what it
   calls next. Typical depth: 8–20 hops.
3. **Mark boundaries**: goroutines, HTTP calls to another process, subprocess
   launches, channels, cgo/FFI. Set `process_boundary: true` and name both
   sides (e.g. "HTTP POST to runner subprocess /completion").
4. **Interfaces / dynamic dispatch**: list the implementations
   (Grep `func (.*) MethodName(`), pick the one that applies to the question,
   and record the choice in `unresolved`.
5. **Branches**: record important conditionals (error paths, feature flags)
   in `branch` but don't expand every error return.
6. **Render** `trace.md`:
   - numbered list `N. actor · function — action (file:line)`
   - a `sequenceDiagram` with one participant per actor; process boundaries
     drawn as `->>` with the protocol on the arrow.
7. **Verify**: re-open every 3rd hop location and confirm the line range.

Optional: `python <toolkit>/skills/code-visualize/scripts/trace_to_html.py
traces/<slug>/trace.json` renders an interactive clickable trace page.
