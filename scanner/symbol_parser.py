"""
Universal symbol + import extractor.
Uses tree-sitter for accurate AST parsing across all languages.
Falls back to regex heuristics when tree-sitter grammar isn't available.
"""

import re
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Symbol:
    name: str
    kind: str          # function | class | method | variable | export | constant
    line: int
    params: List[str] = field(default_factory=list)
    docstring: Optional[str] = None
    is_exported: bool = False
    calls: List[str] = field(default_factory=list)   # functions this symbol calls


@dataclass
class ImportedModule:
    module: str
    items: List[str] = field(default_factory=list)   # specific named imports
    alias: Optional[str] = None
    is_relative: bool = False


@dataclass
class FileAnalysis:
    filepath: Path
    language: str
    symbols: List[Symbol] = field(default_factory=list)
    imports: List[ImportedModule] = field(default_factory=list)
    exports: List[str] = field(default_factory=list)
    docstring: Optional[str] = None       # module-level docstring
    raw_comments: List[str] = field(default_factory=list)


# ──────────────────────────────────────────────────────────────────────────────
# Tree-sitter helpers (optional — graceful fallback if not installed)
# ──────────────────────────────────────────────────────────────────────────────

def _try_treesitter_parse(source: str, language: str):
    """Attempt tree-sitter parse. Returns (tree, lang_obj) or (None, None)."""
    try:
        import tree_sitter_languages as tsl  # pip install tree-sitter-languages
        lang_map = {
            "python": "python", "javascript": "javascript",
            "typescript": "typescript", "go": "go", "rust": "rust",
            "java": "java", "ruby": "ruby", "cpp": "cpp", "c": "c",
            "kotlin": "kotlin", "php": "php", "csharp": "c_sharp",
        }
        ts_lang_name = lang_map.get(language)
        if not ts_lang_name:
            return None, None
        lang = tsl.get_language(ts_lang_name)
        parser = tsl.get_parser(ts_lang_name)
        tree = parser.parse(source.encode("utf-8", errors="replace"))
        return tree, lang
    except Exception:
        return None, None


