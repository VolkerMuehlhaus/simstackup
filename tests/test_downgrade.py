"""Downgrade of a stackup to an older format (schemaVersion): downgrade_stackup(), downgrade_file() and the command
stackup_downgrade.
"""
import glob
import io
import os
import warnings
import xml.etree.ElementTree as ET

import pytest

import simstackup
from simstackup import StackupError, downgrade, reader, writer

EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "examples")
FILES = sorted(glob.glob(os.path.join(EXAMPLES, "0*.xml")))
VERSIONS = downgrade.DOWNGRADE_VERSIONS


def example(number):
  return next(f for f in FILES if os.path.basename(f).startswith(number))


def tree_of(text):
  return ET.ElementTree(ET.parse(io.StringIO(text), parser=reader.comment_preserving_parser()).getroot())


def flat(pairs):
  """The numbers of a list of pairs in one list: pytest.approx() takes no list of pairs."""
  return [number for pair in pairs for number in pair]


def heights(stackup):
  _, dielectrics, layers = stackup
  values = {("D", d.name): (d.zmin, d.zmax) for d in dielectrics.dielectrics}
  values.update({("L", m.name): (m.zmin, m.zmax) for m in layers.metals})
  return values


# -------------------- every example to every format --------------------

@pytest.mark.parametrize("version", VERSIONS)
@pytest.mark.parametrize("filename", FILES, ids=os.path.basename)
def test_examples_to_every_version(filename, version, tmp_path):
  """The new file needs no newer format than asked for, has nothing an older reader doesn't know of the newer
     formats, reads without a warning, and what is still in it has the same heights and materials."""
  before = simstackup.read_substrate(filename)
  new_file = str(tmp_path / "new.xml")
  notes = simstackup.downgrade_file(filename, new_file, version)

  root = writer.load_stackup_tree(new_file).getroot()
  target = reader.parse_schema_version(version)
  assert reader.parse_schema_version(writer.required_schema_version(root)) <= target
  assert reader.parse_schema_version(root.get("schemaVersion")) <= target
  assert all(isinstance(note, str) and note for note in notes)

  with warnings.catch_warnings():
    warnings.simplefilter("error")
    after = simstackup.read_substrate(new_file)

  old, new = heights(before), heights(after)
  assert new
  for key, (zmin, zmax) in new.items():
    assert zmin == pytest.approx(old[key][0], abs=1e-9) and zmax == pytest.approx(old[key][1], abs=1e-9)
  for material in after[0].materials:
    original = before[0].get_by_name(material.name)
    assert material.sigma == pytest.approx(original.sigma) and material.Rs == pytest.approx(original.Rs)
    assert material.eps == original.eps
    if material.thermaltable is not None:
      assert flat(material.thermaltable.points) == pytest.approx(flat(original.thermaltable.points))


@pytest.mark.parametrize("number", ["02", "03", "04", "06"])
def test_same_stackup_as_the_legacy_example(number, tmp_path):
  """Examples 02, 03, 04 and 06 describe the stackup of example 01: in format 2.0 they have its heights."""
  new_file = str(tmp_path / "new.xml")
  simstackup.downgrade_file(example(number), new_file, "2.0")
  legacy, new = heights(simstackup.read_substrate(example("01"))), heights(simstackup.read_substrate(new_file))
  for key, (zmin, zmax) in legacy.items():
    assert new[key] == pytest.approx((zmin, zmax), abs=1e-9)

  root = writer.load_stackup_tree(new_file).getroot()
  dielectrics = root.iter("Dielectric")
  assert [el.get("Name") for el in dielectrics] == ["AIR", "Passive", "SiO2", "EPI", "Substrate"]
  assert all(set(el.attrib) == {"Name", "Material", "Thickness"} for el in root.iter("Dielectric"))
  assert not any(value.startswith("=") for el in root.iter() for value in el.attrib.values())
  assert root.find("Variables") is None and root.find(".//DerivedLayers") is None
  assert root.find(".//Substrate").get("Offset") == "0"


def test_no_change_needed(tmp_path):
  tree = writer.load_stackup_tree(example("01"))
  before = ET.tostring(tree.getroot())
  assert simstackup.downgrade_stackup(tree, "3.1") == []
  assert ET.tostring(tree.getroot()) == before


def test_comments_are_kept(tmp_path):
  new_file = str(tmp_path / "new.xml")
  simstackup.downgrade_file(example("06"), new_file, "2.0")
  text = open(new_file, encoding="utf-8").read()
  assert "XML stackup format example 6" in simstackup.read_file_description(new_file)
  assert "Downgraded from schemaVersion 4.0 to 2.0" in text
  assert "require gds2palace util_stackup_reader.py" not in text
  # again: one comment about the downgrade, not two
  again = str(tmp_path / "again.xml")
  simstackup.downgrade_file(example("06"), new_file, "3.2")
  simstackup.downgrade_file(new_file, again, "2.0")
  assert open(again, encoding="utf-8").read().count(downgrade.DOWNGRADE_COMMENT_PREFIX) == 1


# -------------------- format 4.0 --------------------

