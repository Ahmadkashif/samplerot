"""Collect examples from .py files, notebooks and Markdown pages. Line numbers stay true to the original."""

import ast
import json
import re
import textwrap
from pathlib import Path

from .package import text

KINDS = (".py", ".ipynb", ".md")


def collect(path):
    """[(name, source, where)] with where(line) giving the place a person would look."""
    path = Path(path)
    if not path.exists():
        raise ValueError(f"{path} doesn't exist")
    if path.is_file() and path.suffix not in KINDS:
        raise ValueError(f"{path.name}: only {', '.join(KINDS)} files can be read")
    hidden = lambda f: any(p.startswith(".") or p in ("node_modules", "__pycache__") for p in f.relative_to(path).parts)  # noqa: E731
    files = [path] if path.is_file() else sorted(f for f in path.rglob("*") if f.suffix in KINDS and f.is_file() and not hidden(f))
    out = []
    for f in files:
        name = f.name if path.is_file() else f.relative_to(path).as_posix()
        body = text(f.read_bytes())
        if f.suffix == ".py":
            out.append((name, body, lambda n: f"line {n}"))
        elif f.suffix == ".md":
            got = markdown(body)
            if got.strip():
                out.append((name, got, lambda n: f"line {n}"))
        else:
            got, places = notebook(body, name)
            if got.strip():
                out.append((name, got, lambda n, p=places: p[min(n, len(p)) - 1]))
    return out


def markdown(body):
    """Keep the Python blocks and blank out the rest. A block that is only a fragment is left out."""
    lines = body.splitlines()
    out = [""] * len(lines)
    start, mark = None, ""
    for i, x in enumerate(lines):
        s = x.strip()
        if start is None:
            m = re.match(r"(`{3,}|~{3,})\s*\{?\.?(python|py|python3)\b", s, re.I)
            if m:
                start, mark = i + 1, m[1]
        elif s.startswith(mark) and not s.strip(mark[0]):
            block = textwrap.dedent("\n".join(lines[start:i]))
            try:
                ast.parse(block)
            except (SyntaxError, ValueError):
                block = ""
            for j, y in enumerate(block.splitlines()):
                out[start + j] = y
            start = None
    return "\n".join(out)


def notebook(body, name):
    try:
        cells = json.loads(body)["cells"]
    except (ValueError, KeyError, TypeError):
        raise ValueError(f"{name} is not a notebook that can be read") from None
    out, places = [], []
    for c, cell in enumerate(cells, 1):
        if cell.get("cell_type") != "code":
            continue
        src = cell.get("source", "")
        rows = (src if isinstance(src, str) else "".join(src)).splitlines()
        if rows and rows[0].startswith("%%"):
            continue
        for n, x in enumerate(rows, 1):
            magic = re.match(r"(\s*)[%!?]", x)
            out.append(f"{magic[1]}pass" if magic else x)
            places.append(f"cell {c}, line {n}")
    return "\n".join(out), places or ["cell 1, line 1"]
