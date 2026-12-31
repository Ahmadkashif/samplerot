"""Measure on the downloaded releases. Usage: bench.py <folder of packages> <results.json>

Nothing from any package is run. scikit-learn was used while building. networkx and scikit-image were set aside.
"""

import json
import re
import sys
from pathlib import Path

from samplerot.api import Library
from samplerot.check import check
from samplerot.history import timeline
from samplerot.package import files_of, open_package


def find(folder, start):
    return next(p for p in sorted(folder.iterdir()) if re.sub("[_-]", "-", p.name).startswith(re.sub("[_-]", "-", start)))


def examples(path, inside):
    return {k.split("/", 1)[1]: v for k, v in files_of(path).items() if k.split("/", 1)[1].startswith(inside) and k.endswith(".py")}


def score(old, new, inside):
    """Old examples on the old release and new ones on the new release should be clean. Old ones on the new release show the rot."""
    was, now = Library(*open_package(old)), Library(*open_package(new))
    a, b = examples(old, inside), examples(new, inside)
    found = {k: check(v, [now]) for k, v in a.items()}
    return {
        "from": was.version, "to": now.version, "old examples": len(a), "new examples": len(b),
        "old on old": {k: [p.what for p in r] for k, v in a.items() if (r := check(v, [was]))},
        "new on new": {k: [p.what for p in r] for k, v in b.items() if (r := check(v, [now]))},
        "flagged": sum(map(bool, found.values())),
        "at import": sum(any(p.at_start for p in r) for r in found.values()),
        "found": {k: [[p.line, p.kind, p.what] for p in r] for k, r in found.items() if r},
        "clean": sorted(k for k, r in found.items() if not r),
    }  # fmt: skip


if __name__ == "__main__":
    data, out = Path(sys.argv[1]), Path(sys.argv[2])
    res = {
        "networkx": score(find(data, "networkx-2.2"), find(data, "networkx-3.5"), "examples/"),
        "scikit-image": score(find(data, "scikit-image-0.14.0"), find(data, "scikit-image-0.25.2"), "doc/examples/"),
    }
    old, new = find(data, "scikit-learn-0.20.0.tar"), find(data, "scikit-learn-1.7.2.tar")
    wheels = sorted((p for p in data.glob("scikit_learn-*.whl")), key=lambda p: [int(x) for x in re.findall(r"\d+", p.name.split("-")[1])[:3]])
    libs = [Library(*open_package(w)) for w in wheels]
    more = [Library(*open_package(find(data, n))) for n in ("numpy-", "scipy-", "matplotlib-")]
    ex, fresh = examples(old, "examples/"), examples(new, "examples/")
    runs, _ = timeline(ex, libs)
    res["scikit-learn"] = {
        "old examples": len(ex), "new examples": len(fresh),
        "by release": {lib.version: sum(map(bool, r.values())) for lib, r in zip(libs, runs)},
        "at import": sum(any(p.at_start for p in r) for r in runs[-1].values()),
        "with numpy, scipy and matplotlib": sum(bool(check(v, [libs[-1], *more])) for v in ex.values()),
        "new on new": {k: [p.what for p in r] for k, v in fresh.items() if (r := check(v, [libs[-1], *more]))},
    }  # fmt: skip
    out.write_text(json.dumps(res, indent=1))
    for n, r in res.items():
        print(n, {k: v for k, v in r.items() if k not in ("found", "clean")})
