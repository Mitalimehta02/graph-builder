"""
File walker — recursively scans a project directory.
Respects .gitignore patterns and skips common noise folders.
"""

import os
import fnmatch
from pathlib import Path
from typing import Iterator, List, Set

# Extensions we know how to parse
SUPPORTED_EXTENSIONS = {
    # Systems / General
    ".py", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs",
    # Web
    ".html", ".css", ".scss", ".vue", ".svelte",
    # Backend / Others
    ".go", ".rs", ".java", ".kt", ".rb", ".php", ".c", ".cpp", ".h", ".cs",
    # Config / Data (we scan but don't deep-parse)
    ".json", ".yaml", ".yml", ".toml", ".env.example",
    # Docs
    ".md", ".txt", ".rst",
}

# Always skip these
DEFAULT_IGNORE_DIRS = {
    "node_modules", ".git", "__pycache__", ".mypy_cache", ".pytest_cache",
    "dist", "build", ".next", ".nuxt", "coverage", "venv", ".venv", "env",
    ".tox", "eggs", ".eggs", "htmlcov", ".DS_Store", "target", "vendor",
    "graph_build",  # Don't scan our own output
}

DEFAULT_IGNORE_FILES = {
    ".DS_Store", "Thumbs.db", "*.pyc", "*.pyo", "*.class",
    "*.min.js", "*.min.css", "*.map", "package-lock.json",
    "yarn.lock", "poetry.lock", "Pipfile.lock",
}


def load_gitignore_patterns(root: Path) -> List[str]:
    """Load patterns from .gitignore if it exists."""
    gitignore = root / ".gitignore"
    patterns = []
    if gitignore.exists():
        for line in gitignore.read_text(errors="ignore").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                patterns.append(line)
    return patterns


def is_ignored(path: Path, root: Path, gitignore_patterns: List[str]) -> bool:
    """Check if a path should be ignored."""
    rel = path.relative_to(root)
    rel_str = str(rel)
    name = path.name

    # Check default ignore dirs
    for part in rel.parts:
        if part in DEFAULT_IGNORE_DIRS:
            return True

    # Check default ignore file patterns
    for pattern in DEFAULT_IGNORE_FILES:
        if fnmatch.fnmatch(name, pattern):
            return True

    # Check gitignore patterns
    for pattern in gitignore_patterns:
        # Strip leading slash for matching
        clean_pattern = pattern.lstrip("/")
        if fnmatch.fnmatch(rel_str, clean_pattern):
            return True
        if fnmatch.fnmatch(name, clean_pattern):
            return True

    return False


def walk_project(root: str | Path) -> Iterator[Path]:
    """
    Yield all relevant source files in a project directory.
    Skips ignored dirs/files and unsupported extensions.
    """
    root = Path(root).resolve()
    gitignore_patterns = load_gitignore_patterns(root)

    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)

        # Prune ignored directories in-place (so os.walk doesn't descend)
        dirnames[:] = [
            d for d in dirnames
            if not is_ignored(current / d, root, gitignore_patterns)
        ]

        for filename in filenames:
            filepath = current / filename
            if is_ignored(filepath, root, gitignore_patterns):
                continue
            if filepath.suffix.lower() in SUPPORTED_EXTENSIONS:
                yield filepath


def get_file_language(filepath: Path) -> str:
    """Map file extension to language name."""
    ext_map = {
        ".py": "python", ".js": "javascript", ".ts": "typescript",
        ".jsx": "javascript", ".tsx": "typescript", ".mjs": "javascript",
        ".cjs": "javascript", ".vue": "vue", ".svelte": "svelte",
        ".go": "go", ".rs": "rust", ".java": "java", ".kt": "kotlin",
        ".rb": "ruby", ".php": "php", ".c": "c", ".cpp": "cpp",
        ".h": "c", ".cs": "csharp", ".html": "html", ".css": "css",
        ".scss": "scss", ".json": "json", ".yaml": "yaml", ".yml": "yaml",
        ".toml": "toml", ".md": "markdown", ".txt": "text", ".rst": "rst",
    }
    return ext_map.get(filepath.suffix.lower(), "unknown")


def read_file_safe(filepath: Path, max_bytes: int = 200_000) -> str:
    """Read a file safely, truncating if too large."""
    try:
        size = filepath.stat().st_size
        if size == 0:
            return ""
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            if size > max_bytes:
                return f.read(max_bytes) + "\n... [truncated]"
            return f.read()
    except Exception:
        return ""