STACKUP_40 = '''<Stackup schemaVersion="4.0" Simulators="FEM_EM">
  <Variables><Variable Name="t" Value="25" /></Variables>
  <Tables>
    <Table Name="k_Si" TemperatureUnit="C">
      <Point Temperature="=t" Value="83" /><Point Temperature="126.85" Value="60" />
    </Table>
  </Tables>
  <Materials>
    <Material Name="Oxide" Type="Dielectric" Permittivity="4.1" ThermalConductivity="1.1" />
    <Material Name="Cu" Type="Conductor" Conductivity="5e7" ThermalConductivity="400" TC1="4e-3" TNom="25" TMin="-40" TMax="125" />
    <Material Name="Film" Type="Resistor" Rs="25" TC1="-1e-3" TC2="2e-6" TNom="25" TMin="-40" TMax="125" />
    <Material Name="Si" Type="Semiconductor" Permittivity="11.9" ThermalConductivityTable="k_Si" />
  </Materials>
  <ELayers LengthUnit="um">
    <Dielectrics>
      <Dielectric Name="Oxide" Material="Oxide" Thickness="50" />
    </Dielectrics>
    <Layers>
      <Layer Name="M_A" Type="conductor" Zmin="20" Zmax="21" Material="Cu" Layer="10" />
      <Layer Name="FILM" Type="sheet" Zmin="10" Zmax="10" Material="Film" Layer="11" />
      <!-- the body of the film, for heat -->
      <Layer Name="FILM_BODY" Type="thermal" Zmin="10" Zmax="10.5" Material="Cu" Layer="11" />
      <Layer Name="ON_BODY" Type="conductor" Reference="FILM_BODY" Zmin="0" Zmax="1" Material="Cu" Layer="12" />
    </Layers>
  </ELayers>
</Stackup>'''


def test_format_40_to_32():
  tree = tree_of(STACKUP_40)
  notes = simstackup.downgrade_stackup(tree, "3.2")
  root = tree.getroot()
  assert root.get("schemaVersion") == "3.2" and root.get("Simulators") is None
  assert not writer.format_40_features_used(root)

  materials, _, layers = reader.parse_substrate(root)
  assert materials.get_by_name("Cu").sigma == 5e7 and materials.get_by_name("Film").Rs == 25
  # the table in kelvin, also the point that is an expression
  assert flat(materials.get_by_name("Si").thermaltable.points) == pytest.approx([298.15, 83, 400.0, 60])
  assert root.find(".//Point").get("Temperature") == "=(t)+273.15"
  # the thermal-only layer is gone with its comment, the layer on it keeps its height
  assert layers.getbylayername("FILM_BODY") is None
  assert (layers.getbylayername("ON_BODY").zmin, layers.getbylayername("ON_BODY").zmax) == (10.5, 11.5)
  assert "the body of the film" not in ET.tostring(root, encoding="unicode")
  assert any(note.startswith("WARNING:") and "FILM_BODY" in note for note in notes)


def test_temperature():
  tree = tree_of(STACKUP_40)
  notes = simstackup.downgrade_stackup(tree, "3.2", temperature=125)
  materials, _, _ = reader.parse_substrate(tree.getroot())
  assert materials.get_by_name("Cu").sigma == pytest.approx(5e7 / 1.4)
  assert materials.get_by_name("Film").Rs == pytest.approx(25 * (1 - 0.1 + 2e-6 * 1e4))
  assert any("125 degC" in note for note in notes)

  notes = simstackup.downgrade_stackup(tree_of(STACKUP_40), "3.2", temperature=150)
  assert any(note.startswith("WARNING:") and "outside the valid range" in note for note in notes)


def test_thermal_model_keeps_the_thermal_layers():
  tree = tree_of(STACKUP_40)
  notes = simstackup.downgrade_stackup(tree, "2.0", thermal=True)
  _, _, layers = reader.parse_substrate(tree.getroot())
  body = layers.getbylayername("FILM_BODY")
  assert body.is_metal and not body.is_thermal and (body.zmin, body.zmax) == (10, 10.5)
  assert any("FILM_BODY" in note and "FILM" in note for note in notes)


# -------------------- format 3.2 --------------------

STACKUP_32 = '''<Stackup schemaVersion="3.2">
  <Variables><Variable Name="h" Value="200" Min="100" Max="300" Description="die height in um" /></Variables>
  <Materials>
    <Material Name="Mold" Type="Dielectric" Permittivity="3.6" ThermalConductivity="0.9" ThermalConductivity.z="0.3" />
    <Material Name="Board" Type="Dielectric" Permittivity="4.4" ThermalConductivity.xy="0.8" ThermalConductivity.z="0.25" />
    <Material Name="Silicon" Type="Semiconductor" Permittivity="11.9" />
    <Material Name="Cu" Type="Conductor" Conductivity="5e7" />
  </Materials>
  <ELayers LengthUnit="um">
    <Dielectrics>
      <Dielectric Name="Mold" Material="Mold" Zmin="0" Zmax="400" Boundary="301" BoundaryDatatype="5" Priority="-1" />
      <Dielectric Name="Die" Material="Silicon" Zmin="0" Zmax="=h" Boundary="302" />
      <Dielectric Name="Board" Reference="Mold" ReferenceEdge="Bottom" Material="Board" Zmin="-100" Zmax="0" />
    </Dielectrics>
    <Layers>
      <Layer Name="Metal" Type="conductor" Reference="Die" Zmin="0" Zmax="3" Material="Cu" Layer="68" Datatype="20" />
      <Layer Name="Pad" Type="conductor" Reference="Die" Zmin="0" Zmax="3" Material="Cu" Layer="69" Priority="1" />
    </Layers>
  </ELayers>
</Stackup>'''


