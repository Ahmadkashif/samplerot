import json
import re
import zipfile

import pytest

from samplerot.api import Library
from samplerot.check import check
from samplerot.cli import DATA, main
from samplerot.history import timeline
from samplerot.package import files_of, open_package
from samplerot.sources import collect

NEW = {
    "pond/__init__.py": "from ._core import *\nfrom . import tools\nfrom ._core import Duck, swim\n",
    "pond/_core.py": """
import functools
def same(f):
    @functools.wraps(f)
    def inner(*args, **kwargs):
        return f(*args, **kwargs)
    return inner
def renamed(f):
    @functools.wraps(f)
    def inner(*args, **kwargs):
        kwargs.update(zip("ab", args))
        return f(**kwargs)
    return inner
class Base:
    def __init__(self, *, size=1, mood='calm'):
        self.size = size
    def fit(self, X):
        self.found_ = 1
        return self
class Duck(Base):
    _parameter_constraints: dict = {"mood": [StrOptions({"calm", "loud"}), None]}
    def quack(self): pass
class Goose(Base):
    def honk(self): pass
@same
def swim(lake, *, speed=1): pass
@renamed
def dive(a, *, b=1): pass
@mystery
def odd(a): pass
""",
    "pond/tools.py": "def rake(leaves): pass\n",
    "pond/fast.cpython-312.so": None,
}
OLD = NEW | {
    "pond/_core.py": NEW["pond/_core.py"].replace("*, size=1", "size=1, weight=2").replace("    def quack", '''    @deprecated("waddle is going away, use quack")
    def waddle(self): pass
    def quack'''),
    "pond/shore.py": "def walk(): pass\n",
}  # fmt: skip


@pytest.fixture
def pond():
    return Library("pond", "2", NEW)


def what(src, *libs):
    return [p.what for p in check(src, libs)]


def test_missing_modules_and_names(pond):
    assert what("import pond.shore\nfrom pond.shore import walk\nfrom pond import frog\nimport pond\npond.heron()", pond) == ["pond.shore", "pond.shore", "pond.frog", "pond.heron"]


def test_arguments(pond):
    got = what("from pond import Duck, swim\nDuck(weight=3)\nDuck(1)\nswim()\nswim(1, 2)\nDuck(mood='angry')\nDuck().set_params", pond)
    assert got[:5] == ["Duck(weight=)", "Duck() takes no unnamed arguments", "swim() now needs lake", "swim() takes 1 unnamed argument", "Duck(mood='angry')"]


def test_objects_are_followed(pond):
    assert what("from pond import Duck\nd = Duck().fit([1])\nd.quack()\nd.found_\nd.waddle()", pond) == ["Duck.waddle"]
    assert what("import pond\nfor b in [pond.Duck(), pond.Goose()]:\n    b.fly()\n    b.honk()", pond) == ["Duck.fly"]


def test_nothing_is_said_when_it_is_not_certain(pond):
    quiet = """
import pond, pond.fast
from pond.fast import anything
from other import Duck as D
pond.odd(1, 2, zebra=3)
pond.dive(1, 2)
def f(d, **k):
    d.fly()
    pond.Duck(**k)
    pond.swim(*d)
g = pond.Duck()
g.note = 1
g.note
D().fly()
try:
    from pond import frog
except ImportError:
    frog = None
if pond.__version__ < '2':
    pond.heron()
pond = 3
pond.heron
"""
    assert what(quiet, pond) == []


def test_shadowed_names_are_dropped(pond):
    assert what("from pond import Duck\nd = Duck()\nd = open('x')\nd.fly()\ndef f(Duck):\n    Duck(weight=1)", pond) == []


def test_python_2_is_reported(pond):
    p = check("import pond\nprint 'hi'", [pond])
    assert p[0].kind == "syntax" and p[0].at_start


def test_history_gives_the_release_and_the_librarys_words(pond):
    old = Library("pond", "1", OLD)
    runs, causes = timeline({"a": "from pond import Duck\nDuck().waddle()"}, [old, pond])
    assert [bool(r["a"]) for r in runs] == [False, True]
    c = causes["Duck.waddle"]
    assert c["since"] == "2" and c["said"] == "waddle is going away, use quack"


def test_markdown_and_notebooks_keep_their_places(tmp_path, pond, capsys):
    (tmp_path / "a.md").write_text("# Hi\n\n```python\nimport pond\npond.heron()\n```\n\n```python\nhalf a (\n```\n")
    cells = [{"cell_type": "markdown", "source": "x"}, {"cell_type": "code", "source": ["%matplotlib inline\n", "import pond\n"]}, {"cell_type": "code", "source": "pond.heron()"}]
    (tmp_path / "b.ipynb").write_text(json.dumps({"cells": cells}))
    got = {n: [w(p.line) for p in check(s, [pond])] for n, s, w in collect(tmp_path)}
    assert got == {"a.md": ["line 5"], "b.ipynb": ["cell 3, line 1"]}


def test_nothing_is_ever_run(tmp_path, capsys):
    trap = f"open({str(tmp_path / 'ran')!r}, 'w').write('x')\n"
    (tmp_path / "ex.py").write_text(trap + "import trap\ntrap.gone()\n")
    with zipfile.ZipFile(tmp_path / "trap-1.0-py3-none-any.whl", "w") as z:
        z.writestr("trap/__init__.py", trap + "def here(): pass\n")
    assert main(["check", str(tmp_path / "ex.py"), "--against", str(tmp_path / "trap-1.0-py3-none-any.whl")]) == 1
    assert "trap.gone is gone" in capsys.readouterr().out
    assert not (tmp_path / "ran").exists()


def test_bad_input_is_explained(tmp_path, capsys):
    (tmp_path / "x.py").write_text("import a")
    assert main(["check", str(tmp_path / "x.py"), "--against", "no-such-package-here"]) == 2
    assert main(["check", str(tmp_path / "none"), "--against", str(tmp_path)]) == 2
    assert "Traceback" not in capsys.readouterr().err


def test_real_examples_match_the_study():
    study = json.loads((DATA / "study.json").read_text())
    lib = Library(*open_package(DATA / "scikit-learn-1.7.2.tar.xz"))
    old = {n.split("/", 1)[1]: s for n, s in files_of(DATA / "old-examples-0.20.0.tar.xz").items()}
    bad = {n for n, s in old.items() if check(s, [lib])}
    assert len(old) == 229 and len(bad) == 65
    assert bad == {e["name"] for e in study["examples"] if e["bad"][-1]}


def test_demo_page_stands_alone(tmp_path, capsys):
    assert main(["demo", "--out", str(tmp_path / "d.html")]) == 0
    page = (tmp_path / "d.html").read_text()
    assert "65 of 229" in capsys.readouterr().out
    assert "@@" not in page and not re.search(r"<link|\ssrc=|url\(|@import|fetch\(", page)
