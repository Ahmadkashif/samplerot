# samplerot

Example code in old tutorials stops working as libraries change, and nobody is told. samplerot finds which examples use something a release no longer has, and says why, in the library's own words where it can.

It reads the examples and the library as text. It never runs or imports either one.

![The demo page: 229 examples as apples on a stall, 65 of them gone bad](demo/screenshot.png)

## Quick start

```sh
uv sync
uv run samplerot demo      # checks 229 real examples, writes demo/index.html
```

Then on your own files (`.py`, `.ipynb`, or Python blocks in `.md`):

```sh
uv run samplerot check docs/examples --against scikit_learn-1.7.2-cp313-cp313-manylinux.whl
uv run samplerot check README.md --against ./src/mylib --json
uv run samplerot history docs/examples --releases mylib-1.0.whl mylib-2.0.whl
```

`--against` takes a wheel, a source archive, a folder, or the name of an installed package. Give it more than once to check several libraries together. The exit code is 1 when something is missing, so it can stop a build.

```
model_selection/plot_cv_predict.py
  line 16: sklearn.datasets.load_boston is gone
      `load_boston` has been removed from scikit-learn since version 1.2. ...
```

## How it works

1. It parses the library's source and lists what it offers: modules, names, methods, arguments, and the text values an argument accepts, where the library writes those down.
2. It follows each example line by line, so it knows that `clf` is a `GridSearchCV` when `clf.fit` is called.
3. It reports a module, name, method or argument that is missing, unnamed arguments that are no longer allowed, arguments that are now required, and Python 2 code that won't parse.
4. If the text can't settle something, it says nothing. That covers compiled code, unknown decorators, and code inside `try: ... except ImportError`.
5. `history` finds the first release where each thing was missing, and quotes the warning the release before it gave.

Examples that stop at an import are listed first. No AI model is used.

## Measured results

Every old example was compared with a much newer release of its library. Nothing was run.

| Library and span | Old examples flagged | Imports alone | mypy 1.18.2 | False alarms on current examples | mypy false alarms |
|---|---|---|---|---|---|
| scikit-learn 0.20.0 to 1.7.2 (used while building) | 65 of 229 | 38 | 65, 53 right | 0 of 279 | 14 of 279 |
| NetworkX 2.2 to 3.5 (set aside) | 13 of 51 | 5 | 18, 15 right | 0 of 84 | 6 of 84 |
| scikit-image 0.14.0 to 0.25.2 (set aside) | 44 of 90 | 25 | 45, 36 right | 0 of 141 | 21 of 141 |

- **The set-aside libraries were scored more than once.** The first score is the fair one: 56 flagged, 54 right, and 5 of 84 current NetworkX examples flagged wrongly. I then fixed those faults and let the reader follow one more kind of decorator, which found 3 more broken scikit-image examples. The table shows the result after that.
- "Right" means I compared each cause with the newer release's source. I did not run the examples.
- **mypy is the strongest simple rival.** It also reads without running and finds most of the same breakages. It flags working code more often. In NetworkX it found two breakages this tool doesn't, both calls that only existed in Python 2.
- One flag on a current scikit-learn example is a real bug, so it isn't counted as a false alarm: `approximate_nearest_neighbors.py` in 1.7.2 still passes `n_iter` to `TSNE`, which that release removed.
- With NumPy 2.3.3, SciPy 1.16.2 and Matplotlib 3.10.6 checked too, 77 of the 229 scikit-learn examples are flagged.
- Age says little by itself. All 229 examples are the same age, and 164 use nothing that was found missing.

**What it misses.** I read a random 40 of the unflagged scikit-learn examples and found 2 that should fail because of scikit-learn: one uses a renamed attribute on an object from a list, and one gets a pandas table where it used to get an array. I read 40 unflagged examples from the two set-aside libraries and found 1, which the later fix now catches. This was my own reading, and I may have missed some.

To repeat it (about 200 MB of downloads):

```sh
uv run python scripts/fetch.py data/pkg
uv run python scripts/bench.py data/pkg data/results.json
uv run --with mypy==1.18.2 python scripts/rival.py data/pkg data/rival.json
```

## Limits

- An example that isn't listed can still fail or give a different answer. Only a real run can show that.
- It can't see changed defaults, changed return types, or changes inside compiled code.
- Values are checked only where a library lists them in scikit-learn's style.
- Objects are followed through simple assignments, loops and chained calls, not through your own functions or data structures.
- "First missing in" means among the releases you gave it.
- In Markdown, only fenced Python blocks that parse by themselves are read. A Python 2 block in Markdown is skipped, not reported.

## Data sources

The demo ships scikit-learn's 0.20.0 examples and the Python source text of scikit-learn 1.7.2, both under the BSD 3-clause licence. See [DATA_LICENSES.md](DATA_LICENSES.md).

The code is under the MIT licence.
