# Usage Guide

This guide explains how to use Graph Builder on your own project and how to get the most value from the output.

---

## Step 1 — Run the scan

```bash
# Basic — scan a project, output goes into project/graph_build/
python cli.py /path/to/your-project

# Current directory
python cli.py .

# Custom output path (useful if you want to commit the output elsewhere)
python cli.py /path/to/project --out /path/to/project/docs/ai-context

# Skip git (slightly faster, use if project has no git or you don't need history)
python cli.py . --no-git
```

The scan takes 1–10 seconds for most projects. You will see a progress bar and a summary of what was found.

---

## Step 2 — Understand the output

After the scan, you will have a `graph_build/` folder. Here is what each file is for:

### `context_prompt.md` — Start here
The single most useful file. It is a ~1500 token AI brief containing everything a model needs to orient itself. Paste this at the start of any AI conversation.

### `file_summaries.md` — Per-file detail
One section per file. Each section shows:
- The file's language and detected roles
- A 2-4 sentence description of what the file does
- Key symbols (functions, classes) it defines
- What it imports

Use this when you need the AI to understand a specific part of the codebase.

### `entry_points.md` — Architecture skeleton
Lists all entry points (where the app starts) and hub files (most-imported modules). Useful for quickly explaining the project's top-level structure.

### `tech_stack.md` — Detected technologies
Languages, frameworks, and libraries detected from imports. Also shows a breakdown of file roles (how many files are routers vs models vs utilities etc.)

### `project_map.json` — Machine-readable graph
The full dependency graph as JSON. Nodes are files, edges are import relationships. Useful if you want to build tooling on top of graph data or visualize it in your own way.

### `symbol_index.json` — Symbol lookup table
Maps every function and class name to the file it lives in. Use this to quickly answer "where does X live?" without searching the entire codebase.

### `diagram.mermaid` — Visual graph
Paste the contents into [Mermaid Live](https://mermaid.live) to see a visual dependency diagram of your project. Hub files and entry points are shown with distinct shapes.

### `recent_changes.md` — Git context
Current branch, last 8 commits with files changed, and any uncommitted files. Useful for giving an AI context about what you are actively working on.

---

## Step 3 — Use with an AI model

### The standard workflow

1. Paste `context_prompt.md` at the start of the conversation
2. Ask your question
3. If the AI needs to see specific file contents, paste only those files

This gives the AI the context of your whole project while using minimal tokens.

### Example prompts that work well after pasting context

```
I need to add a password reset flow. Based on the project structure,
which files should I create or modify?
```

```
There is a bug where users are not being authenticated correctly.
Looking at the file summaries, what are the most likely files involved?
```

```
I want to refactor the data fetching layer. Which files currently
handle that responsibility and what do they depend on?
```

```
I have never seen this codebase before. Can you give me a tour of
the most important files and how they connect?
```

### Using selective files for large projects

If your project is large and `context_prompt.md` is too long, share files selectively:

```
# Give just the skeleton
[paste entry_points.md]

# Give detail only on relevant areas
[paste specific sections of file_summaries.md]

# Let the AI look up symbols
[paste symbol_index.json]
```

---

## Step 4 — Re-running after changes

Run the scan again after significant code changes. It is fast enough to run often.

```bash
# Same command as before — it overwrites graph_build/ in place
python cli.py .
```

The output is deterministic. Unchanged files produce identical summaries. You can `git diff` the `graph_build/` folder to see what changed in your project's architecture between runs.

---

## Tips

**Commit `graph_build/` to your repo** — This is useful for teams. Anyone cloning the repo can immediately share the context brief with an AI and start contributing without needing to scan themselves.

**Add a scan to your dev workflow** — Run the scan when you finish a feature branch. The updated `context_prompt.md` will reflect the new state of the project for the next conversation.

**Use `symbol_index.json` for debugging** — When an AI tells you "look at the `processPayment` function", open `symbol_index.json` and search for `processPayment` to instantly find which file it is in.

**Use `diagram.mermaid` for onboarding** — When a new developer joins your project, the Mermaid diagram is often faster to understand than any written documentation.

---

## Troubleshooting

**"No supported files found"** — Check that you are pointing to the right directory. The tool skips `node_modules`, `dist`, `build`, `.git`, and virtual environments by default.

**Summaries seem generic** — This usually means the files have no docstrings or comments. Adding even a one-line docstring to each file dramatically improves summary quality. The tool always uses developer-written documentation first when it is available.

**Missing imports in the graph** — The import resolver works best for relative imports (`.utils`, `./helpers`) and common absolute layouts. Very unusual monorepo structures or path alias setups (like TypeScript `paths`) may not resolve correctly. The graph will still show all files as nodes — it just may be missing some edges.

**Tree-sitter not working** — Run `pip install tree-sitter-languages` and try again. If that fails, the regex fallback is used automatically. You will still get good results — tree-sitter just adds deeper parameter extraction and handles complex syntax better.
