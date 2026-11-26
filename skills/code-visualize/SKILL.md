---
name: code-visualize
description: Visualize a codebase's structure so you can learn how it works — package dependency graph, layered architecture diagram, key-type relationships, and a churn heatmap — as Mermaid diagrams and a self-contained interactive HTML page. Use when the user asks to visualize, diagram, map, or "draw" a repository, its packages, modules, dependencies, or architecture.
---

# code-visualize

Goes beyond a text spec: produce pictures that answer **"what depends on
what, what are the layers, and where is the action?"**

Scripts live next to this file in `scripts/` (Python 3.9+, stdlib only;
no language toolchain needed).

## Outputs (in `viz/`)

| File | What it shows | How |
|---|---|---|
| `deps.html` | Interactive, filterable package dependency graph (click a node to see imports/importers and files) | `scripts/dep_graph.py` |
| `deps.mmd` | Same graph, collapsed to top-level dirs, as Mermaid | `scripts/dep_graph.py --mermaid` |
| `layers.md` | Hand-curated layered architecture diagram (Mermaid flowchart) | you, from `deps.json` |
| `types.md` | Mermaid `classDiagram` of the 8–15 most central types | you, by reading code |
| `churn.html` | file × month commit heatmap | `scripts/churn_chart.py` |

## Procedure

1. **Generate the dependency graph:**
   ```bash
   python <skill>/scripts/dep_graph.py <repo> --out viz/
   ```
   Supports Go (parses `import` blocks + `go.mod` module path), Python
   (`import`/`from`), and JS/TS (`import ... from`, `require`). Writes
   `deps.json`, `deps.html`, `deps.mmd`. Test files are excluded by default.
2. **Read `deps.json`** and identify layers: packages with many importers and
   no internal imports are the foundation (types, utils); packages imported by
   nobody are entry points (cmd, main). Rank by fan-in/fan-out.
3. **Write `layers.md`**: a Mermaid `flowchart TB` with 3–6 subgraphs
   (e.g. *Entry → API/server → Orchestration → Engine → Foundation*). Each
   node is a package; each edge is a real import from `deps.json`. Add a
   one-line caption per layer with a citation to a representative file.
4. **Write `types.md`**: grep the central packages for the most-referenced
   types (`grep -rhoE '\b<pkg>\.[A-Z]\w+' | sort | uniq -c | sort -rn`), open
   their definitions, and draw a `classDiagram` with key fields and the
   relationships (has-a / implements). Cite each type's definition line.
5. **Churn (optional):**
   `python <skill>/scripts/churn_chart.py <repo> [subpath] --since 2024-01-01 --out viz/churn.html`
6. **Check the pictures tell the truth:** spot-check 5 edges against real
   import statements; diagrams with >40 nodes should be split or collapsed.

## Reading tips to include in the output
Tell the reader where to click first and what pattern to notice (e.g. "every
request handler funnels through `server` → `llm`; `ml` is never imported by
`server` directly").
