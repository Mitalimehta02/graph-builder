"""
5-Layer Algorithmic Summarizer
===============================
Produces human-quality file summaries without any AI API.

Layer 1 — Symbol Inventory      : What exists (functions, classes, exports)
Layer 2 — Name Semantics         : What names *mean* via NLP heuristics
Layer 3 — Docstring Harvesting   : Developer-written descriptions
Layer 4 — Call Graph Role         : What this file orchestrates
Layer 5 — Structural Role Pattern : File-level archetype detection
"""

import re
from pathlib import Path
from typing import List, Optional
from dataclasses import dataclass

from scanner.symbol_parser import FileAnalysis, Symbol


# ──────────────────────────────────────────────────────────────────────────────
# Layer 2: Name Semantic Decoder
# ──────────────────────────────────────────────────────────────────────────────

# Verb clusters → action phrases
VERB_MAP = {
    # Data access
    ("get", "fetch", "load", "read", "retrieve", "find", "lookup", "query", "select"):
        "retrieves data",
    ("set", "save", "write", "store", "persist", "insert", "put", "upsert"):
        "saves/stores data",
    ("delete", "remove", "drop", "purge", "clear", "destroy"):
        "deletes data",
    ("update", "edit", "modify", "patch", "change", "alter"):
        "updates data",
    # Processing
    ("process", "handle", "execute", "run", "perform", "apply", "compute", "calculate"):
        "processes/executes logic",
    ("parse", "decode", "deserialize", "extract", "scrape", "tokenize"):
        "parses/extracts data",
    ("format", "encode", "serialize", "render", "transform", "convert", "map"):
        "transforms/formats data",
    ("validate", "check", "verify", "assert", "ensure", "test"):
        "validates/checks data",
    # Auth/security
    ("auth", "authenticate", "authorize", "login", "logout", "signup", "register"):
        "handles authentication",
    ("encrypt", "decrypt", "hash", "sign", "token"):
        "handles security/encryption",
    # Networking
    ("send", "post", "request", "call", "ping", "notify", "emit", "publish", "dispatch"):
        "sends/dispatches data",
    ("receive", "subscribe", "listen", "consume", "poll", "webhook"):
        "receives/listens for events",
    # UI
    ("render", "display", "show", "draw", "paint", "mount"):
        "renders UI",
    ("click", "submit", "toggle", "open", "close", "expand", "collapse"):
        "handles UI interaction",
    # Lifecycle
    ("init", "initialize", "setup", "bootstrap", "start", "boot", "create", "build"):
        "initializes/sets up",
    ("cleanup", "teardown", "shutdown", "stop", "destroy", "reset", "close"):
        "cleans up/tears down",
    # Utilities
    ("log", "trace", "debug", "warn", "error", "report"):
        "logs/reports",
    ("sort", "filter", "group", "paginate", "slice", "chunk"):
        "sorts/filters collections",
    ("merge", "combine", "join", "concat", "aggregate", "collect"):
        "merges/combines data",
    ("generate", "produce", "create", "make", "build", "construct"):
        "generates/creates artifacts",
}

# Flatten the verb map for fast lookup
_VERB_LOOKUP: dict[str, str] = {}
for verbs, phrase in VERB_MAP.items():
    for v in verbs:
        _VERB_LOOKUP[v] = phrase


def split_name(name: str) -> List[str]:
    """Split camelCase, snake_case, PascalCase into words."""
    # Handle acronyms and camelCase
    s = re.sub(r'([A-Z]+)([A-Z][a-z])', r'\1_\2', name)
    s = re.sub(r'([a-z\d])([A-Z])', r'\1_\2', s)
    return [w.lower() for w in s.split("_") if w]


def describe_name(name: str) -> Optional[str]:
    """Convert a function/class name into a plain-English action phrase."""
    words = split_name(name)
    if not words:
        return None

    verb = words[0]
    noun_phrase = " ".join(words[1:]) if len(words) > 1 else ""

    action = _VERB_LOOKUP.get(verb)
    if action and noun_phrase:
        return f"{action} ({noun_phrase.replace('_', ' ')})"
    elif action:
        return action
    elif noun_phrase:
        return f"works with {noun_phrase}"
    return None


def describe_params(params: List[str]) -> Optional[str]:
    """Produce a brief description of what params suggest the function does."""
    if not params:
        return None
    interesting = [p for p in params if p not in ("self", "cls", "kwargs", "args", "*", "**")]
    if not interesting:
        return None
    if len(interesting) <= 3:
        return "accepts " + ", ".join(interesting)
    return f"accepts {len(interesting)} parameters including {', '.join(interesting[:2])}"


# ──────────────────────────────────────────────────────────────────────────────
# Layer 4: Call Graph Role Analyzer
# ──────────────────────────────────────────────────────────────────────────────

