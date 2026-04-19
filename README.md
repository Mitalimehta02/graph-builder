# 🗺️ Graph Builder

**Give any AI model instant project intelligence — offline, free, no API key ever.**

Graph Builder scans your codebase and produces a `graph_build/` folder with a compressed, AI-readable map of your entire project. Paste `context_prompt.md` at the start of any AI conversation and the model instantly knows your architecture, file roles, dependencies, symbols, and recent changes — without you re-explaining anything.

```bash
python cli.py ./my-project
# → Creates my-project/graph_build/context_prompt.md
# → Paste that file into Claude, GPT, Gemini, or any AI — done.
```

---

## Why This Exists

AI models have **context limits**. Every time you start a new conversation, you lose everything:

- Which file does what
- How modules depend on each other
- What you were working on
- Where a function lives

You end up re-pasting the same files over and over. Graph Builder solves this permanently. One scan, one folder, works with any AI, forever.

---

## Quick Start

### 1. Clone the tool

```bash
git clone https://github.com/your-username/graph-builder.git
cd graph-builder
```

### 2. (Optional but recommended) Install tree-sitter

```bash
pip install tree-sitter-languages
```

This gives you deep AST parsing for 15+ languages. The tool works without it (falls back to regex), but tree-sitter produces much richer results.

### 3. Run on your project

```bash
# Scan a project
python cli.py /path/to/your/project

# Scan the current directory
python cli.py .

# Custom output location
python cli.py . --out ./docs/ai-context

# Skip git history (slightly faster)
python cli.py . --no-git
```

### 4. Use the output

Open `graph_build/context_prompt.md` and paste it at the start of any AI conversation:

```
[paste the contents of context_prompt.md here]

Now help me add OAuth login to this project.
```

The AI now knows your full project without you uploading a single source file.

---

## What Gets Generated

```
your-project/
└── graph_build/
    ├── context_prompt.md    ⭐ Paste this to any AI (start here)
    ├── file_summaries.md       What every file does, in plain English
    ├── entry_points.md         Where the app starts + most-imported files
    ├── tech_stack.md           Languages, frameworks, file roles detected
    ├── project_map.json        Full dependency graph (machine-readable JSON)
    ├── symbol_index.json       Every function/class → which file it's in
    ├── diagram.mermaid         Visual dependency diagram (paste into Mermaid Live)
    ├── recent_changes.md       Git branch, recent commits, uncommitted files
    └── manifest.json           Metadata about this scan
```

### The Most Important File: `context_prompt.md`

This is a ~1500 token AI brief that contains:

- Project name, size, language breakdown
- Entry points (where the app starts)
- Core modules (most-imported files and what they do)
- A summary of every file — what it does, what it exports, what it imports
- Recent git activity — branch, last commits, files currently being edited
- Instructions to the AI on how to use this context

Any AI model reads this once and understands your project. No full source code needed.

---

## How It Works — The Algorithm

Most similar tools call an AI API to summarize each file. **We do not.** Here is why, and what we do instead.

### Why No API?

| API approach | Our approach |
|---|---|
| Requires API key | Zero keys required |
| Costs money per file | Free forever |
| Needs internet access | Fully offline |
| Your code leaves your machine | Privacy preserved |
| Rate limits slow large projects | Instant — 500 files in ~2 seconds |
| Summaries expire if API changes | Results are permanent |

### The 5-Layer Summarization Algorithm

Each file is analyzed through five stacked layers. Together they produce summaries equivalent to what an AI API would return — but deterministically, instantly, and offline.

---

#### Layer 1 — Symbol Inventory

The AST (Abstract Syntax Tree) parser extracts every symbol defined in the file:

- Functions and their parameter names
- Classes and methods
- Exported names
- Constants and variables

**Input:** `def process_user_payment(user_id: str, amount: float, currency: str):`
**Output:** Symbol `process_user_payment`, kind=`function`, params=`[user_id, amount, currency]`, exported=`True`

---

#### Layer 2 — Name Semantic Decoder

Function and variable names are information-dense. This layer decodes them using a verb lookup table of 200+ mappings:

```
process → "processes/executes logic"
fetch   → "retrieves data"
send    → "sends/dispatches data"
auth    → "handles authentication"
```

The verb is combined with the noun remainder of the name:

**Input:** `process_user_payment`
**Decoded as:** `"processes/executes logic (user payment)"`

**Input:** `fetchUserById`
**Decoded as:** `"retrieves data (user by id)"`

Parameter names add further context:

**Input:** `params = [user_id, amount, currency]`
**Decoded as:** `"accepts user_id, amount, currency"`

---

#### Layer 3 — Docstring and Comment Harvesting

If the developer wrote documentation, that is always the best source of truth. This layer extracts:

- Module-level docstrings (file header descriptions)
- Function and class docstrings
- Substantive inline comments (over 15 characters, not TODO or type hints)

When a docstring is found, it is used directly as the primary description and the other layers fill in supporting details.

---

#### Layer 4 — Call Graph Role Detection

A file's purpose is often revealed by *what it calls*, not what it defines. This layer scans all imports and function calls to detect roles:

| Detected signals | Assigned role |
|---|---|
| `db`, `query`, `orm`, `sqlalchemy`, `prisma` | `database` |
| `fetch`, `axios`, `requests`, `httpx` | `http_client` |
| `jwt`, `bcrypt`, `session`, `oauth` | `auth` |
| `router`, `app.get`, `express`, `fastapi` | `router` |
| `useState`, `render`, `component`, `jsx` | `ui_component` |
| `queue`, `celery`, `bull`, `kafka` | `queue_worker` |
| `test`, `assert`, `mock`, `jest`, `pytest` | `testing` |

