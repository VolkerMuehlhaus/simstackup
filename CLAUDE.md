# CLAUDE.md

simstackup reads, checks, edits and writes XML stackup files. Start with [README.md](README.md) and [doc/python_api.md](doc/python_api.md).

## Rules

- **Only Python's standard library**, no simulator, no GUI, no layout code.
- **Apache 2.0.** The code must stay free of GPL code from others. Only take over code from gds2palace, gds2openEMS and setupEM if its Git history shows no other authors than Volker Mühlhaus and Claude.
- **Every bad file gives a `StackupError`**, with a text that names the element. Never `print()` or `exit()`. `tests/test_bad_files.py` damages each attribute of the examples and checks this.
- **The format belongs to all users.** A change of the format needs a new `SUPPORTED_SCHEMA_VERSION`, the document, an example and a test.
- Simple, short wording in messages and documents, for RFIC designers.
- Add each change to [doc/CHANGES.md](doc/CHANGES.md).

## Relation to the other repositories

- Part of the separate next-generation work, see `../gds2sim`. The released packages gds2palace, gds2openEMS and setupEM keep their own copies of the reader and writer, and are not changed for simstackup.
- A fix in one of these copies must be carried over to this package by hand, and the other way round if the problem is also there. `tests/test_against_gds2palace.py` compares both readers for all stackup files of the neighbouring repositories.
- Private repository `volkermuehlhaus-claude/simstackup`, no upstream.

## Tests

```bash
/d/venv/gds2sim/Scripts/python.exe -m pytest        # about 20 s
```

simstackup is installed in `d:\venv\gds2sim` from this folder, never in `d:\venv\palace` or `d:\venv\openems`. The sketches of the examples are drawn by `examples/sketches.py` (needs matplotlib).