# If a file imports/calls these, it's doing specific things
ROLE_SIGNALS = {
    "database": ["db", "database", "query", "cursor", "transaction", "orm",
                 "model", "schema", "migrate", "sqlite", "postgres", "mysql",
                 "mongo", "redis", "prisma", "sequelize", "sqlalchemy", "diesel"],
    "http_client": ["fetch", "axios", "requests", "httpx", "got", "urllib",
                    "aiohttp", "superagent", "curl"],
    "auth": ["jwt", "oauth", "session", "cookie", "passport", "bcrypt",
             "argon", "auth", "token", "permission", "role", "acl"],
    "router": ["router", "route", "endpoint", "app.get", "app.post", "app.put",
               "fastapi", "flask", "express", "django", "hono", "gin", "actix"],
    "ui_component": ["render", "component", "useState", "useEffect", "props",
                     "jsx", "html", "template", "vue", "svelte", "react"],
    "config": ["config", "settings", "env", "dotenv", "environment",
               "constants", "defaults", "options"],
    "testing": ["test", "spec", "assert", "mock", "fixture", "jest",
                "pytest", "describe", "it(", "expect"],
    "queue_worker": ["queue", "worker", "job", "task", "celery", "bull",
                     "kafka", "rabbitmq", "sqs", "pubsub"],
    "file_io": ["open(", "read_file", "write_file", "fs.", "readFile",
                "writeFile", "os.path", "shutil", "pathlib"],
    "cli": ["argparse", "click", "typer", "sys.argv", "commander",
            "yargs", "clap", "cobra"],
}

ROLE_DESCRIPTIONS = {
    "database": "interacts with the database (queries, models, or migrations)",
    "http_client": "makes HTTP requests to external services",
    "auth": "handles authentication or authorization",
    "router": "defines routes or API endpoints",
    "ui_component": "renders UI components",
    "config": "manages application configuration or environment variables",
    "testing": "contains tests",
    "queue_worker": "manages background jobs or message queues",
    "file_io": "reads or writes files to disk",
    "cli": "provides a command-line interface",
}


def detect_roles(fa: FileAnalysis) -> List[str]:
    """Detect what roles a file plays based on imports and symbol names."""
    # Build a single searchable string of all identifiers
    searchable = " ".join([
        fa.language,
        " ".join(imp.module for imp in fa.imports),
        " ".join(imp.module.split(".")[-1] for imp in fa.imports),
        " ".join(s.name for s in fa.symbols),
        " ".join(call for s in fa.symbols for call in s.calls),
        fa.filepath.name,
        fa.filepath.stem,
    ]).lower()

    detected = []
    for role, signals in ROLE_SIGNALS.items():
        if any(sig in searchable for sig in signals):
            detected.append(role)

    return detected


# ──────────────────────────────────────────────────────────────────────────────
# Layer 5: Structural Role Pattern Detector
# ──────────────────────────────────────────────────────────────────────────────

FILE_ARCHETYPES = [
    # (pattern_match_on_filepath_or_name, archetype_label, description_template)
    (r'(main|index|app|server|entry)\.(py|js|ts|go|rs)$',
     "entry_point",
     "Entry point of the application. Bootstraps and starts the program."),
    (r'(test_|_test|\.test\.|\.spec\.).*\.(py|js|ts)$',
     "test_file",
     "Test file. Contains unit or integration tests."),
    (r'(config|settings|constants|env|options)\.(py|js|ts|json|yaml|toml)$',
     "config",
     "Configuration file. Defines settings, constants, or environment variables."),
    (r'(model|schema|entity|dto)\.(py|js|ts|go)$',
     "model",
     "Data model or schema definition."),
    (r'(router|routes?|endpoint|controller|handler)\.(py|js|ts|go)$',
     "router",
     "Defines routes or endpoint handlers."),
    (r'(util|utils|helper|helpers|common|shared|lib)\.(py|js|ts|go)$',
     "utility",
     "Utility/helper module with reusable functions."),
    (r'(middleware)\.(py|js|ts|go)$',
     "middleware",
     "Middleware — intercepts requests/responses for cross-cutting concerns."),
    (r'(migration|migrate)\.(py|js|ts|go|sql)$',
     "migration",
     "Database migration file."),
    (r'\.(md|rst|txt)$',
     "documentation",
     "Documentation file."),
    (r'\.(json|yaml|yml|toml)$',
     "config_data",
     "Configuration or data file."),
]


def detect_archetype(fa: FileAnalysis) -> Optional[tuple[str, str]]:
    """Return (archetype_label, description) or None."""
    path_str = str(fa.filepath).replace("\\", "/").lower()
    filename = fa.filepath.name.lower()

    for pattern, label, desc in FILE_ARCHETYPES:
        if re.search(pattern, filename) or re.search(pattern, path_str):
            return label, desc
    return None


# ──────────────────────────────────────────────────────────────────────────────
# Final summary assembler
# ──────────────────────────────────────────────────────────────────────────────

