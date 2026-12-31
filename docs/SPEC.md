# samplerot: spec

**User:** someone who looks after tutorials or a docs folder and has to know what a new library release broke.

## Criteria

1. Given examples and a release, it lists each missing module, name, method or argument with file and line, import failures first.
2. It never runs or imports an example or a library.
3. On examples that match their own release, it reports no false alarms (scikit-learn, NetworkX and scikit-image, old and new).
4. Given several releases, it says which one each thing first went missing in, and quotes the library's warning if there is one.
5. It says nothing when the source can't settle a question.
6. It reads `.py`, `.ipynb` and Markdown, and reports the place in the original file.
7. The offline demo checks 229 real examples in under 60 seconds and writes one page.

## Out of scope

Running examples, fixing them, changed defaults or results, languages other than Python.
