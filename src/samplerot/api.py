"""Read what a package offers from its source text: modules, names, signatures, methods, allowed values.

Three answers are possible for any name: found, missing, or UNKNOWN. UNKNOWN is used whenever the text alone can't
settle it, for example for compiled code. Only "missing" is ever reported.
"""

import ast
import builtins
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import PurePosixPath


class _Unknown:
    def __repr__(self):
        return "UNKNOWN"


UNKNOWN = _Unknown()
PLAIN_BASES = {"object", "ABC", "ABCMeta", "Generic", "Protocol"}


@dataclass
class Missing:
    said: str = ""  # what the package itself says about the name
    firm: bool = False  # the package names it and refuses it


@dataclass(eq=False)
class Module:
    lib: object
    name: str
    is_package: bool
    tree: ast.Module

    @cached_property
    def names(self):
        out, self.stars, self.open = {}, [], False
        self._collect(self.tree.body, out)
        return out

    def _collect(self, body, out):
        for n in body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                out[n.name] = n
            elif isinstance(n, ast.Import):
                for a in n.names:
                    out[a.asname or a.name.split(".")[0]] = ("module", a.name if a.asname else a.name.split(".")[0])
            elif isinstance(n, ast.ImportFrom):
                base = self.lib.absolute(self, n)
                for a in n.names:
                    if a.name == "*":
                        self.stars.append(base)
                    else:
                        out[a.asname or a.name] = ("from", base, a.name)
            elif isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                for t in n.targets if isinstance(n, ast.Assign) else [n.target]:
                    for x in ast.walk(t):
                        if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store):
                            out[x.id] = ("value", n.value)
            elif isinstance(n, ast.Delete):
                for t in n.targets:
                    if isinstance(t, ast.Name):
                        out.pop(t.id, None)
            elif isinstance(n, (ast.If, ast.Try, ast.With, ast.For, ast.While)):
                for part in ("body", "orelse", "finalbody"):
                    self._collect(getattr(n, part, []), out)
                for h in getattr(n, "handlers", []):
                    self._collect(h.body, out)
                if isinstance(n, ast.For):
                    self.open |= any(isinstance(x, ast.Call) and getattr(x.func, "id", "") in ("setattr", "globals", "vars", "exec") for x in ast.walk(n))
            elif isinstance(n, ast.Expr) and isinstance(n.value, ast.Call):
                self.open |= any(isinstance(x, ast.Name) and x.id in ("globals", "exec", "setattr") for x in ast.walk(n.value))


@dataclass(eq=False)
class Function:
    module: Module
    node: ast.FunctionDef
    bound: bool = False  # the first argument is filled in by Python

    @property
    def decorators(self):
        return [name_of(d.func if isinstance(d, ast.Call) else d) for d in self.node.decorator_list]

    @cached_property
    def returns_self(self):
        got = [n.value for n in walk_here(self.node) if isinstance(n, ast.Return)]
        return bool(got) and all(isinstance(v, ast.Name) and v.id == "self" for v in got)


