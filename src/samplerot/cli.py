"""samplerot: check examples against a library release, or against several to see when they broke."""

import argparse
import json
import sys
import warnings
from pathlib import Path

from . import page
from .api import Library
from .check import check, uses
from .history import timeline
from .package import open_package
from .sources import collect

DATA = Path(__file__).parent / "data"


def say(p):
    """One finding in plain words."""
    return {
        "syntax": p.what,
        "module": f"the module {p.what} is gone",
        "name": f"{p.what} is gone",
        "method": f"{p.what} is gone",
        "argument": f"{p.what.replace('(', ' no longer takes ', 1).rstrip('=)')}",
        "position": p.what,
        "needs": p.what,
        "value": f"{p.what} is no longer accepted",
    }[p.kind]


def load(names):
    return [Library(*open_package(n)) for n in names]


def cmd_check(a):
    libs = load(a.against)
    items = [x for x in collect(a.examples) if uses(x[1], libs)]
    found = [(name, src, where, check(src, libs)) for name, src, where in items]
    bad = sorted((x for x in found if x[3]), key=lambda x: (not x[3][0].at_start, -len(x[3]), x[0]))
    if a.json:
        print(json.dumps([{"example": n, "problems": [{"where": w(p.line), "kind": p.kind, "what": p.what, "said": p.said, "now": p.now, "at_import": p.at_start} for p in ps]} for n, _, w, ps in bad], indent=1))
        return bool(bad)
    title = ", ".join(f"{x.name} {x.version}".strip() for x in libs)
    print(f"{len(bad)} of {len(items)} examples use something that is not in {title}.")
    for name, _, where, ps in bad:
        print(f"\n{name}{'  (stops at an import)' if ps[0].at_start else ''}")
        for p in ps:
            print(f"  {where(p.line)}: {say(p)}")
            for note in (p.now, p.said):
                if note:
                    print(f"      {note[:300]}")
    if items:
        print("\nNothing was run. An example that isn't listed can still fail or give a different answer.")
    return bool(bad)


def cmd_history(a):
    libs = load(a.releases)
    ex = {n: s for n, s, _ in collect(a.examples) if uses(s, libs)}
    runs, causes = timeline(ex, libs)
    for lib, run in zip(libs, runs):
        n = sum(map(bool, run.values()))
        print(f"{lib.name} {lib.version:<14} {n:>4} of {len(ex)} broken  {'#' * round(40 * n / max(len(ex), 1))}")
    print()
    for what, c in sorted(causes.items(), key=lambda t: (-len(t[1]["examples"]), t[0])):
        if c["examples"]:
            print(f"{len(c['examples']):>3}  {what}   since {c['since']}")
            if c["said"] or c["now"]:
                print(f"       {(c['said'] or c['now'])[:300]}")
    return any(runs[-1].values())


def cmd_demo(a):
    study = json.loads((DATA / "study.json").read_text())
    lib = Library(*open_package(DATA / "scikit-learn-1.7.2.tar.xz"))
    old = {n.split("/", 1)[1]: s for n, s in files(DATA / "old-examples-0.20.0.tar.xz").items()}
    live = {n: check(s, [lib]) for n, s in old.items()}
    n = sum(map(bool, live.values()))
    print(f"{n} of {len(old)} examples from scikit-learn 0.20.0 (2018) no longer fit scikit-learn 1.7.2 (2025). Checked just now, by reading only.")
    print("Worst first, three of them:")
    for name, ps in sorted(live.items(), key=lambda x: (not (x[1] and x[1][0].at_start), -len(x[1])))[:3]:
        print(f"  {name}: line {ps[0].line}, {say(ps[0])}")
    kept = {e["name"] for e in study["examples"] if e["bad"][-1]}
    if kept != {k for k, v in live.items() if v}:
        print("Warning: this differs from the stored study.")
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page.build(study, old), encoding="utf-8")
    print(f"Page: {out}")
    return 0


def files(path):
    from .package import files_of

    return files_of(path)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="samplerot", description="Find which examples a library release has broken, without running them.")
    sub = ap.add_subparsers(required=True)
    c = sub.add_parser("check", help="check examples against one release")
    c.add_argument("examples", help="a .py, .ipynb or .md file, or a folder of them")
    c.add_argument("--against", action="append", required=True, metavar="PACKAGE", help="a wheel, a source archive, a folder, or the name of an installed package. Can be given more than once")
    c.add_argument("--json", action="store_true")
    c.set_defaults(run=cmd_check)
    h = sub.add_parser("history", help="check examples against several releases, oldest first")
    h.add_argument("examples")
    h.add_argument("--releases", nargs="+", required=True, metavar="PACKAGE")
    h.set_defaults(run=cmd_history)
    d = sub.add_parser("demo", help="check 229 real examples and write a page")
    d.add_argument("--out", default="demo/index.html")
    d.set_defaults(run=cmd_demo)
    a = ap.parse_args(argv)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)  # Python's remarks about the files being read
            return int(a.run(a))
    except (ValueError, OSError) as e:
        print(f"samplerot: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
