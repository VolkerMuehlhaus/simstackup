"""The same stackup as with the reader of gds2palace, for every stackup file in the neighbouring repositories.

Runs only where the repository of gds2palace is next to this one. Its reader is loaded from there and not as the
installed gds2palace, which can be the stand-in of gds2sim and then uses simstackup itself.
SIMSTACKUP_COMPARE_READER names another util_stackup_reader.py, for instance of a gds2palace branch that is checked
out elsewhere and has the stackup format that simstackup reads.
"""
import glob
import importlib.util
import os
import warnings

import pytest

from simstackup import StackupError, reader

WORKSPACE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
REPOSITORIES = ["gds2palace_ihp_sg13g2", "openems_ihp_sg13g2", "setupEM", "chiplet_xml_composer"]
OLD_READER = os.environ.get("SIMSTACKUP_COMPARE_READER") or os.path.join(
    WORKSPACE, "gds2palace_ihp_sg13g2", "workflow", "gds2palace", "util_stackup_reader.py")

if not os.path.isfile(OLD_READER):
    pytest.skip("the repository gds2palace_ihp_sg13g2 is not next to this one", allow_module_level=True)

spec = importlib.util.spec_from_file_location("gds2palace_stackup_reader", OLD_READER)
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)

if old.SUPPORTED_SCHEMA_VERSION != reader.SUPPORTED_SCHEMA_VERSION:
    pytest.skip(f"the reader of gds2palace in {OLD_READER} has stackup format {old.SUPPORTED_SCHEMA_VERSION}, "
                f"simstackup {reader.SUPPORTED_SCHEMA_VERSION}: name one with SIMSTACKUP_COMPARE_READER",
                allow_module_level=True)


def stackup_files():
    files = []
    for repository in REPOSITORIES:
        for path in glob.glob(os.path.join(WORKSPACE, repository, "**", "*.xml"), recursive=True):
            with open(path, encoding="utf-8", errors="replace") as f:
                if "<Stackup" in f.read(100000):
                    files.append(os.path.normpath(path))
    return sorted(files)


def plain(value, seen=None):
    """An object of either reader as plain data: its class name and attributes. An object that came before is given
    by its number, because layers point at each other."""
    seen = {} if seen is None else seen
    if isinstance(value, reader.layer_key):
        return str(value)   # a text in the reader of gds2palace, a number that knows layer and datatype here
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (list, tuple, set)) and not hasattr(value, "__dict__"):
        return [plain(v, seen) for v in (sorted(value, key=str) if isinstance(value, set) else value)]
    if isinstance(value, dict):
        return [(plain(k, seen), plain(v, seen)) for k, v in value.items()]
    if id(value) in seen:
        return seen[id(value)]
    seen[id(value)] = len(seen)
    content = [plain(v, seen) for v in value] if isinstance(value, list) else None
    return [type(value).__name__, content, [(k, plain(v, seen)) for k, v in sorted(vars(value).items())]]


FILES = stackup_files()


@pytest.mark.parametrize("path", FILES, ids=[os.path.relpath(f, WORKSPACE).replace("\\", "/") for f in FILES])
def test_same_stackup(path, capsys):
    try:
        expected = plain(old.read_substrate(path))
    except SystemExit:
        expected = None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if expected is None:
            with pytest.raises(StackupError):
                reader.read_substrate(path)
        else:
            assert plain(reader.read_substrate(path)) == expected