@dataclass(eq=False)
class Class:
    module: Module
    node: ast.ClassDef

    @cached_property
    def line(self):
        """(classes in order, True when every base could be read)"""
        plain = ("dataclass", "deprecated", "total_ordering", "final", "runtime_checkable")
        out, whole = [self], all(name_of(d.func if isinstance(d, ast.Call) else d).split(".")[-1] in plain for d in self.node.decorator_list)
        for b in self.node.bases:
            if isinstance(b, ast.Call) and name_of(b.func).endswith("with_metaclass"):
                parts = b.args[1:]
            elif isinstance(b, ast.Subscript):
                parts = [b.value]
            else:
                parts = [b]
            for p in parts:
                got = self.module.lib.lookup(self.module, p)
                if isinstance(got, Class):
                    if got is self:
                        whole = False
                        continue
                    more, ok = got.line
                    out += [c for c in more if c not in out]
                    whole &= ok
                elif name_of(p).split(".")[-1] not in PLAIN_BASES:
                    kind = getattr(builtins, name_of(p), None)
                    if isinstance(kind, type):
                        out.append(kind)
                    else:
                        whole = False
        return out, whole

    @cached_property
    def own(self):
        out = {}
        for n in ast.walk(ast.Module([x for x in self.node.body if not isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))], [])):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                out[n.id] = ("value", None)
        for n in self.node.body + [x for i in self.node.body if isinstance(i, ast.If) for x in i.body + i.orelse]:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if n.name in out and isinstance(out[n.name], Function) and any(d.endswith((".setter", ".deleter")) for d in Function(self.module, n).decorators):
                    continue
                f = Function(self.module, n)
                f.bound = "staticmethod" not in f.decorators
                out[n.name] = f
            elif isinstance(n, ast.ClassDef):
                out[n.name] = Class(self.module, n)
            elif isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                out[n.targets[0].id] = ("value", n.value)
            elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
                out[n.target.id] = ("value", n.value)
        return out

    @cached_property
    def kept(self):
        """Names stored on the object anywhere in the class body."""
        out = set()
        for n in ast.walk(self.node):
            if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and isinstance(n.value, ast.Name) and n.value.id in ("self", "cls"):
                out.add(n.attr)
            elif isinstance(n, ast.Call) and getattr(n.func, "id", "") == "setattr" and len(n.args) > 1 and isinstance(n.args[1], ast.Constant):
                out.add(n.args[1].value)
        return out

    def member(self, name):
        """A Function, ("value", node), Class, UNKNOWN or Missing. For an object of this class."""
        line, whole = self.line
        for c in line:
            if isinstance(c, type):
                if hasattr(c, name):
                    return UNKNOWN
                continue
            if name in c.own:
                return c.own[name]
            if name in c.kept:
                return UNKNOWN
        if name.startswith("__") or not whole or any(not isinstance(c, type) and c.own.keys() & {"__getattr__", "__getattribute__", "__slots__"} for c in line):
            return UNKNOWN
        return Missing()

    @cached_property
    def start(self):
        """The constructor: a Function, UNKNOWN, or None when the class takes no arguments."""
        line, whole = self.line
        for c in line:
            if isinstance(c, type):
                return UNKNOWN if c is not object else None
            if c.node.decorator_list and any("dataclass" in name_of(d.func if isinstance(d, ast.Call) else d) for d in c.node.decorator_list):
                return UNKNOWN
            if c.node.decorator_list and not c.line[1]:
                return UNKNOWN
            for n in ("__init__", "__new__"):
                if n in c.own:
                    return c.own[n] if isinstance(c.own[n], Function) and "__new__" not in c.own else UNKNOWN
        return None if whole and not self.node.keywords else UNKNOWN


