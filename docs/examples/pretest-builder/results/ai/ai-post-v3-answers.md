# AI post-test, test v3
_Test-taker: a fresh Claude Haiku 5.5 subagent, different from the pre-test agent. It read only the tool outputs: examples/code-to-spec/SPEC.md, examples/guided-tour/tour.json, examples/path-trace/ollama-run/trace.md and viz/deps.mmd. It did not read source code, specs or the answer key. Date: 2026-11-26._

1. B
2. B
3. A
4. B
5. A
6. A
7. Send a generate or chat request with keep_alive set to 0 and no prompt or messages, so the model unloads at once.
8. A
9. A
10. B
11. A
12. B
13. B
14. D
15. C
16. B
17. A
18. A
19. D
20. C
21. Run `go test ./...` from the repo root. Integration tests run with `go test -tags=integration,fast -v -count 1 ./integration/`, and the Ollama server must already be running (ollama serve).
22. b, d, a, e, c
23. A child process isolates crashes and memory: if llama-server or the MLX runner crashes, the main server survives. Killing the child also fully frees GPU/VRAM on unload, and each engine (llama.cpp vs MLX) can run with its own dependencies and config on its own port.
24. (1) api/types.go, the wire type (add the field with a json tag and an omitempty/pointer choice), since the Go client, CLI and OpenAI layer all share it. (2) server/routes.go ShowHandler, which builds the response. Also docs/api.md should be updated to match, and CONTRIBUTING.md's rules apply (commit title as package: description, and tests that check behavior).
25. C
26. B (guess)
27. D
28. A
29. D
30. C
31. A (guess)
32. C (guess)

Most useful material (self-report): SPEC.md, because its route table, env-var table, and scheduler and storage notes directly answered about 12 of the questions, and it is the most complete single reference.
