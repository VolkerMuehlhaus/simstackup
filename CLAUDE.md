# CLAUDE.md

simstackup reads, checks, edits and writes XML stackup files. Start with [README.md](README.md) and [doc/python_api.md](doc/python_api.md).

## Rules

- **Only Python's standard library**, no simulator, no GUI, no layout code.
- **Apache 2.0.** The code must stay free of GPL code from others. Only take over code from gds2palace, gds2openEMS and setupEM if its Git history shows no other authors than Volker Mühlhaus and Claude.
- **Every bad file gives a `StackupError`**, with a text that names the element. Never `print()` or `exit()`. `tests/test_bad_files.py` damages each attribute of the examples and checks this.
- **The format belongs to all users.** A change of the format needs a new `SUPPORTED_SCHEMA_VERSION`, the document, an example and a test.
- Simple, short wording in messages and documents, for RFIC designers.
- Add each change to [doc/CHANGES.md](doc/CHANGES.md).

## Relation to other repositories

gds2palace, gds2openEMS and setupEM have their own copies of the reader and writer. A fix in one of them is carried over to this package by hand, and the other way round if the problem is also there. `tests/test_against_gds2palace.py` compares both readers for all stackup files of these repositories, if they are next to this one.

## Tests

```
python -m pytest        # about 20 s
```

The sketches of the examples are drawn by `examples/sketches.py` (needs matplotlib).
