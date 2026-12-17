"""The example files: they read, pass the checks, and stay the same stackup when they are saved."""
import glob
import os
import warnings
import xml.etree.ElementTree as ET

import pytest

import simstackup
from simstackup import writer

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = sorted(glob.glob(os.path.join(HERE, "..", "examples", "*.xml"))) + [
    os.path.join(HERE, "..", "doc", "variables_example.xml")]


def resolved(path):
    """Everything that a simulation uses, as text."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        materials, dielectrics, layers = simstackup.read_substrate(path)
    return ([str(m) for m in materials.materials], [str(d) for d in dielectrics.dielectrics],
            [str(m) for m in layers.metals], [str(d) for d in layers.derived_layers.derived_layers])


@pytest.mark.parametrize("path", FILES, ids=os.path.basename)
def test_example(path, tmp_path):
    before = resolved(path)
    tree = writer.load_stackup_tree(path)
    assert writer.validate_stackup(tree.getroot()) == []
    saved = str(tmp_path / "saved.xml")
    writer.save_stackup_tree(tree, saved)
    assert [sorted(part) for part in resolved(saved)] == [sorted(part) for part in before]


def test_points_of_a_table_are_saved_in_order(tmp_path):
    tree = writer.new_stackup_tree()
    table = writer.add_table(tree.getroot(), Name="k")
    for temperature in (400, 300, 350):
        writer.add_point(table, Temperature=temperature, Value=1)
    path = str(tmp_path / "table.xml")
    writer.save_stackup_tree(tree, path)
    assert [p.get("Temperature") for p in ET.parse(path).getroot().iter("Point")] == ["300", "350", "400"]
