"""Build the data that ships with the tool: the study, the old examples and the source text of scikit-learn 1.7.2.

Usage: study.py <packages> <results.json> <rival.json>. Email addresses are taken out of the comments.
"""

import io
import json
import re
import sys
import tarfile
import zipfile
from pathlib import Path

from bench import examples, find
from samplerot.api import Library
from samplerot.cli import say
from samplerot.history import timeline
from samplerot.package import open_package

OUT = Path("src/samplerot/data")
YEARS = {"0.20.0": 2018, "0.21.3": 2019, "0.22.2.post1": 2020, "0.23.2": 2020, "0.24.2": 2021, "1.0.2": 2021, "1.1.3": 2022, "1.2.2": 2023, "1.3.2": 2023, "1.4.2": 2024, "1.5.2": 2024, "1.6.1": 2025, "1.7.2": 2025}


def clean(body):
    return re.sub(r"\s*<?[\w.+-]+(?:@| at )[\w-]+(?:\.| dot )[\w.-]+>?", "", body) if "@" in body else body


def pack(to, items):
    with tarfile.open(to, "w:xz", preset=9) as t:
        for name, raw in sorted(items.items()):
            i = tarfile.TarInfo(name)
            i.size = len(raw)
            t.addfile(i, io.BytesIO(raw))


if __name__ == "__main__":
    data, res, rival = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()), json.loads(Path(sys.argv[3]).read_text())
    first = json.loads(Path("data/results_first.json").read_text())
    old, newest = find(data, "scikit-learn-0.20.0.tar"), next(data.glob("scikit_learn-1.7.2-*.whl"))
    comments = lambda s: "\n".join(clean(x) if x.lstrip().startswith("#") else x for x in s.split("\n"))  # noqa: E731
    ex = {k.removeprefix("examples/"): comments(v) for k, v in examples(old, "examples/").items()}
    pack(OUT / "old-examples-0.20.0.tar.xz", {f"examples/{k}": v.encode() for k, v in ex.items()})
    with zipfile.ZipFile(newest) as z:
        keep = {n: comments(z.read(n).decode()).encode() if n.endswith(".py") else b"" for n in z.namelist() if n.startswith("sklearn/") and "/tests/" not in n and n.endswith((".py", ".so"))}
        (OUT / "COPYING-scikit-learn").write_bytes(z.read(next(n for n in z.namelist() if n.endswith("licenses/COPYING"))))
    pack(OUT / "scikit-learn-1.7.2.tar.xz", keep)
    wheels = sorted(data.glob("scikit_learn-*.whl"), key=lambda p: [int(x) for x in re.findall(r"\d+", p.name.split("-")[1])[:3]])
    libs = [Library(*open_package(w)) for w in wheels]
    runs, causes = timeline(ex, libs)
    study = {
        "releases": [[x.version, YEARS[x.version]] for x in libs],
        "examples": [
            {"name": k, "bad": [int(bool(r[k])) for r in runs],
             "problems": [{"line": p.line, "say": say(p), "what": p.what, "start": p.at_start} for p in runs[-1][k]]}
            for k in sorted(ex)
        ],
        "causes": {w: {"kind": c["kind"], "since": c["since"], "said": c["said"], "now": c["now"], "n": len(c["examples"])} for w, c in causes.items() if c["examples"]},
        "with others": res["scikit-learn"]["with numpy, scipy and matplotlib"],
        "at import": {n: r["at import"] for n, r in res.items()},
        "scores": {n: {"old": r["old examples"], "new": r["new examples"], "flagged": r.get("flagged", sum(bool(x) for x in runs[-1].values())),
                       "first": first[n].get("flagged"), "alarms": len(r["new on new"]),
                       "mypy": len(rival[n]["old on new"]), "mypy alarms": len(rival[n]["new on new"])} for n, r in res.items()},
    }  # fmt: skip
    (OUT / "study.json").write_text(json.dumps(study, separators=(",", ":")))
    print(study["scores"], study["at import"], {p.name: p.stat().st_size for p in OUT.iterdir()})
