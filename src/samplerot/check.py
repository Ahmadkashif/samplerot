"""Follow an example line by line and compare each use of the library with what the library offers."""

import ast
import difflib
import warnings
from dataclasses import dataclass

from .api import UNKNOWN, Class, Function, Missing, Module, allowed, name_of

GUARDS = {"ImportError", "ModuleNotFoundError", "AttributeError", "TypeError", "Exception", "BaseException", ""}


@dataclass(frozen=True)
class Problem:
    line: int
    kind: str  # syntax, module, name, method, argument, position, needs, value
    what: str  # the same text for the same cause, whatever the example
    said: str = ""  # the package's own words
    now: str = ""  # a pointer to what exists today
    at_start: bool = False  # it stops the example at an import


class Obj:
    """An object made from a class."""

    def __init__(self, cls, name):
        self.cls, self.name = cls, name


class Ref:
    """Something reached by name: a module, class or function, with the name it was reached by."""

    def __init__(self, thing, name):
        self.thing, self.name = thing, name


class Either(tuple):
    """One of several objects, when a branch or a loop leaves it open."""


class Options(dict):
    """A dictionary written out in the example, later handed on with **."""


class Checker:
    def __init__(self, libs):
        self.libs = libs
        self.out = []
        self.quiet = 0
        self.added = set()  # attributes the example puts on objects itself

    def lib(self, dotted):
        return next((x for x in self.libs if x.owns(dotted)), None)

    def add(self, node, kind, what, **more):
        if not self.quiet:
            p = Problem(node.lineno, kind, what, **more)
            if p not in self.out:
                self.out.append(p)

    # statements

    def run(self, body, env):
        for n in body:
            self.step(n, env)

    def step(self, n, env):
        if isinstance(n, ast.Import):
            for a in n.names:
                lib = self.lib(a.name)
                if lib and isinstance(got := lib.module(a.name), Missing):
                    self.lost(n, lib, a.name, got)
                    got = UNKNOWN
                target = a.name if a.asname else a.name.split(".")[0]
                env[a.asname or target] = Ref(lib.module(target), target) if lib else None
        elif isinstance(n, ast.ImportFrom):
            lib = self.lib(n.module or "") if not n.level else None
            for a in n.names:
                if a.name == "*":
                    continue
                full = f"{n.module}.{a.name}"
                got = None
                if lib:
                    home = lib.module(n.module)
                    if isinstance(home, Missing):
                        self.lost(n, lib, n.module, home, a.name)
                    else:
                        got = lib.get(home, a.name) if isinstance(home, Module) else UNKNOWN
                        if isinstance(got, Missing):
                            self.lost(n, lib, full, got)
                            got = None
                env[a.asname or a.name] = Ref(got, full) if got else None
        elif isinstance(n, ast.Assign):
            v = self.see(n.value, env)
            for t in n.targets:
                self.bind(t, v, n.value, env)
        elif isinstance(n, (ast.AnnAssign, ast.AugAssign)):
            if n.value:
                self.see(n.value, env)
            self.bind(n.target, None, None, env)
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            env[n.name] = None
            inner = dict(env)
            for a in [*n.args.posonlyargs, *n.args.args, *n.args.kwonlyargs, n.args.vararg, n.args.kwarg]:
                if a:
                    inner[a.arg] = None
            for x in n.decorator_list + n.args.defaults + [d for d in n.args.kw_defaults if d]:
                self.see(x, env)
            self.run(n.body, inner)
        elif isinstance(n, ast.ClassDef):
            for b in n.bases:
                self.see(b, env)
            env[n.name] = None
            self.run(n.body, dict(env))
        elif isinstance(n, ast.If):
            text = ast.dump(n.test)
            hush = "__version__" in text or "hasattr" in text or "version" in text.lower()
            self.see(n.test, env)
            self.quiet += hush
            self.fork([n.body, n.orelse], env)
            self.quiet -= hush
        elif isinstance(n, ast.Try):
            caught = {name_of(t).split(".")[-1] for h in n.handlers for t in (h.type.elts if isinstance(h.type, ast.Tuple) else [h.type])}
            hush = bool(caught & GUARDS)
            self.quiet += hush
            self.fork([n.body, *[h.body for h in n.handlers]], env)
            self.quiet -= hush
            self.run(n.orelse + n.finalbody, env)
        elif isinstance(n, (ast.For, ast.AsyncFor)):
            it = self.see(n.iter, env)
            self.bind(n.target, self.join(it) if isinstance(it, list) and it else None, None, env)
            self.fork([n.body, []], env)
            self.run(n.orelse, env)
        elif isinstance(n, ast.While):
            self.see(n.test, env)
            self.fork([n.body, []], env)
        elif isinstance(n, (ast.With, ast.AsyncWith)):
            for i in n.items:
                self.see(i.context_expr, env)
                if i.optional_vars:
                    self.bind(i.optional_vars, None, None, env)
            self.run(n.body, env)
        elif isinstance(n, ast.Delete):
            pass
        else:
            for x in ast.iter_child_nodes(n):
                if isinstance(x, ast.expr):
                    self.see(x, env)

    def fork(self, bodies, env):
        """After a branch, keep only what every branch agrees on."""
        ends = []
        for b in bodies:
            e = dict(env)
            self.run(b, e)
            ends.append(e)
        for k in set().union(*ends):
            env[k] = self.join([e.get(k) for e in ends])

    @staticmethod
    def join(values):
        """What is certain about a name that may hold any of these."""
        if all(v is values[0] for v in values):
            return values[0]
        if any(isinstance(v, list) for v in values):
            same = {len(v) if isinstance(v, list) else -1 for v in values}
            return [Checker.join(list(p)) for p in zip(*values)] if len(same) == 1 else None
        flat = [o for v in values for o in (v if isinstance(v, Either) else [v])]
        if not all(isinstance(o, Obj) for o in flat):
            return None
        kinds = list({id(o.cls.node): o for o in flat}.values())
        return kinds[0] if len(kinds) == 1 else Either(kinds)

    def bind(self, target, value, node, env):
        if isinstance(target, ast.Name):
            env[target.id] = value
        elif isinstance(target, (ast.Tuple, ast.List)):
            parts = value if isinstance(value, list) and len(value) == len(target.elts) else [None] * len(target.elts)
            for t, v in zip(target.elts, parts):
                self.bind(t, v, None, env)
        elif isinstance(target, ast.Starred):
            self.bind(target.value, None, None, env)
        elif isinstance(target, (ast.Attribute, ast.Subscript)):
            if isinstance(self.see(target.value, env), Options) and isinstance(target.value, ast.Name):
                env[target.value.id] = None  # changed later, so its contents are no longer certain

    # expressions

    def see(self, n, env):
        """Check an expression, and return what it is when that is certain."""
        if isinstance(n, ast.Name):
            return env.get(n.id)
        if isinstance(n, ast.Attribute):
            return self.attribute(n, self.see(n.value, env))
        if isinstance(n, ast.Call):
            return self.call(n, env)
        if isinstance(n, (ast.Tuple, ast.List)):
            return [self.see(e, env) for e in n.elts]
        if isinstance(n, ast.Dict):
            got = {k.value if isinstance(k, ast.Constant) else None: v for k, v in zip(n.keys, n.values)}
            for x in [k for k in n.keys if k] + n.values:
                self.see(x, env)
            return Options(got) if all(isinstance(k, str) for k in got) else None
        if isinstance(n, ast.Lambda):
            inner = dict(env)
            for a in ast.walk(n.args):
                if isinstance(a, ast.arg):
                    inner[a.arg] = None
            self.see(n.body, inner)
            return None
        if isinstance(n, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            inner = dict(env)
            for g in n.generators:
                self.see(g.iter, inner)
                self.bind(g.target, None, None, inner)
                for i in g.ifs:
                    self.see(i, inner)
            for x in [n.key, n.value] if isinstance(n, ast.DictComp) else [n.elt]:
                self.see(x, inner)
            return None
        for x in ast.iter_child_nodes(n):
            if isinstance(x, ast.expr):
                self.see(x, env)
        return None

    def attribute(self, n, left):
        if isinstance(left, Ref) and isinstance(left.thing, Module):
            lib, full = left.thing.lib, f"{left.name}.{n.attr}"
            got = lib.get(left.thing, n.attr)
            if isinstance(got, Missing):
                self.lost(n, lib, full, got)
                return None
            return Ref(got, full)
        if isinstance(left, Either):
            if all(isinstance(o.cls.member(n.attr), Missing) for o in left):
                self.attribute(n, left[0])
            return None
        cls = left.cls if isinstance(left, Obj) else left.thing if isinstance(left, Ref) and isinstance(left.thing, Class) else None
        if cls is None:
            return None
        got = cls.member(n.attr)
        if isinstance(got, Missing):
            if isinstance(n.ctx, ast.Load) and n.attr not in self.added:
                self.add(n, "method", f"{cls.node.name}.{n.attr}", now=near(n.attr, members(cls)))
            return None
        if isinstance(got, Function):
            f = Function(got.module, got.node, got.bound and (isinstance(left, Obj) or "classmethod" in got.decorators))
            f.owner = left
            return Ref(f, f"{cls.node.name}.{n.attr}")
        return None

    def call(self, n, env):
        f = self.see(n.func, env)
        if isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and isinstance(env.get(n.func.value.id), Options) and n.func.attr not in ("items", "keys", "values", "copy", "get"):
            env[n.func.value.id] = None
        if isinstance(n.func, ast.Name) and n.func.id == "dict" and "dict" not in env and not n.args and all(k.arg for k in n.keywords):
            f = Options({k.arg: k.value for k in n.keywords})
        for a in n.args:
            self.see(a.value if isinstance(a, ast.Starred) else a, env)
        for k in n.keywords:
            self.see(k.value, env)
        if not isinstance(f, Ref):
            return f if isinstance(f, Options) else None
        t = f.thing
        if isinstance(t, Class):
            self.fits(n, t.start, t.node.name, t, env)
            return Obj(t, t.node.name)
        if isinstance(t, Function):
            if any(d.split(".")[-1] in ("property", "cached_property") for d in t.decorators):
                return None
            self.fits(n, t, f.name if "." in f.name and isinstance(getattr(t, "owner", None), (Obj, Ref)) else t.node.name, t, env)
            owner = getattr(t, "owner", None)
            return owner if isinstance(owner, Obj) and t.returns_self else None
        return None

    def fits(self, n, f, name, thing, env):
        """Would Python accept these arguments?"""
        if f is UNKNOWN:
            return
        starred = any(isinstance(a, ast.Starred) for a in n.args)
        if f and f.node.name == "set_params" and isinstance(getattr(f, "owner", None) or getattr(thing, "owner", None), Obj):
            cls = thing.owner.cls  # scikit-learn's way to change what the constructor was given
            if isinstance(cls.start, Function) and not n.args:
                inner = [k for k in n.keywords if k.arg and "__" not in k.arg]
                self.fits(ast.copy_location(ast.Call(n.func, [], [*inner, ast.keyword(None, ast.Name("?", ast.Load()))]), n), cls.start, cls.node.name, cls, {})
            return
        given, double = {}, False
        for k in n.keywords:
            more = {k.arg: k.value} if k.arg else env.get(k.value.id) if isinstance(k.value, ast.Name) else None
            if isinstance(more, dict):
                given |= more
            else:
                double = True
        if f is None:
            if (n.args or given) and not starred:
                self.add(n, "position", f"{name}() takes no arguments")
            return
        a = f.node.args
        plain = [x.arg for x in [*a.posonlyargs, *a.args]][1 if f.bound or isinstance(thing, Class) else 0 :]
        only = [x.arg for x in a.kwonlyargs]
        trust = [hands_on(f.module, d) for d in f.node.decorator_list]
        sure, sure_order = all(t[0] for t in trust), all(t[0] and t[1] for t in trust)
        loose = set().union(*(t[2] for t in trust)) | {c.value for d in f.node.decorator_list for c in ast.walk(d) if isinstance(c, ast.Constant) and isinstance(c.value, str)}
        if not a.kwarg:
            for k, node in given.items():
                if k not in plain and k not in only and k not in loose and sure:
                    fresh = [p for p in [*plain, *only] if p not in given]
                    self.add(node, "argument", f"{name}({k}=)", said=words_about(f, k), now=near(k, fresh))
        if not a.vararg and len(n.args) > len(plain) and not starred and sure_order:
            self.add(n, "position", f"{name}() takes {len(plain) or 'no'} unnamed argument{'s' if len(plain) != 1 else ''}", now=("name them: " + ", ".join(only[:4])) if only else "")
        if not starred and not double and sure_order:
            must = plain[: len(plain) - len(a.defaults)][len(n.args) :] + [o for o, d in zip(only, a.kw_defaults) if d is None]
            lack = [m for m in must if m not in given]
            if lack:
                self.add(n, "needs", f"{name}() now needs {', '.join(lack)}")
        for k, v in [*zip(plain, n.args), *given.items()]:
            if isinstance(v, ast.Constant) and isinstance(v.value, str):
                ok = allowed(f.module.lib, thing, k)
                if ok is not None and v.value not in ok:
                    self.add(v, "value", f"{name}({k}={v.value!r})", now="accepts " + ", ".join(sorted(ok - {"deprecated", "warn"})) if ok else "no longer takes text")

    def lost(self, n, lib, full, got, wanted=None):
        last = wanted or full.split(".")[-1]
        start = isinstance(n, (ast.Import, ast.ImportFrom))
        new = [h for h in lib.homes.get(last, []) if h != (full if wanted else full.rpartition(".")[0])][:1]
        kind = "module" if wanted or (isinstance(n, ast.Import)) else "name"
        self.add(n, kind, full, said=got.said, now=f"{last} is in {new[0]}" if new else "", at_start=start)


# Decorators that hand the arguments on unchanged.
KNOWN_WRAPS = {"validate_params", "deprecated", "property", "staticmethod", "classmethod", "contextmanager", "lru_cache", "wraps",
               "abstractmethod", "available_if", "if_delegate_has_method", "_fit_context", "cached_property"}  # fmt: skip


def hands_on(module, node):
    """Read a decorator: (does it pass keywords on, does it pass unnamed arguments on, extra keywords it takes itself).

    When it can't be read, the answer is no, and nothing is reported about the arguments.
    """
    call = node.func if isinstance(node, ast.Call) else node
    if name_of(call).split(".")[-1] in KNOWN_WRAPS or name_of(call).endswith((".setter", ".getter")):
        return True, True, set()
    d = module.lib.lookup(module, call)
    if isinstance(d, Class) and isinstance(node, ast.Call):  # an object that is called with the function
        d = d.member("__call__")
    if not isinstance(d, Function):
        return False, False, set()
    inner = [x for x in ast.walk(d.node) if isinstance(x, ast.FunctionDef) and x is not d.node and (x.args.vararg or x.args.kwarg)]
    extra = {k.arg for k in node.keywords if k.arg} if isinstance(node, ast.Call) else set()
    order = bool(inner)
    for x in inner:
        if not (x.args.vararg and x.args.kwarg) or x.args.args:
            return False, False, set()
        extra |= {a.arg for a in x.args.kwonlyargs}
        for c in ast.walk(x):
            if isinstance(c, ast.Call) and any(k.arg is None and getattr(k.value, "id", "") == x.args.kwarg.arg for k in c.keywords):
                order &= any(isinstance(a, ast.Starred) and getattr(a.value, "id", "") == x.args.vararg.arg for a in c.args)
    return bool(inner), order, extra


def members(cls):
    out = []
    for c in cls.line[0]:
        if not isinstance(c, type):
            out += [n for n in c.own if not n.startswith("_")]
    return out


def near(name, options):
    """A likely new name. Only offered when the names share a word or look alike."""
    parts = {w for w in name.strip("_").split("_") if len(w) > 2}
    score = {o: difflib.SequenceMatcher(None, name, o).ratio() + 0.3 * bool(parts & set(o.split("_"))) for o in options}
    best = max(score, key=lambda o: (score[o], -len(o)), default=None)
    return f"perhaps {best}" if best and score[best] >= 0.78 else ""


def words_about(f, name):
    """The package's own warning about this argument, if the current release still has one."""
    for n in ast.walk(f.node):
        if isinstance(n, ast.Call) and name_of(n.func).endswith("warn"):
            t = " ".join(c.value for c in ast.walk(n) if isinstance(c, ast.Constant) and isinstance(c.value, str))
            if f"`{name}`" in t or f"'{name}'" in t:
                return " ".join(t.split())
    return ""


def check(source, libs):
    """All problems in one example, in line order."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            tree = ast.parse(source)
        except SyntaxError as e:
            return [Problem(e.lineno or 1, "syntax", "not valid Python 3: " + (e.msg or ""), at_start=True)]
        except ValueError as e:
            return [Problem(1, "syntax", f"can't be read: {e}", at_start=True)]
        c = Checker(libs)
        c.added = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store)}
        c.run(tree.body, {})
    return sorted(c.out, key=lambda p: (not p.at_start, p.line))


def uses(source, libs):
    """Does the example use any of these packages at all?"""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return True
    mods = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names] + [n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    return any(x.owns(m) for m in mods for x in libs)