A file that imports `sqlalchemy` and calls `db.query()` gets labeled `database` — even with zero comments.

---

#### Layer 5 — Structural Archetype Pattern

The file's path and name reveal its architectural role:

| Pattern | Archetype | Description added |
|---|---|---|
| `main.py`, `index.ts`, `app.go` | `entry_point` | "Entry point. Bootstraps and starts the program." |
| `test_*.py`, `*.spec.ts` | `test_file` | "Test file. Contains unit or integration tests." |
| `config.py`, `settings.json` | `config` | "Configuration. Defines settings and environment variables." |
| `model.py`, `schema.ts` | `model` | "Data model or schema definition." |
| `router.py`, `routes.ts` | `router` | "Defines routes or endpoint handlers." |
| `utils.py`, `helpers.js` | `utility` | "Utility module with reusable functions." |
| `middleware.ts` | `middleware` | "Intercepts requests/responses for cross-cutting concerns." |

---

#### Final Assembly

All five layers feed into a 2-4 sentence summary per file:

1. **Sentence 1:** Best available description (docstring → archetype → detected roles → filename hint)
2. **Sentence 2:** What it exposes (classes and key functions with decoded names)
3. **Sentence 3:** What it depends on (top external imports)
4. **Sentence 4:** Notable function detail (from docstring of the most important symbol)

**Example output for `auth/handler.py`:**

> Handles authentication and authorization for the API. Defines `JWTAuth` class and functions including `authenticate_user` (retrieves data: user), `issue_token` (generates/creates artifacts: token), `verify_token` (validates/checks data: token). Depends on: jwt, bcrypt, sqlalchemy. The `authenticate_user` function: "Validates credentials against the database and returns a signed JWT on success."

Zero API calls. Zero network. Runs on your machine.

---

### Language Support

| Method | Languages |
|---|---|
| **Tree-sitter** (install `tree-sitter-languages`) | Python, JavaScript, TypeScript, Go, Rust, Java, Kotlin, Ruby, C, C++, C#, PHP |
| **Regex fallback** (built-in, no install) | Python, JavaScript, TypeScript, Go, Rust |
| **Generic comment extraction** | Any other language |

---

### Dependency Graph

Beyond file summaries, Graph Builder builds a full dependency graph:

- **Nodes** = every source file
- **Edges** = import relationships (file A imports B → directed edge A→B)

From this graph it automatically detects:

- **Entry points** — files with no incoming imports that do have outgoing ones
- **Hub files** — most-imported files (your core utilities, models, shared modules)
- **Circular dependencies** — detected via depth-first search cycle finding
- **Orphan files** — files with no connections at all

Exported as `project_map.json` (JSON for tools) and `diagram.mermaid` (paste into [Mermaid Live](https://mermaid.live) for a visual graph).

---

## Project Structure

```
graph-builder/
│
├── cli.py                      Entry point — run this
│
├── scanner/
│   ├── file_walker.py          Walks the project directory tree
│   │                           Respects .gitignore, skips node_modules etc.
│   │                           Returns only parseable source files
│   │
│   ├── symbol_parser.py        Universal AST parser
│   │                           Uses tree-sitter if available, regex otherwise
│   │                           Extracts: symbols, imports, exports, docstrings
│   │                           Supports 12+ languages
│   │
│   └── git_reader.py           Git history extractor
│                               Branch, recent commits, uncommitted files
│                               Gracefully skips non-git projects
│
├── summarizer/
│   └── algorithmic.py          The 5-layer summary engine (core algorithm)
│                               Verb map, name decoder, role detector,
│                               archetype matcher, summary assembler
│
├── graph/
│   └── builder.py              Dependency graph construction
│                               Import resolution, cycle detection,
│                               hub/orphan detection, Mermaid export
│
├── output/
│   └── writer.py               Writes all graph_build/ output files
│                               Assembles context_prompt.md from all data
│
├── requirements.txt
├── .gitignore
├── LICENSE
└── README.md
```

---

## Using graph_build/ With Different AI Models

### With Claude
```
[paste context_prompt.md]

I am working on adding a new feature to this project. Which files are most relevant?
```

### With ChatGPT / GPT-4
```
I am going to give you a project map. Read it carefully before answering anything.

[paste context_prompt.md]

Now, help me debug the authentication flow.
```

### With Gemini, Copilot, or any other model
Same pattern — paste the context brief first, then ask your question.

### For very large projects
If `context_prompt.md` is too long for the model's context window, use smaller files selectively:

- `entry_points.md` — just the architecture skeleton (~200 tokens)
- `file_summaries.md` — share only the files relevant to your task
- `symbol_index.json` — for "where does function X live?" questions

---

## Re-running

Run the tool again anytime you make significant changes to your project. The scan is fast (typically under 5 seconds for most projects) and deterministic — unchanged files produce identical output, so you can diff runs to see what changed in your architecture.

---

## Contributing

The highest-impact areas for contribution are:

**`summarizer/algorithmic.py`**
- Add more entries to `VERB_MAP` for better name decoding
- Add more patterns to `FILE_ARCHETYPES` for more language/framework conventions
- Improve the `ROLE_SIGNALS` detection lists

**`scanner/symbol_parser.py`**
- Add regex parsers for Java, Ruby, PHP
- Improve parameter extraction for complex TypeScript generics

**`graph/builder.py`**
- Incremental scanning (skip unchanged files via content hash cache)
- Better cross-language import path resolution

Please open an issue before submitting large PRs. Test by running `python cli.py . --no-git` and verifying the tool works on itself before submitting.

---

## License

MIT — free to use, modify, and distribute in personal or commercial projects.