@dataclass
class FileSummary:
    filepath: Path
    language: str
    archetype: Optional[str]
    roles: List[str]
    summary: str                # 2-4 sentence natural language summary
    key_symbols: List[str]      # Most important function/class names
    imports_from: List[str]     # Key modules this file depends on
    exports: List[str]          # What this file exposes


def summarize_file(fa: FileAnalysis) -> FileSummary:
    """
    Run all 5 layers and produce a FileSummary.
    """
    # ── Layer 3: Docstring harvest ──────────────────────────────────────────
    best_doc = fa.docstring
    if not best_doc and fa.raw_comments:
        # Use the first substantive comment (>15 chars)
        for c in fa.raw_comments:
            if len(c) > 15 and not c.startswith("type:") and not c.startswith("TODO"):
                best_doc = c
                break

    # Also check symbol docstrings
    symbol_docs = {}
    for sym in fa.symbols:
        if sym.docstring:
            symbol_docs[sym.name] = sym.docstring

    # ── Layer 5: Archetype ──────────────────────────────────────────────────
    archetype_result = detect_archetype(fa)
    archetype_label = archetype_result[0] if archetype_result else None
    archetype_desc = archetype_result[1] if archetype_result else None

    # ── Layer 4: Roles ──────────────────────────────────────────────────────
    roles = detect_roles(fa)

    # ── Layers 1 + 2: Symbol inventory + name semantics ────────────────────
    functions = [s for s in fa.symbols if s.kind in ("function", "method") and s.is_exported]
    classes = [s for s in fa.symbols if s.kind == "class"]

    # Score functions by how descriptive their name is
    def name_score(sym: Symbol) -> int:
        score = 0
        if describe_name(sym.name):
            score += 2
        if sym.docstring:
            score += 3
        if sym.params:
            score += 1
        if sym.is_exported:
            score += 1
        return score

    top_functions = sorted(functions, key=name_score, reverse=True)[:6]
    key_symbols = [s.name for s in (classes + top_functions)][:8]

    # ── Build the natural language summary ─────────────────────────────────
    sentences = []

    # Sentence 1: What this file IS
    if best_doc:
        # Clean up the docstring to one sentence
        clean = best_doc.replace("\n", " ").strip()
        clean = re.sub(r'\s+', ' ', clean)
        if not clean.endswith("."):
            clean += "."
        sentences.append(clean)
    elif archetype_desc:
        sentences.append(archetype_desc)
    elif roles:
        role_descs = [ROLE_DESCRIPTIONS[r] for r in roles[:2] if r in ROLE_DESCRIPTIONS]
        sentences.append("This file " + " and ".join(role_descs) + ".")
    else:
        filename_hint = fa.filepath.stem.replace("_", " ").replace("-", " ")
        sentences.append(f"Module providing {filename_hint} functionality.")

    # Sentence 2: What it exposes / does
    if classes and functions:
        class_names = ", ".join(c.name for c in classes[:3])
        func_names = ", ".join(f.name for f in top_functions[:3])
        sentences.append(f"Defines {class_names} class(es) and functions including {func_names}.")
    elif classes:
        class_names = ", ".join(c.name for c in classes[:4])
        sentences.append(f"Defines the {class_names} class(es).")
    elif functions:
        # Generate action phrases from function names
        actions = []
        for f in top_functions[:4]:
            desc = describe_name(f.name)
            if desc:
                actions.append(desc)
            else:
                actions.append(f.name)
        if actions:
            sentences.append("Key functions: " + "; ".join(actions[:4]) + ".")

    # Sentence 3: Dependencies
    external_imports = [
        imp.module.split(".")[0] for imp in fa.imports
        if not imp.is_relative and imp.module
    ]
    # Deduplicate while preserving order
    seen = set()
    unique_ext = [x for x in external_imports if not (x in seen or seen.add(x))][:5]
    if unique_ext:
        sentences.append(f"Depends on: {', '.join(unique_ext)}.")

    # Sentence 4: Role hints from symbol docs
    if symbol_docs:
        top_sym, top_doc = next(iter(symbol_docs.items()))
        short_doc = top_doc.replace("\n", " ")[:150].strip()
        if short_doc and len(short_doc) > 20:
            sentences.append(f'The `{top_sym}` function: "{short_doc}"')

    summary = " ".join(sentences[:4])  # Cap at 4 sentences

    # ── Imports to expose ──────────────────────────────────────────────────
    imports_from = []
    seen_mods = set()
    for imp in fa.imports:
        base = imp.module.split(".")[0] if imp.module else ""
        if base and base not in seen_mods:
            imports_from.append(imp.module)
            seen_mods.add(base)
    imports_from = imports_from[:10]

    # ── Exports ───────────────────────────────────────────────────────────
    exports = fa.exports or [s.name for s in fa.symbols if s.is_exported]

    return FileSummary(
        filepath=fa.filepath,
        language=fa.language,
        archetype=archetype_label,
        roles=roles,
        summary=summary,
        key_symbols=key_symbols,
        imports_from=imports_from,
        exports=exports[:10],
    )