def name_of(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{name_of(node.value)}.{node.attr}"
    return ""


def walk_here(node):
    """The nodes of a function, without those of functions inside it."""
    todo = list(ast.iter_child_nodes(node))
    while todo:
        n = todo.pop()
        yield n
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            todo.extend(ast.iter_child_nodes(n))


@dataclass(eq=False)
class Library:
    name: str
    version: str
    files: dict
    _mods: dict = field(default_factory=dict)
    _busy: set = field(default_factory=set)

    def __post_init__(self):
        self.tops = {PurePosixPath(f).parts[0] for f in self.files}
        self.compiled, self.folders = set(), set()
        for f in self.files:
            p = PurePosixPath(f)
            for i in range(1, len(p.parts)):
                self.folders.add(".".join(p.parts[:i]))
            if p.suffix in (".so", ".pyd", ".pyx"):
                self.compiled.add(".".join([*p.parts[:-1], p.name.split(".")[0]]))

    def owns(self, dotted):
        return dotted.split(".")[0] in self.tops

    def module(self, dotted):
        """A Module, UNKNOWN for compiled code and for folders without an __init__.py, or Missing."""
        if dotted not in self._mods:
            base = dotted.replace(".", "/")
            got = Missing()
            for path, pack in ((f"{base}/__init__.py", True), (f"{base}.py", False)):
                if path in self.files:
                    try:
                        got = Module(self, dotted, pack, ast.parse(self.files[path]))
                    except (SyntaxError, ValueError):
                        got = UNKNOWN
                    break
            else:
                up = dotted.rpartition(".")[0]
                if dotted in self.compiled or dotted in self.folders or (up and self._makes_modules(up)):
                    got = UNKNOWN
            self._mods[dotted] = got
        return self._mods[dotted]

    def _makes_modules(self, dotted):
        """Some files, such as six.py, put modules in place while they run."""
        got = self.module(dotted)
        return got is UNKNOWN or (isinstance(got, Module) and not got.is_package and any(name_of(n) == "sys.modules" for n in ast.walk(got.tree) if isinstance(n, ast.Attribute)))

    def absolute(self, module, node):
        """The full name of the module an import statement reads from."""
        if not node.level:
            return node.module or ""
        parts = module.name.split(".")
        parts = parts[: len(parts) - node.level + module.is_package]
        return ".".join(parts + ([node.module] if node.module else []))

    def get(self, module, name):
        """What `module.name` is."""
        if not isinstance(module, Module):
            return module if module is UNKNOWN else Missing()
        key = (module.name, name)
        if key in self._busy:
            return UNKNOWN
        self._busy.add(key)
        try:
            return self._get(module, name)
        finally:
            self._busy.discard(key)

    def _get(self, module, name):
        names = module.names
        if name in names and not (name == "__getattr__"):
            return self._bind(module, names[name])
        sub = self.module(f"{module.name}.{name}") if module.is_package else Missing()
        if not isinstance(sub, Missing):
            return sub
        unsure = module.open
        for s in reversed(module.stars):  # the last one wins, as it does in Python
            if not self.owns(s):
                unsure = True
                continue
            src = self.module(s)
            got = self.get(src, name) if self._starred(src, name) else Missing()
            if got is UNKNOWN:
                return UNKNOWN  # it may well be this one
            elif not isinstance(got, Missing):
                return got
        if name.startswith("__") and name.endswith("__"):
            return UNKNOWN
        if "__getattr__" in names:
            got = self._lazy(module, name)
            if not isinstance(got, Missing) or got.firm:
                return got
        return UNKNOWN if unsure else Missing()

    def _starred(self, src, name):
        """Does `from src import *` bring this name? If __all__ can't be read, assume it may."""
        if not isinstance(src, Module):
            return True
        every = src.names.get("__all__")
        if every is None:
            return not name.startswith("_")
        try:
            return name in ast.literal_eval(every[1])
        except (ValueError, TypeError, SyntaxError, IndexError):
            return True

    def _lazy(self, module, name):
        """Modules that answer for missing names through __getattr__."""
        g = module.names["__getattr__"]
        if isinstance(g, ast.FunctionDef):
            arg = g.args.args[0].arg if g.args.args else ""
            return self._follow(module, g.body, arg, name, False) or Missing()
        call = g[1] if isinstance(g, tuple) else None
        if isinstance(call, ast.Call) and name_of(call.func).endswith("attach_stub"):
            stub = self.files.get(module.name.replace(".", "/") + "/__init__.pyi")
            if stub:
                m = Module(self, module.name, module.is_package, ast.parse(stub))
                return self._bind(m, m.names[name]) if name in m.names else Missing()
        return UNKNOWN

    def _follow(self, module, body, arg, name, chosen):
        """Walk through a module's __getattr__ for one name. None means it ran off the end."""
        for n in body:
            if isinstance(n, ast.If):
                yes = self._test(module, n.test, arg, name)
                if yes is None:
                    return UNKNOWN
                got = self._follow(module, n.body if yes else n.orelse, arg, name, chosen or yes)
                if got is not None:
                    return got
            elif isinstance(n, ast.Try):
                got = self._follow(module, n.body, arg, name, chosen)
                if got is not None:
                    return got
            elif isinstance(n, ast.Raise):
                return Missing(self._words(module, body, name) if chosen else "", chosen)
            elif isinstance(n, ast.Return):
                here = isinstance(n.value, ast.Subscript) and isinstance(n.value.value, ast.Call) and name_of(n.value.value.func) == "globals"
                return Missing() if here else UNKNOWN
            elif not isinstance(n, (ast.Import, ast.ImportFrom, ast.Expr, ast.Assign)):
                return UNKNOWN
        return None

    def _test(self, module, test, arg, name):
        """Is `name == "x"` or `name in some_list` true? None when it can't be told."""
        if isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.left, ast.Name) and test.left.id == arg:
            right, op = test.comparators[0], test.ops[0]
            if isinstance(op, ast.Eq) and isinstance(right, ast.Constant):
                return right.value == name
            if isinstance(op, (ast.In, ast.NotIn)):
                names = self._listed(module, right)
                return None if names is None else (name in names) == isinstance(op, ast.In)
        return None

    def _listed(self, module, node):
        """{name: note} for a list, set or dictionary of names written in the source."""
        if isinstance(node, ast.Name):
            b = module.names.get(node.id)
            if isinstance(b, tuple) and b[0] == "value" and b[1] is not None:
                return self._listed(module, b[1])
            if isinstance(b, tuple) and b[0] == "from" and self.owns(b[1]) and isinstance(m := self.module(b[1]), Module):
                return self._listed(m, ast.Name(b[2]))
            return None
        if isinstance(node, ast.DictComp) and len(node.generators) == 1 and not node.generators[0].ifs and isinstance(node.generators[0].iter, ast.Name):
            over, to = module.names.get(node.generators[0].iter.id), node.generators[0].target
            if isinstance(over, tuple) and isinstance(over[1], (ast.List, ast.Tuple)) and isinstance(to, ast.Tuple) and ast.dump(to.elts[0]) == ast.dump(node.key).replace("Load", "Store"):
                rows = [[c.value for c in e.elts if isinstance(c, ast.Constant)] for e in over[1].elts if isinstance(e, ast.Tuple)]
                return {r[0]: " ".join(str(r[1]).split()) if len(r) > 1 else "" for r in rows if r}
            return None
        try:
            got = ast.literal_eval(node)
        except (ValueError, TypeError, SyntaxError):
            if isinstance(node, ast.Dict) and all(isinstance(k, ast.Constant) for k in node.keys):
                return {k.value: "" for k in node.keys}
            return None
        return {k: v if isinstance(v, str) else "" for k, v in got.items()} if isinstance(got, dict) else dict.fromkeys(got, "") if isinstance(got, (list, set, tuple)) else None

    def _words(self, module, body, name):
        note = longest_text(ast.Module(body, []))
        for n in ast.walk(ast.Module(body, [])):
            if isinstance(n, ast.Name) and (got := self._listed(module, n)) and got.get(name):
                return got[name]
        return note

    def _bind(self, module, b):
        if isinstance(b, ast.ClassDef):
            return Class(module, b)
        if isinstance(b, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return Function(module, b)
        if b[0] == "module":
            return self.module(b[1]) if self.owns(b[1]) else UNKNOWN
        if b[0] == "from":
            if not self.owns(b[1]):
                return UNKNOWN
            if b[1] == module.name and module.is_package:  # a package naming its own submodule
                return self.module(f"{b[1]}.{b[2]}")
            got = self.get(self.module(b[1]), b[2])
            return UNKNOWN if isinstance(got, Missing) else got
        if isinstance(b[1], ast.Name) and b[1].id in module.names:
            return self.get(module, b[1].id)
        return UNKNOWN

    def lookup(self, module, node):
        """What an expression such as `base.Thing` means inside a module of this package."""
        if isinstance(node, ast.Name):
            return self.get(module, node.id)
        if isinstance(node, ast.Attribute):
            left = self.lookup(module, node.value)
            return self.get(left, node.attr) if isinstance(left, Module) else UNKNOWN
        return UNKNOWN

    def find(self, dotted):
        """Follow a full dotted name, for example sklearn.datasets.load_boston."""
        got = self.module(dotted)
        if not isinstance(got, Missing) or "." not in dotted:
            return got
        left, _, last = dotted.rpartition(".")
        base = self.find(left)
        return self.get(base, last) if isinstance(base, Module) else base

    @cached_property
    def homes(self):
        """{name: public modules that offer it}, to say where something went."""
        out = {}
        for f in self.files:
            p = PurePosixPath(f)
            if p.suffix != ".py":
                continue
            parts = p.parts[:-1] if p.name == "__init__.py" else (*p.parts[:-1], p.stem)
            if any(x.startswith("_") or x in ("tests", "externals", "conftest") for x in parts):
                continue
            m = self.module(".".join(parts))
            if isinstance(m, Module):
                for n, b in m.names.items():
                    if not n.startswith("_") and (isinstance(b, (ast.FunctionDef, ast.ClassDef)) or (isinstance(b, tuple) and b[0] == "from" and p.name == "__init__.py")):
                        out.setdefault(n, []).append(m.name)
        return {n: sorted(v, key=lambda x: (x.count("."), x)) for n, v in out.items()}


def longest_text(node):
    got = [n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    return " ".join(max(got, key=len, default="").split())


# Allowed values, for packages that write them down (scikit-learn does, since 1.2).


def allowed(lib, thing, argument):
    """The strings an argument accepts, or None when the text doesn't settle it."""
    if isinstance(thing, Class):
        for c in thing.line[0]:
            if isinstance(c, type):
                continue
            rules = c.own.get("_parameter_constraints")
            if rules:
                node = _rule(rules[1], argument)
                if node is not None:
                    return _strings(node)
        return None
    if isinstance(thing, Function):
        for d in thing.node.decorator_list:
            if isinstance(d, ast.Call) and name_of(d.func).endswith("validate_params") and d.args:
                node = _rule(d.args[0], argument)
                return _strings(node) if node is not None else None
    return None


def _rule(node, argument):
    if isinstance(node, ast.Dict):
        for k, v in zip(node.keys, node.values):
            if isinstance(k, ast.Constant) and k.value == argument:
                return v
    return None


def _strings(node):
    if not isinstance(node, ast.List):
        return None
    out = set()
    for e in node.elts:
        if isinstance(e, ast.Call) and name_of(e.func) == "Hidden" and e.args:
            e = e.args[0]
        if isinstance(e, ast.Constant):
            if e.value in ("array-like", "sparse matrix", "random_state", "boolean", "verbose", "cv_object", "missing_values", "nan") or e.value is None:
                if e.value in ("missing_values", "cv_object"):
                    return None
                continue
            return None
        if isinstance(e, ast.Call) and name_of(e.func) in ("StrOptions", "Options"):
            values = e.args[-1]
            try:
                got = ast.literal_eval(values)
            except (ValueError, TypeError, SyntaxError):
                return None
            out |= {v for v in got if isinstance(v, str)}
        elif isinstance(e, ast.Call) and name_of(e.func) in ("Interval", "HasMethods"):
            continue
        elif isinstance(e, ast.Name) and e.id in ("callable", "dict", "list", "tuple", "bool", "int", "float", "type"):
            continue
        else:
            return None
    return out
