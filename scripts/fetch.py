"""Download the releases used in the study from PyPI, one at a time, and check their published checksums."""

import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path

# (project, version, kind). A wheel is enough to read an API. Examples only come with the source package.
WANT = [("scikit-learn", v, "wheel") for v in ("0.20.0", "0.21.3", "0.22.2.post1", "0.23.2", "0.24.2", "1.0.2", "1.1.3", "1.2.2", "1.3.2", "1.4.2", "1.5.2", "1.6.1", "1.7.2")]
WANT += [("scikit-learn", "0.20.0", "source"), ("scikit-learn", "1.7.2", "source")]
# What the examples also import, as of the last scikit-learn release above.
WANT += [("numpy", "2.3.3", "wheel"), ("scipy", "1.16.2", "wheel"), ("matplotlib", "3.10.6", "wheel")]
WANT += [("networkx", "2.2", "source"), ("networkx", "3.5", "source"), ("scikit-image", "0.14.0", "source"), ("scikit-image", "0.25.2", "source")]


def get(url):
    time.sleep(1)
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "data-check/1.0"}), timeout=60).read()


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    known = {}
    for name, version, kind in WANT:
        info = known.setdefault(name, None) or json.loads(get(f"https://pypi.org/pypi/{name}/json"))
        known[name] = info
        files = info["releases"][version]
        if kind == "source":
            f = next(f for f in files if f["packagetype"] == "sdist")
        else:
            f = min((f for f in files if f["packagetype"] == "bdist_wheel" and "manylinux" in f["filename"] and "x86_64" in f["filename"]), key=lambda f: f["size"])
        to = out / f["filename"]
        if not to.exists():
            to.write_bytes(get(f["url"]))
        ok = hashlib.sha256(to.read_bytes()).hexdigest() == f["digests"]["sha256"]
        print(to.name, to.stat().st_size // 1000, "kB", "ok" if ok else "BAD CHECKSUM", flush=True)
