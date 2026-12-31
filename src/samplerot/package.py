"""Get a package's files from a wheel, a source archive, a folder or the installed copy. Nothing is imported or run."""

import importlib.metadata
import io
import re
import tarfile
import zipfile
from pathlib import Path, PurePosixPath

KEEP = (".py", ".pyi", ".pyx", ".so", ".pyd")


def files_of(path):
    """{path inside the package: text, or None for a compiled file}"""
    path = Path(path)
    out = {}
    if path.is_dir():
        for f in sorted(path.rglob("*")):
            if f.suffix in KEEP and f.is_file():
                out[f"{path.name}/{f.relative_to(path).as_posix()}"] = text(f.read_bytes()) if f.suffix in (".py", ".pyi") else None
    elif path.suffix in (".whl", ".zip"):
        with zipfile.ZipFile(path) as z:
            for i in z.infolist():
                if i.filename.endswith(KEEP):
                    out[i.filename] = text(z.read(i)) if i.filename.endswith((".py", ".pyi")) else None
    elif path.name.endswith((".tar.gz", ".tgz", ".tar.bz2", ".tar.xz")):
        with tarfile.open(path) as t:
            for i in t:
                if i.isfile() and i.name.endswith(KEEP):
                    out[i.name] = text(t.extractfile(i).read()) if i.name.endswith((".py", ".pyi")) else None
    else:
        raise ValueError(f"{path} is not a folder, a wheel or a source archive")
    return out


def text(raw):
    m = re.match(rb"(?:[^\n]*\n)?[ \t\f]*#.*?coding[:=][ \t]*([-\w.]+)", raw)
    try:
        return io.TextIOWrapper(io.BytesIO(raw), encoding=m[1].decode() if m else "utf-8-sig").read()
    except (UnicodeDecodeError, LookupError):
        return raw.decode("latin-1")


def open_package(what):
    """(name, version, {module file: text}) for a file, a folder, or the name of an installed package."""
    path = Path(what)
    if path.exists():
        files = files_of(path)
        m = re.match(r"(.+?)-(\d[^-]*?)(?:-.*\.whl|\.tar\..*|\.tgz|\.zip)$", path.name)
        name, version = (m[1].replace("_", "-"), m[2]) if m else (path.name, "")
    else:
        try:
            d = importlib.metadata.distribution(what)
        except importlib.metadata.PackageNotFoundError:
            raise ValueError(f"{what} is not a file, a folder or an installed package") from None
        name, version = d.metadata["Name"], d.version
        files = {str(f): text(Path(d.locate_file(f)).read_bytes()) if f.suffix in (".py", ".pyi") else None for f in d.files or [] if f.suffix in KEEP}
    return name, version, modules(files)


def modules(files):
    """Keep the importable packages: the shallowest folders that hold an __init__.py."""
    homes = {str(PurePosixPath(f).parent) for f in files if PurePosixPath(f).name == "__init__.py"}
    tops = [h for h in homes if str(PurePosixPath(h).parent) not in homes and PurePosixPath(h).name.isidentifier()]
    least = min((h.count("/") for h in tops), default=0)
    tops = [h for h in tops if h.count("/") == least and PurePosixPath(h).name not in ("tests", "test", "examples", "doc", "docs", "benchmarks", "tools")]
    out = {}
    for f, body in files.items():
        for h in tops:
            if f.startswith(h + "/"):
                rel = PurePosixPath(PurePosixPath(h).name, *PurePosixPath(f).parts[len(PurePosixPath(h).parts) :])
                out[str(rel)] = body
    if not out:
        raise ValueError("no Python package found in it")
    return out
