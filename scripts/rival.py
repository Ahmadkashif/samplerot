"""The strongest simple rival: mypy, a type checker, which also reads without running. Usage: rival.py <packages> <results.json>

Each library's source is unpacked into a folder of its own and only read. Run with: uv run --with mypy==1.18.2 python scripts/rival.py ...
"""

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from bench import examples, find
from samplerot.package import files_of, modules

CODES = "import-not-found|attr-defined|call-arg|syntax|misc|name-defined"


def mypy(package, ex, top):
    """{example: [messages]} for examples checked against one release."""
    with tempfile.TemporaryDirectory() as tmp:
        lib, work = Path(tmp, "lib"), Path(tmp, "work")
        for name, body in modules(files_of(package)).items():
            to = lib / name
            to.parent.mkdir(parents=True, exist_ok=True)
            to.write_text(body or "")
            if body is None:  # compiled: say that it holds anything
                stub = to.with_name(to.name.split(".")[0] + ".pyi")
                stub.write_text("from typing import Any\ndef __getattr__(name: str) -> Any: ...\n")
        work.mkdir()
        names = {}
        for i, (k, v) in enumerate(ex.items()):
            names[f"ex{i:03}.py"] = k
            (work / f"ex{i:03}.py").write_text(v)
        out = {}
        good = []
        for f, k in names.items():  # one file that can't be parsed would stop the whole run
            try:
                compile(ex[k], k, "exec", flags=0x400)
                good.append(f)
            except (SyntaxError, ValueError):
                out[k] = ["syntax"]
        got = subprocess.run(
            [sys.executable, "-m", "mypy", "--check-untyped-defs", "--follow-imports=silent", "--no-error-summary", "--show-error-codes", "--cache-dir", f"{tmp}/cache", "--python-version", "3.12", "--no-site-packages", *good],
            cwd=work, env={"MYPYPATH": str(lib), "PATH": "/usr/bin:/bin"}, capture_output=True, text=True,
        )  # fmt: skip
        for line in got.stdout.splitlines():
            m = re.match(rf"(ex\d+\.py):(\d+): error: (.*)\[({CODES})\]", line)
            if m and m[4] == "import-not-found" and f'"{top}' not in m[3]:
                continue  # another library, which isn't there to be read
            if m and (m[4] != "misc" or "syntax" in m[3].lower()):
                out.setdefault(names[m[1]], []).append(f"{m[2]}: {m[3].strip()}")
        if got.returncode not in (0, 1):
            print("mypy stopped:", (got.stdout + got.stderr)[-600:])
        return out


if __name__ == "__main__":
    data, out = Path(sys.argv[1]), {}
    for name, old, new, inside, top in (
        ("scikit-learn", "scikit-learn-0.20.0.tar", "scikit-learn-1.7.2.tar", "examples/", "sklearn"),
        ("networkx", "networkx-2.2", "networkx-3.5", "examples/", "networkx"),
        ("scikit-image", "scikit-image-0.14.0", "scikit-image-0.25.2", "doc/examples/", "skimage"),
    ):
        o, n = find(data, old), find(data, new)
        r = {"old on new": mypy(n, examples(o, inside), top), "new on new": mypy(n, examples(n, inside), top)}
        out[name] = r
        print(name, {k: len(v) for k, v in r.items()}, flush=True)
    Path(sys.argv[2]).write_text(json.dumps(out, indent=1))
