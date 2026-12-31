# Data and licences

All packages came from PyPI (https://pypi.org) through its public JSON address and file host, one at a time, with `scripts/fetch.py`, on 2026-12-31. Each file's published SHA-256 checksum was checked. No package was installed or run.

| Package | Used for | Licence, as its own files state it | In this repo |
|---|---|---|---|
| scikit-learn 0.20.0 source, https://pypi.org/project/scikit-learn/0.20.0/ | 229 old examples | `COPYING`: "New BSD License" | The examples, in `src/samplerot/data/old-examples-0.20.0.tar.xz` |
| scikit-learn 1.7.2 wheel, https://pypi.org/project/scikit-learn/1.7.2/ | The release they are checked against | `COPYING`: "BSD 3-Clause License" | Its Python files without tests, in `src/samplerot/data/scikit-learn-1.7.2.tar.xz` |
| scikit-learn, 11 releases from 0.21.3 to 1.6.1, and the 0.20.0 wheel | When each thing went missing | same project and licence | No. Short warning texts are quoted in `study.json` |
| scikit-learn 1.7.2 source | 279 current examples, for false alarms | "BSD 3-Clause License" | No |
| NetworkX 2.2 and 3.5 source, https://pypi.org/project/networkx/ | Set-aside test | `LICENSE.txt`: "NetworkX is distributed with the 3-clause BSD license." | No |
| scikit-image 0.14.0 and 0.25.2 source, https://pypi.org/project/scikit-image/ | Set-aside test | `LICENSE.txt` (0.25.2): "License: BSD-3-Clause" | No |
| NumPy 2.3.3, SciPy 1.16.2, Matplotlib 3.10.6 wheels | The extra check of 77 examples | Only read on this machine | No |

scikit-learn's full licence text is in `src/samplerot/data/COPYING-scikit-learn`. Its copyright line reads "Copyright (c) 2007-2024 The scikit-learn developers." The 0.20.0 examples carry the line "Copyright (c) 2007-2018 The scikit-learn developers."

A few files hold code from other projects and name them inside: `_arff.py` (MIT), `_pprint.py` (Python's PSF licence), and one function in `model_selection/_split.py` under Apache 2.0, whose text is in `src/samplerot/data/LICENSE-APACHE-2.0`.

Changes made to the shipped files: tests and the bundled copies of other libraries (`sklearn/externals`, except `_arff.py`) were left out, compiled files are empty placeholders, and email addresses were removed from comment lines. The scikit-learn names are used only to say where the files come from. The project has not endorsed this tool.
