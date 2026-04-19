# Contributing to Graph Builder

Thanks for your interest in contributing. This document explains how the project is structured and where to contribute effectively.

---

## Getting Started

```bash
# Fork the repo on GitHub, then clone your fork
git clone https://github.com/YOUR-USERNAME/graph-builder.git
cd graph-builder

# Optional: Install tree-sitter for richer parsing
pip install tree-sitter-languages

# Run the tool on itself to verify everything works
python cli.py . --no-git
```

If `graph_build/context_prompt.md` is generated and non-empty, your setup is working.

---

## Where to Contribute

### Most impactful: `summarizer/algorithmic.py`

This is the core algorithm. The biggest wins come from:

**Expanding `VERB_MAP`** — Add new verb → phrase mappings. These are the engine of the name decoder. Each verb you add improves summaries for every function whose name starts with that word, across all languages.

```python
# Example: adding a new verb cluster
("cache", "memoize", "buffer", "throttle", "debounce"): "caches/throttles data",
```

**Expanding `ROLE_SIGNALS`** — Add more strings that signal a file's role. These are matched against imports and symbol names.

```python
# Example: adding more signals to an existing role
"auth": [...existing..., "supabase", "clerk", "auth0", "firebase"],
```

**Adding `FILE_ARCHETYPES`** — Add patterns for more framework-specific file naming conventions (e.g., Next.js `page.tsx`, Django `views.py`).

---

### `scanner/symbol_parser.py`

Add regex-fallback parsers for languages not yet covered. Each parser follows the same pattern:

```python
def _regex_java(source: str) -> FileAnalysis:
    fa = FileAnalysis(filepath=Path(""), language="java")
    for i, line in enumerate(source.splitlines(), 1):
        # Extract imports
        m = re.match(r'^import\s+([\w.]+);', line)
        if m:
            fa.imports.append(ImportedModule(module=m.group(1)))
        # Extract methods
        m = re.match(r'.*\s+(public|private|protected).*\s+(\w+)\s*\(([^)]*)\)', line)
        if m:
            fa.symbols.append(Symbol(name=m.group(2), kind="function", line=i))
    return fa
```

Then add it to the `_dispatch()` function at the bottom of the file.

---

### `graph/builder.py`

The most useful addition here is **incremental scanning** — caching file hashes so unchanged files skip re-analysis on re-runs. The structure would be:

1. On each run, save a `graph_build/.cache.json` with `{filepath: (mtime, content_hash, summary)}`
2. On re-run, skip files where mtime and hash match
3. Only re-analyze changed files

This would make re-runs near-instant on large projects.

---

## Code Style

- Follow existing patterns in each file — no external formatter required
- Keep functions focused and short (under 50 lines where possible)
- Add a one-line docstring to new public functions
- No external dependencies beyond `tree-sitter-languages` (optional) and Python stdlib

---

## Submitting a PR

1. Fork the repo and create a branch: `git checkout -b improve-verb-map`
2. Make your changes
3. Run `python cli.py . --no-git` — the tool should work on itself
4. Commit with a clear message: `git commit -m "Add 15 new verb mappings for async/queue patterns"`
5. Open a PR describing what you changed and why

For large changes (new modules, architectural changes), please open an issue first to discuss.