def test_format_32_to_31():
  tree = tree_of(STACKUP_32)
  notes = simstackup.downgrade_stackup(tree, "3.1")
  root = tree.getroot()
  assert writer.required_schema_version(root) == "3.1"
  assert set(root.find(".//Variable").attrib) == {"Name", "Value"}

  materials, _, layers = reader.parse_substrate(root)
  assert materials.get_by_name("Mold").thermalcond == 0.9      # the value for all directions
  assert materials.get_by_name("Board").thermalcond == 0.25    # without one: the vertical value
  assert not any(material.thermal_is_directional() for material in materials.materials)
  assert layers.getbylayername("Metal").datatype is None and layers.getbylayername("Metal").layernum == "68"

  warning_text = " ".join(note for note in notes if note.startswith("WARNING:"))
  for word in ('"Mold"', '"Board"', '"Die" and "Mold" overlap', "Datatype 20", "BoundaryDatatype 5", '"Pad"'):
    assert word in warning_text


def test_dielectrics_that_are_no_plain_stack():
  """Overlapping dielectrics can't be written with a Thickness each: Zmin and Zmax, and a warning."""
  tree = tree_of(STACKUP_32)
  before = heights(reader.parse_substrate(tree.getroot()))
  notes = simstackup.downgrade_stackup(tree, "2.0")
  root = tree.getroot()
  assert writer.required_schema_version(root) == "2.0"
  assert all("Thickness" not in el.attrib and "Reference" not in el.attrib for el in root.iter("Dielectric"))
  after = heights(reader.parse_substrate(root))
  assert list(after) == list(before) and flat(after.values()) == pytest.approx(flat(before.values()))
  assert any(note.startswith("WARNING:") and "no plain stack" in note for note in notes)


# -------------------- variables --------------------

def test_values_of_variables():
  tree = tree_of('''<Stackup schemaVersion="3.1">
  <Variables>
    <Variable Name="n" Value="126" />
    <Variable Name="color" Value="001234" Type="string" />
    <Variable Name="third" Value="=0.1+0.2" />
  </Variables>
  <Materials><Material Name="Cu" Type="Conductor" Conductivity="=5.8*10**7" Color="=color" /></Materials>
  <ELayers LengthUnit="um">
    <Dielectrics><Dielectric Name="Oxide" Material="AIR" Thickness="=third*100" /></Dielectrics>
    <Layers><Layer Name="M" Type="conductor" Zmin="=third" Zmax="=2*third" Material="Cu" Layer="=n" /></Layers>
  </ELayers>
</Stackup>''')
  simstackup.downgrade_stackup(tree, "3.0")
  root = tree.getroot()
  assert root.find(".//Layer").attrib == {"Name": "M", "Type": "conductor", "Zmin": "0.3", "Zmax": "0.6",
                                          "Material": "Cu", "Layer": "126"}
  assert root.find(".//Material").get("Color") == "001234" and root.find(".//Material").get("Conductivity") == "58000000"
  assert root.find(".//Dielectric").get("Thickness") == "30"


# -------------------- errors and the command --------------------

def test_errors(tmp_path):
  with pytest.raises(StackupError, match="use one of 2.0, 3.0, 3.1, 3.2"):
    simstackup.downgrade_stackup(writer.load_stackup_tree(example("06")), "4.0")
  with pytest.raises(StackupError, match="not found"):
    simstackup.downgrade_file(str(tmp_path / "missing.xml"), str(tmp_path / "new.xml"), "2.0")
  bad = tmp_path / "bad.xml"
  bad.write_text('<Stackup schemaVersion="4.0"><Materials><Material Type="Conductor" /></Materials></Stackup>')
  with pytest.raises(StackupError, match="Name"):
    simstackup.downgrade_file(str(bad), str(tmp_path / "new.xml"), "2.0")
  assert not (tmp_path / "new.xml").exists()


def test_command(tmp_path, capsys):
  source = tmp_path / "stackup.xml"
  source.write_text(open(example("06"), encoding="utf-8").read(), encoding="utf-8")
  assert downgrade.main([str(source), "3.0"]) == 0
  new_file = tmp_path / "stackup_schemaVersion3.0.xml"
  assert writer.load_stackup_tree(str(new_file)).getroot().get("schemaVersion") == "3.0"
  output = capsys.readouterr().out
  assert "Variables replaced by their values" in output and str(new_file) in output

  assert downgrade.main([str(tmp_path / "missing.xml"), "2.0"]) == 1
  assert "not found" in capsys.readouterr().err
