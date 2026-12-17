"""A damaged stackup file gives a StackupError with a useful text, never another exception."""
import copy
import glob
import os
import warnings
import xml.etree.ElementTree as ET

import pytest

from simstackup import StackupError, reader, writer

EXAMPLES = sorted(glob.glob(os.path.join(os.path.dirname(__file__), "..", "examples", "*.xml")))
VALUES = ["", "abc", "=", "=1/0", "=undefined", "=len(1)", "=9**9**9**9", "nan", "inf", "-1", "0.5", None]


def message(function, *args):
    """The text of the StackupError, or None if the function works. Every other exception fails the test."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            function(*args)
        except StackupError as e:
            assert str(e)
            return str(e)
    return None


@pytest.mark.parametrize("path", EXAMPLES, ids=[os.path.basename(p)[:2] for p in EXAMPLES])
def test_every_attribute_with_a_bad_value(path):
    """None: the attribute is missing."""
    root = ET.parse(path).getroot()
    seen = 0
    for i, element in enumerate(root.iter()):
        for key in element.attrib:
            for value in VALUES:
                damaged = copy.deepcopy(root)
                target = list(damaged.iter())[i]
                if value is None:
                    del target.attrib[key]
                else:
                    target.set(key, value)
                seen += message(reader.parse_substrate, damaged) is not None
                writer.validate_stackup(damaged)
    assert seen > 100


@pytest.mark.parametrize("path", EXAMPLES, ids=[os.path.basename(p)[:2] for p in EXAMPLES])
def test_every_element_missing(path):
    root = ET.parse(path).getroot()
    for i, parent in enumerate(root.iter()):
        for k in range(len(parent)):
            damaged = copy.deepcopy(root)
            target = list(damaged.iter())[i]
            target.remove(target[k])
            message(reader.parse_substrate, damaged)
            writer.validate_stackup(damaged)


def layer_problem(attributes):
    xml = f'''<Stackup schemaVersion="3.2"><Variables><Variable Name="h" Value="3" /></Variables>
    <Materials><Material Name="Cu" Type="Conductor" /></Materials><ELayers><Dielectrics /><Layers>
    <Layer Name="M1" Type="conductor" Material="Cu" Layer="8" {attributes} /></Layers></ELayers></Stackup>'''
    return message(reader.parse_substrate, ET.fromstring(xml))


@pytest.mark.parametrize("attributes, text", [
    ('Zmin="1"', '<Layer Name="M1">: attribute Zmax is missing'),
    ('Zmin="1" Zmax="high"', '<Layer Name="M1">: Zmax="high" is not a number'),
    ('Zmin="1" Zmax="h"', '<Layer Name="M1">: Zmax="h" is not a number. Did you mean "=h"?'),
    ('Zmin="1" Zmax="=h+w"', '<Layer Name="M1">: attribute Zmax="=h+w" references undefined variable "w"'),
    ('Zmin="1" Zmax="=h/0"', '<Layer Name="M1">: attribute Zmax="=h/0" is an invalid expression: '),
])
def test_the_text_names_the_place(attributes, text):
    assert layer_problem(attributes).startswith(text)


def test_files_that_are_no_stackup(tmp_path):
    assert "not found" in message(reader.read_substrate, str(tmp_path / "missing.xml"))
    path = tmp_path / "file.xml"
    path.write_text("<Stackup><Materials>", encoding="utf-8")
    assert "no valid XML" in message(reader.read_substrate, str(path))
    path.write_text("<html />", encoding="utf-8")
    assert "starts with <html>" in message(reader.read_substrate, str(path))


def test_unusable_override():
    root = ET.parse(EXAMPLES[2]).getroot()
    name = next(root.iter("Variable")).get("Name")
    assert "neither a number nor a text" in message(reader.parse_substrate, root, {name: None})
    assert "not defined" in message(reader.parse_substrate, root, {"no_such_name": 1})