def _node_text(node, source_bytes: bytes) -> str:
    return source_bytes[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def _treesitter_python(source: str) -> FileAnalysis:
    """Deep parse Python via tree-sitter."""
    from pathlib import Path
    fa = FileAnalysis(filepath=Path(""), language="python")
    tree, _ = _try_treesitter_parse(source, "python")
    if tree is None:
        return fa

    src_bytes = source.encode("utf-8", errors="replace")
    root = tree.root_node

    def walk(node, parent_class=None):
        t = node.type

        if t == "module" and node.children:
            # Module docstring
            first = node.children[0]
            if first.type == "expression_statement":
                inner = first.children[0] if first.children else None
                if inner and inner.type in ("string", "concatenated_string"):
                    fa.docstring = _node_text(inner, src_bytes).strip('"\' \n')

        if t == "import_statement":
            for child in node.children:
                if child.type == "dotted_name":
                    fa.imports.append(ImportedModule(module=_node_text(child, src_bytes)))

        elif t == "import_from_statement":
            module = ""
            items = []
            relative = False
            for child in node.children:
                if child.type in ("dotted_name", "relative_import"):
                    txt = _node_text(child, src_bytes)
                    if txt.startswith("."):
                        relative = True
                        module = txt.lstrip(".")
                    else:
                        module = txt
                elif child.type == "import_prefix":
                    relative = True
                elif child.type == "aliased_import":
                    items.append(_node_text(child.children[0], src_bytes))
                elif child.type == "dotted_name" and module:
                    items.append(_node_text(child, src_bytes))
            fa.imports.append(ImportedModule(module=module, items=items, is_relative=relative))

        elif t in ("function_definition", "async_function_definition"):
            name_node = node.child_by_field_name("name")
            params_node = node.child_by_field_name("parameters")
            body_node = node.child_by_field_name("body")
            name = _node_text(name_node, src_bytes) if name_node else "?"
            params = []
            if params_node:
                for p in params_node.children:
                    if p.type in ("identifier", "typed_parameter", "default_parameter"):
                        raw = _node_text(p, src_bytes).split(":")[0].split("=")[0].strip()
                        if raw not in ("self", "cls", ",", "(", ")"):
                            params.append(raw)

            # Docstring
            doc = None
            if body_node and body_node.children:
                first_stmt = body_node.children[0]
                if first_stmt.type == "expression_statement" and first_stmt.children:
                    inner = first_stmt.children[0]
                    if inner.type in ("string", "concatenated_string"):
                        doc = _node_text(inner, src_bytes).strip('"\' \n')

            # Calls inside the body
            calls = []
            if body_node:
                _extract_calls(body_node, src_bytes, calls)

            kind = "method" if parent_class else "function"
            sym = Symbol(
                name=name, kind=kind,
                line=node.start_point[0] + 1,
                params=params, docstring=doc, calls=list(set(calls)),
                is_exported=not name.startswith("_"),
            )
            fa.symbols.append(sym)
            # Don't recurse into nested — keep it shallow
            return

        elif t == "class_definition":
            name_node = node.child_by_field_name("name")
            name = _node_text(name_node, src_bytes) if name_node else "?"
            fa.symbols.append(Symbol(name=name, kind="class", line=node.start_point[0] + 1, is_exported=True))
            for child in node.children:
                walk(child, parent_class=name)
            return

        elif t == "comment":
            fa.raw_comments.append(_node_text(node, src_bytes).lstrip("#").strip())

        for child in node.children:
            walk(child, parent_class)

    walk(root)
    return fa


def _extract_calls(node, src_bytes: bytes, calls: list):
    if node.type == "call":
        func = node.child_by_field_name("function")
        if func:
            txt = _node_text(func, src_bytes)
            # Get the base name (strip attribute access)
            base = txt.split("(")[0].split(".")[-1]
            if base.isidentifier():
                calls.append(base)
    for child in node.children:
        _extract_calls(child, src_bytes, calls)


def _treesitter_js_ts(source: str, language: str) -> FileAnalysis:
    """Parse JavaScript/TypeScript via tree-sitter."""
    fa = FileAnalysis(filepath=Path(""), language=language)
    tree, _ = _try_treesitter_parse(source, language)
    if tree is None:
        return fa

    src_bytes = source.encode("utf-8", errors="replace")

    def walk(node):
        t = node.type

        if t == "import_statement":
            source_node = node.child_by_field_name("source")
            mod = _node_text(source_node, src_bytes).strip("'\"") if source_node else ""
            items = []
            for child in node.children:
                if child.type in ("import_clause", "named_imports"):
                    items_text = _node_text(child, src_bytes)
                    items = re.findall(r'\b([a-zA-Z_$][a-zA-Z0-9_$]*)\b', items_text)
            fa.imports.append(ImportedModule(
                module=mod, items=items, is_relative=mod.startswith(".")
            ))

        elif t in ("function_declaration", "function_expression",
                   "arrow_function", "method_definition"):
            name_node = node.child_by_field_name("name")
            name = _node_text(name_node, src_bytes) if name_node else "<anonymous>"
            params_node = node.child_by_field_name("parameters") or node.child_by_field_name("parameter")
            params = []
            if params_node:
                raw = _node_text(params_node, src_bytes)
                params = [p.strip().split(":")[0].split("=")[0].strip()
                          for p in raw.strip("()").split(",") if p.strip()]
            fa.symbols.append(Symbol(
                name=name, kind="function",
                line=node.start_point[0] + 1, params=params,
                is_exported=True,
            ))

        elif t == "class_declaration":
            name_node = node.child_by_field_name("name")
            name = _node_text(name_node, src_bytes) if name_node else "?"
            fa.symbols.append(Symbol(name=name, kind="class", line=node.start_point[0] + 1, is_exported=True))

        elif t == "export_statement":
            for child in node.children:
                if child.type == "identifier":
                    fa.exports.append(_node_text(child, src_bytes))

        elif t == "comment":
            fa.raw_comments.append(_node_text(node, src_bytes).lstrip("/").strip())

        for child in node.children:
            walk(child)

    walk(tree.root_node)
    return fa


# ──────────────────────────────────────────────────────────────────────────────
# Regex fallback parsers (for unsupported languages or missing tree-sitter)
# ──────────────────────────────────────────────────────────────────────────────

def _regex_python(source: str) -> FileAnalysis:
    fa = FileAnalysis(filepath=Path(""), language="python")
    lines = source.splitlines()

    # Module docstring (first string literal)
    if lines and lines[0].startswith('"""'):
        end = source.find('"""', 3)
        if end > 0:
            fa.docstring = source[3:end].strip()

    for i, line in enumerate(lines, 1):
        # Imports
        m = re.match(r'^import\s+([\w.]+)', line)
        if m:
            fa.imports.append(ImportedModule(module=m.group(1)))
        m = re.match(r'^from\s+(\.*)(\S+)\s+import\s+(.+)', line)
        if m:
            relative = bool(m.group(1))
            mod = m.group(2)
            items = [x.strip().split(" as ")[0] for x in m.group(3).split(",")]
            fa.imports.append(ImportedModule(module=mod, items=items, is_relative=relative))

        # Functions
        m = re.match(r'^\s*(async\s+)?def\s+(\w+)\s*\(([^)]*)\)', line)
        if m:
            params = [p.strip().split(":")[0].split("=")[0].strip()
                      for p in m.group(3).split(",")
                      if p.strip() and p.strip() not in ("self", "cls")]
            # Grab docstring from next line
            doc = None
            if i < len(lines):
                next_line = lines[i].strip()
                if next_line.startswith('"""') or next_line.startswith("'''"):
                    doc = next_line.strip('"\'')
            fa.symbols.append(Symbol(
                name=m.group(2), kind="function", line=i, params=params, docstring=doc,
                is_exported=not m.group(2).startswith("_"),
            ))

        # Classes
        m = re.match(r'^class\s+(\w+)', line)
        if m:
            fa.symbols.append(Symbol(name=m.group(1), kind="class", line=i, is_exported=True))

        # Comments
        m = re.match(r'^\s*#\s*(.+)', line)
        if m:
            fa.raw_comments.append(m.group(1))

    return fa


def _regex_js_ts(source: str, language: str) -> FileAnalysis:
    fa = FileAnalysis(filepath=Path(""), language=language)
    lines = source.splitlines()

    for i, line in enumerate(lines, 1):
        # ES6 imports
        m = re.match(r'^import\s+.*?\s+from\s+[\'"]([^\'"]+)[\'"]', line)
        if m:
            mod = m.group(1)
            items = re.findall(r'\{([^}]+)\}', line)
            parsed_items = []
            if items:
                parsed_items = [x.strip().split(" as ")[0] for x in items[0].split(",")]
            fa.imports.append(ImportedModule(module=mod, items=parsed_items, is_relative=mod.startswith(".")))

        # require()
        m = re.match(r'.*?require\([\'"]([^\'"]+)[\'"]\)', line)
        if m:
            fa.imports.append(ImportedModule(module=m.group(1), is_relative=m.group(1).startswith(".")))

        # Function / arrow function
        m = re.match(r'^\s*(export\s+)?(async\s+)?function\s+(\w+)\s*\(([^)]*)\)', line)
        if m:
            fa.symbols.append(Symbol(
                name=m.group(3), kind="function", line=i,
                params=[p.strip().split(":")[0] for p in m.group(4).split(",") if p.strip()],
                is_exported=bool(m.group(1)),
            ))
        m = re.match(r'^\s*(export\s+)?const\s+(\w+)\s*=\s*(async\s+)?\(([^)]*)\)\s*=>', line)
        if m:
            fa.symbols.append(Symbol(
                name=m.group(2), kind="function", line=i,
                params=[p.strip().split(":")[0] for p in m.group(4).split(",") if p.strip()],
                is_exported=bool(m.group(1)),
            ))

        # Classes
        m = re.match(r'^\s*(export\s+)?class\s+(\w+)', line)
        if m:
            fa.symbols.append(Symbol(name=m.group(2), kind="class", line=i, is_exported=True))

    return fa


def _regex_go(source: str) -> FileAnalysis:
    fa = FileAnalysis(filepath=Path(""), language="go")
    for i, line in enumerate(source.splitlines(), 1):
        m = re.match(r'^import\s+"([^"]+)"', line)
        if m:
            fa.imports.append(ImportedModule(module=m.group(1)))
        m = re.match(r'^func\s+(?:\(\w+\s+\*?\w+\)\s+)?(\w+)\s*\(([^)]*)\)', line)
        if m:
            fa.symbols.append(Symbol(name=m.group(1), kind="function", line=i,
                                     params=[p.strip() for p in m.group(2).split(",") if p.strip()],
                                     is_exported=m.group(1)[0].isupper()))
        m = re.match(r'^type\s+(\w+)\s+struct', line)
        if m:
            fa.symbols.append(Symbol(name=m.group(1), kind="class", line=i, is_exported=True))
    return fa


def _regex_rust(source: str) -> FileAnalysis:
    fa = FileAnalysis(filepath=Path(""), language="rust")
    for i, line in enumerate(source.splitlines(), 1):
        m = re.match(r'^use\s+([\w:]+)', line)
        if m:
            fa.imports.append(ImportedModule(module=m.group(1)))
        m = re.match(r'^\s*(pub\s+)?(async\s+)?fn\s+(\w+)\s*\(([^)]*)\)', line)
        if m:
            fa.symbols.append(Symbol(name=m.group(3), kind="function", line=i, is_exported=bool(m.group(1))))
        m = re.match(r'^\s*(pub\s+)?struct\s+(\w+)', line)
        if m:
            fa.symbols.append(Symbol(name=m.group(2), kind="class", line=i, is_exported=True))
    return fa


def _regex_generic(source: str, language: str) -> FileAnalysis:
    """Very basic extraction for unsupported languages."""
    fa = FileAnalysis(filepath=Path(""), language=language)
    # Extract comments as they're universally useful
    for line in source.splitlines():
        m = re.match(r'^\s*(?://|#)\s*(.+)', line)
        if m:
            fa.raw_comments.append(m.group(1).strip())
    return fa


# ──────────────────────────────────────────────────────────────────────────────
# Public API
# ──────────────────────────────────────────────────────────────────────────────

def parse_file(filepath: Path, source: str, language: str) -> FileAnalysis:
    """
    Parse a file and return its FileAnalysis.
    Tries tree-sitter first, falls back to regex.
    """
    fa = _dispatch(source, language)
    fa.filepath = filepath
    fa.language = language
    return fa


def _dispatch(source: str, language: str) -> FileAnalysis:
    # Always try tree-sitter first
    tree, _ = _try_treesitter_parse(source, language)
    if tree is not None:
        if language == "python":
            return _treesitter_python(source)
        elif language in ("javascript", "typescript"):
            return _treesitter_js_ts(source, language)

    # Regex fallback
    if language == "python":
        return _regex_python(source)
    elif language in ("javascript", "typescript"):
        return _regex_js_ts(source, language)
    elif language == "go":
        return _regex_go(source)
    elif language == "rust":
        return _regex_rust(source)
    else:
        return _regex_generic(source, language)
