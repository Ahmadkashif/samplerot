"""Check the same examples against several releases: when each cause appeared, and what the package said just before."""

import ast
import re

from .api import Class, Function, Missing, Module, name_of
from .check import check, words_about


def timeline(examples, libs):
    """libs from oldest to newest. Returns (one dict of problems per release, causes)."""
    runs = [{k: check(v, [lib]) for k, v in examples.items()} for lib in libs]
    causes = {}
    for i, (lib, run) in enumerate(zip(libs, runs)):
        for k, found in run.items():
            for p in found:
                c = causes.setdefault(p.what, {"kind": p.kind, "since": lib.version, "index": i, "said": p.said, "now": p.now, "examples": set()})
                c["now"] = p.now or c["now"]
                c["said"] = p.said or c["said"]
                if i == len(libs) - 1:
                    c["examples"].add(k)
    for what, c in causes.items():
        for older in reversed(libs[: c["index"]]):
            if c["said"]:
                break
            c["said"] = last_words(older, what)
    return runs, causes


def last_words(lib, what):
    """What an older release said about something that has gone since."""
    m = re.fullmatch(r"([\w.]+?)(?:\.(\w+))?\((\w+)=.*\)", what)
    if m:
        thing = _find(lib, m[1])
        if isinstance(thing, Class) and m[2]:
            thing = thing.member(m[2])
        f = thing.start if isinstance(thing, Class) else thing
        if isinstance(f, Function):
            holder = thing.node if isinstance(thing, Class) else f.node
            return words_about(Function(f.module, holder), m[3]) or _doc(ast.get_docstring(holder) or "", m[3])
        return ""
    if "(" in what or " " in what:
        return ""
    left, _, last = what.rpartition(".")
    owner = _find(lib, left) if left else None
    thing = owner.member(last) if isinstance(owner, Class) else lib.find(what)
    if isinstance(thing, (Function, Class)):
        for d in thing.node.decorator_list:
            if isinstance(d, ast.Call) and "deprecat" in name_of(d.func).lower():
                return _join(d)
        doc = _doc(ast.get_docstring(thing.node) or "", None)
        return doc or (_first_warning(thing.node))
    if isinstance(thing, Module):
        return _first_warning(thing.tree) or _pointer(thing, what)
    return ""


def _find(lib, name):
    if "." in name:
        got = lib.find(name)
        if not isinstance(got, Missing):
            return got
    for home in lib.homes.get(name.split(".")[-1], []):
        got = lib.find(f"{home}.{name.split('.')[-1]}")
        if isinstance(got, (Class, Function)):
            return got
    return None


def _join(node):
    return " ".join(" ".join(n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)).split())


def _first_warning(tree):
    for n in tree.body:
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and name_of(n.value.func).endswith("warn"):
            return _join(n.value)
    return ""


def _pointer(module, what):
    """A stand-in module that hands its old and new address to a warning helper."""
    for n in module.tree.body:
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and "warn" in name_of(n.value.func):
            texts = [v[1].value for a in n.value.args if isinstance(a, ast.Name) and isinstance(v := module.names.get(a.id), tuple) and isinstance(v[1], ast.Constant)]
            other = [t for t in texts if t != what]
            if other:
                return f"The older release warned about this address and pointed to {other[0]}."
    return ""


def _doc(doc, argument):
    """The '.. deprecated::' note in a docstring, for one argument or for the whole thing."""
    lines = doc.splitlines()
    if argument:
        start = next((i for i, x in enumerate(lines) if re.match(rf"\s*{argument}\s*:", x)), None)
        if start is None:
            return ""
        indent = len(lines[start]) - len(lines[start].lstrip())
        end = next((i for i in range(start + 1, len(lines)) if lines[i].strip() and len(lines[i]) - len(lines[i].lstrip()) <= indent), len(lines))
        lines = lines[start:end]
    for i, x in enumerate(lines):
        if ".. deprecated::" in x:
            depth = len(x) - len(x.lstrip())
            body = [x.replace(".. deprecated::", "Deprecated in").strip() + "."]
            for y in lines[i + 1 :]:
                if not y.strip() or len(y) - len(y.lstrip()) <= depth:
                    break
                body.append(y.strip())
            return " ".join(body)
    return ""
