# Status

**State:** done.

**Tests, from a clean copy:** `uv run pytest` gives `12 passed in 7.15s`.

**Demo:** `uv run samplerot demo` (about 6 to 10 seconds, offline).

| Criterion | Evidence |
|---|---|
| 1. Lists what is missing, with file and line | 65 of 229 real examples flagged. `test_missing_modules_and_names`, `test_arguments`, `test_objects_are_followed`, `test_real_examples_match_the_study` |
| 2. Runs nothing | `test_nothing_is_ever_run`: an example and a library that would leave a file behind if run |
| 3. No false alarms on matching releases | 0 across 370 old and 504 current examples after fixes. On the first set-aside score there were 2 and 5, all in NetworkX |
| 4. Says which release and why | `test_history_gives_the_release_and_the_librarys_words`, demo page |
| 5. Silent when unsure | `test_nothing_is_said_when_it_is_not_certain`, `test_shadowed_names_are_dropped` |
| 6. Python, notebooks, Markdown | `test_markdown_and_notebooks_keep_their_places` |
| 7. Offline demo, one page | `test_demo_page_stands_alone`, `demo/index.html` |

## Known gaps

- The examples were never run, so the true number that fail isn't known. "Right" means checked against the source by the builder.
- NetworkX and scikit-image were scored again after their first score led to fixes. The README gives both.
- Changed defaults and results can't be seen. 2 of 40 unflagged scikit-learn examples read by hand should fail.
- mypy finds most of the same breakages. The gain here is fewer false alarms, the release history and the library's own words.
