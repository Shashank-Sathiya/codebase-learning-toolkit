# Pre-test answers

_Taken on: 2026-11-26, submitted by the student in chat._

1. B
2. B
3. A
4. B
5. A
6. A
7. Send a `POST` request to `/api/generate` or `/api/chat` with `"keep_alive": 0` (and an empty prompt or messages list) for that model.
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
20. C (guess)
21. Run `go test ./...` for unit tests; integration tests require running with `-tags=integration` against a live Ollama server (or downloading test models). (guess)
22. b, d, a, e, c
23. First, process isolation prevents a C/C++ segfault or out-of-memory crash inside the inference engine (`llama.cpp` or MLX) from taking down the entire Go HTTP server and its active connections. Second, separate child processes make it straightforward to tear down a model and guarantee full reclamation of GPU VRAM and OS memory when unloading or switching models.
24. You would need to update the `ShowResponse` struct in `api/types.go` (so the JSON field is serialized and exposed to clients) and the `ShowHandler` logic in `server/routes.go` (to populate the field). You also need to maintain backwards compatibility with existing JSON fields so older clients and SDKs do not break.
25. C
26. D (guess)
27. A
28. A (guess)
29. D (guess)
30. C
31. A (guess)
32. C (guess)
