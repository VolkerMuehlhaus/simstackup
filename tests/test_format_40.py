"""Stackup format 4.0 (stackup reader 1.12.0): temperature coefficients of metals and resistors, the kinds of
simulation a stackup is made for (Simulators), the temperature unit of thermal conductivity tables and layers for
thermal models only. Reading, and saving with the writer.
"""
import os
import warnings
import xml.etree.ElementTree as ET

import pytest

from simstackup import StackupError, StackupWarning, reader, writer

STACKUP = '''<?xml version="1.0" encoding="UTF-8"?>
<Stackup schemaVersion="4.0" {simulators}>
  <Tables>
    <Table Name="k_Si" {table_unit}>{points}</Table>
  </Tables>
  <Materials>
    <Material Name="Oxide" Type="Dielectric" Permittivity="4.1" ThermalConductivity="1.1" />
    <Material Name="Si" Type="Semiconductor" Permittivity="11.9" ThermalConductivityTable="k_Si" />
    <Material Name="Cu" Type="Conductor" Conductivity="5e7" ThermalConductivity="400" {cu_tc} />
    <Material Name="Film" Type="Resistor" Rs="25" TC1="-1e-3" TC2="2e-6" TNom="25" TMin="-40" TMax="125" />
    <Material Name="Poly" Type="Conductor" ThermalConductivity="{poly_k}" />
  </Materials>
  <ELayers LengthUnit="um">
    <Dielectrics>
      <Dielectric Name="Oxide" Material="Oxide" Zmin="0" Zmax="50" Boundary="301" />
    </Dielectrics>
    <Layers>
      <Layer Name="M_A" Type="conductor" Zmin="20" Zmax="21" Material="Cu" Layer="10" />
      <Layer Name="FILM" Type="sheet" Zmin="10" Zmax="10" Material="Film" Layer="11" />
      <Layer Name="FILM_BODY" Type="{body_type}" Zmin="10" Zmax="{body_zmax}" Material="{body_material}" Layer="11" />
      <Layer Name="HEAT_ONLY" Type="thermal" Zmin="25" Zmax="26" Material="Poly" Layer="14" />
      <Layer Name="BOTTOM" Type="sheet" Zmin="0" Zmax="0" Material="PEC" Layer="13" />
    </Layers>
  </ELayers>
</Stackup>'''

CU_TC = 'TC1="3.5e-3" TNom="25" TMin="-40" TMax="125"'
# one test curve, in kelvin and in degC (298.15 K = 25 degC); only the conversion matters, not the values
KELVIN = '<Point Temperature="298.15" Value="83.01" /><Point Temperature="400" Value="60" />'
CELSIUS = '<Point Temperature="25" Value="83.01" /><Point Temperature="126.85" Value="60" />'


def text(cu_tc=CU_TC, simulators="", table_unit="", points=KELVIN, body_type="thermal", body_zmax="10.5",
         body_material="Poly", poly_k="20"):
    return STACKUP.format(cu_tc=cu_tc, simulators=simulators, table_unit=table_unit, points=points,
                          body_type=body_type, body_zmax=body_zmax, body_material=body_material, poly_k=poly_k)


def parse(**changes):
    return reader.parse_substrate(ET.fromstring(text(**changes)))


def read(tmp_path, **changes):
    path = tmp_path / "stackup.xml"
    path.write_text(text(**changes), encoding="utf-8")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = reader.read_substrate(str(path))
    return result, [str(w.message) for w in caught if issubclass(w.category, StackupWarning)]


def test_schema_version_4_0_is_known():
    assert reader.SUPPORTED_SCHEMA_VERSION == "4.0"


def test_the_new_attributes_are_known(tmp_path):
    _, caught = read(tmp_path, simulators='Simulators="FEM_EM FDTD"', table_unit='TemperatureUnit="C"',
                     points=CELSIUS)
    assert caught == []


# ---------------- temperature coefficients ----------------

def test_values_at_a_temperature():
    materials, _, _ = parse()
    cu, film, oxide = (materials.get_by_name(n) for n in ("Cu", "Film", "Oxide"))
    assert cu.sigma_at(25) == pytest.approx(5e7)
    assert cu.sigma_at(125) == pytest.approx(5e7 / (1 + 3.5e-3 * 100))
    assert film.Rs_at(125) == pytest.approx(25 * (1 - 1e-3 * 100 + 2e-6 * 100 ** 2))
    assert film.Rs_at(-40) == pytest.approx(25 * (1 + 1e-3 * 65 + 2e-6 * 65 ** 2))
    assert oxide.temperature_factor(125) == 1.0 and not oxide.has_temperature_coefficients


def test_at_temperature_copies_the_materials():
    materials, _, _ = parse()
    hot = materials.at_temperature(85)
    assert hot is not materials
    assert hot.get_by_name("Cu").sigma == pytest.approx(5e7 / (1 + 3.5e-3 * 60))
    assert hot.get_by_name("Film").Rs == pytest.approx(25 * (1 - 1e-3 * 60 + 2e-6 * 60 ** 2))
    assert materials.get_by_name("Cu").sigma == 5e7        # the stackup's own values stay
    assert hot.get_by_name("Oxide") is materials.get_by_name("Oxide")
    assert hot.eps_max == materials.eps_max
    assert materials.temperature_lines(85) == [
        "Temperature 85 degC: conductivity and Rs from the temperature coefficients of Cu, Film"]


def test_outside_the_valid_range_is_a_warning_line():
    materials, _, _ = parse()
    assert materials.at_temperature(150).get_by_name("Cu").sigma == pytest.approx(5e7 / (1 + 3.5e-3 * 125))
    lines = materials.temperature_lines(150)
    assert len(lines) == 2
    assert lines[1] == ("WARNING: temperature 150 degC is outside the valid range of the temperature coefficients "
                        "of Cu (-40 to 125 degC), Film (-40 to 125 degC); the values are extrapolated")


def test_without_coefficients_the_list_stays():
    materials, _, _ = parse(cu_tc="")
    materials.materials = [m for m in materials.materials if m.name != "Film"]
    assert materials.at_temperature(85) is materials
    assert materials.temperature_lines(85) == []


@pytest.mark.parametrize("cu_tc, message", [
    ('TC1="3.5e-3"', "need TNom, TMin and TMax"),
    ('TC1="3.5e-3" TNom="25" TMin="-40"', "missing: TMax"),
    ('TNom="25" TMin="-40" TMax="125"', "without TC1 or TC2"),
    ('TC1="3.5e-3" TNom="150" TMin="-40" TMax="125"', "TNom=150 between them"),
    ('TC1="-0.02" TNom="25" TMin="-40" TMax="125"', "resistance of 0 or below"),
    ('TC1="abc" TNom="25" TMin="-40" TMax="125"', "Cu"),
])
def test_wrong_coefficients_are_an_error(cu_tc, message):
    with pytest.raises(StackupError, match=message):
        parse(cu_tc=cu_tc)


def test_coefficients_only_on_conductor_and_resistor():
    xml = text(cu_tc="").replace('Permittivity="4.1" ThermalConductivity="1.1"',
                                 'Permittivity="4.1" ThermalConductivity="1.1" TC1="1e-3" TNom="25" TMin="-40" TMax="125"')
    with pytest.raises(StackupError, match="Conductor and Resistor materials only"):
        reader.parse_substrate(ET.fromstring(xml))


# ---------------- Simulators ----------------

def test_simulators(tmp_path):
    _, _, metals = parse(simulators='Simulators="fem_em, FDTD"')
    assert metals.simulators == ["FEM_EM", "FDTD"]                     # spelled as the format does
    for simulator in ("FEM_EM", "palace", "elmer", "FDTD", "openEMS"):
        assert reader.simulator_note(metals, simulator) is None
    note = reader.simulator_note(metals, "elmer_thermal")
    assert "made for FEM (EM), FDTD, not for FEM (thermal) models" in note
    assert reader.simulator_note(metals, "FEM_thermal") == note
    assert metals.without_thermal_layers().simulators == ["FEM_EM", "FDTD"]
    _, _, metals = parse(simulators='Simulators="FEM_thermal"')
    assert "made for FEM (thermal), not for FDTD models" in reader.simulator_note(metals, "openems")
    (_, _, metals), caught = read(tmp_path, simulators='Simulators="mom FEM_EM"')   # MoM: for solvers of other tools
    assert metals.simulators == ["MOM", "FEM_EM"] and caught == []
    assert reader.simulator_note(metals, "palace") is None
    assert "made for MoM, FEM (EM), not for FDTD models" in reader.simulator_note(metals, "openems")
    _, _, metals = parse()
    assert metals.simulators is None and reader.simulator_note(metals, "FEM_EM") is None


def test_an_unknown_kind_is_a_warning_of_read_substrate_only(tmp_path):
    (_, _, metals), caught = read(tmp_path, simulators='Simulators="FEM_EM palace"')   # a simulator, not a kind
    assert metals.simulators == ["FEM_EM", "palace"]
    assert any('unknown kind of simulation "palace"' in message for message in caught)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        parse(simulators='Simulators="FEM_EM palace"')                 # parse_substrate() gives no warnings


# ---------------- TemperatureUnit of tables ----------------

def table(**changes):
    materials, _, _ = parse(**changes)
    return materials.get_by_name("Si").thermaltable


def test_without_unit_the_points_are_kelvin():
    t = table()
    assert t.temperature_unit == "K"
    assert t.points == [(298.15, 83.01), (400.0, 60.0)]


@pytest.mark.parametrize("unit", ["C", "c"])
def test_celsius_points_are_converted_to_kelvin(unit):
    t = table(table_unit=f'TemperatureUnit="{unit}"', points=CELSIUS)
    assert t.temperature_unit == "C"
    assert [T for T, _ in t.points] == pytest.approx([298.15, 400.0])


def test_explicit_kelvin():
    assert table(table_unit='TemperatureUnit="K"').points == [(298.15, 83.01), (400.0, 60.0)]


def test_unknown_unit_is_an_error():
    with pytest.raises(StackupError, match='TemperatureUnit="F"'):
        table(table_unit='TemperatureUnit="F"', points=CELSIUS)


# ---------------- thermal-only layers ----------------

def test_the_reader_knows_thermal_only_layers():
    _, _, metals = parse()
    body, heat_only, film = (metals.getbylayername(n) for n in ("FILM_BODY", "HEAT_ONLY", "FILM"))
    assert body.is_thermal and heat_only.is_thermal and not film.is_thermal
    assert body.is_metal and not body.is_via and not body.is_sheet          # a body like a conductor
    assert body.thickness == pytest.approx(0.5)
    assert body not in film.above and not body.above and not body.below
    assert body not in metals.orphan_layers and heat_only not in metals.orphan_layers
    assert 14 in metals.getlayernumbers()
    em = metals.without_thermal_layers()
    assert [m.name for m in em.metals] == [m.name for m in metals.metals if m.name not in ("FILM_BODY", "HEAT_ONLY")]
    assert em.getbylayername("FILM") is film and em.getbylayername("HEAT_ONLY") is None
    assert em.getallbylayernumber(11) == [film] and em.getbylayernumber(14) is None
    assert len(metals.metals) == 5                                          # the list itself is unchanged


def test_a_stackup_without_thermal_only_layers_is_its_own_em_list():
    _, _, metals = parse(body_type="conductor")
    metals.metals.remove(metals.getbylayername("HEAT_ONLY"))
    assert metals.without_thermal_layers() is metals


@pytest.mark.parametrize("change", [
    {"body_zmax": "10"},                    # a thermal-only layer is a volume
    {"body_material": "Film"},              # with a thermal conductivity
    {"body_material": "Unknown"},
    {"poly_k": "0"},
])
def test_a_wrong_thermal_only_layer_is_an_error(change):
    with pytest.raises(StackupError):
        parse(**change)


# ---------------- writer ----------------

def test_the_writer_knows_format_40():
    root = ET.fromstring(text(simulators='Simulators="FEM_EM"', table_unit='TemperatureUnit="C"', points=CELSIUS))
    assert writer.required_schema_version(root) == "4.0"
    assert writer.format_40_features_used(root) == [
        "thermal-only layers", "temperature coefficients", "Simulators", "table temperatures in degC"]
    assert writer.validate_stackup(root) == []


@pytest.mark.parametrize("cu_tc, message", [
    ('TC1="3.5e-3"', "need TNom, TMin and TMax"),
    ('TNom="25" TMin="-40" TMax="125"', "without TC1 or TC2"),
    ('TC1="3.5e-3" TNom="150" TMin="-40" TMax="125"', "TNom between them"),
    ('TC1="-0.02" TNom="25" TMin="-40" TMax="125"', "resistance of 0 or below"),
])
def test_the_writer_checks_the_coefficients(cu_tc, message):
    problems = writer.validate_stackup(ET.fromstring(text(cu_tc=cu_tc)))
    assert any(message in problem for problem in problems), problems


def test_the_writer_checks_the_table_unit():
    problems = writer.validate_stackup(ET.fromstring(text(table_unit='TemperatureUnit="F"')))
    assert any("TemperatureUnit='F'" in problem for problem in problems), problems


def test_saving_raises_the_version_and_stamps(tmp_path):
    xml = text(cu_tc="", body_type="conductor").replace('schemaVersion="4.0"', 'schemaVersion="3.0"')
    xml = xml.replace('Type="thermal"', 'Type="conductor"').replace(' TC1="-1e-3" TC2="2e-6" TNom="25" TMin="-40" '
                                                                    'TMax="125"', "")
    path = tmp_path / "stackup.xml"
    path.write_text(xml, encoding="utf-8")
    tree = writer.load_stackup_tree(str(path))
    assert writer.required_schema_version(tree.getroot()) != "4.0"
    tree.getroot().find("Materials/Material[@Name='Cu']").set("TC1", "3.5e-3")
    for attr, value in (("TNom", "25"), ("TMin", "-40"), ("TMax", "125")):
        tree.getroot().find("Materials/Material[@Name='Cu']").set(attr, value)
    writer.save_stackup_tree(tree, str(path))
    saved = path.read_text(encoding="utf-8")
    assert 'schemaVersion="4.0"' in saved
    assert ("Stackup format 4.0 features used (temperature coefficients) require gds2palace util_stackup_reader.py "
            "version 1.12.0 or newer") in saved
    reader.read_substrate(str(path))


EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "examples")


def test_example_06_is_example_04_with_the_features_of_40():
    file_04 = os.path.join(EXAMPLES, "04_full_featureset_schemaVersion3.1.xml")
    file_06 = os.path.join(EXAMPLES, "06_temperature_coefficients_and_simulators_schemaVersion4.0.xml")
    for choice in ("Si_vs_T_IHP", "Si_vs_T_literature"):
        materials_04, dielectrics_04, layers_04 = reader.read_substrate(file_04, {"thermal_table_choice": choice})
        materials_06, dielectrics_06, layers_06 = reader.read_substrate(file_06, {"thermal_table_choice": choice})
        assert [(d.name, d.zmin, d.zmax) for d in dielectrics_06.dielectrics] == \
               [(d.name, d.zmin, d.zmax) for d in dielectrics_04.dielectrics]
        assert [(m.name, m.zmin, m.zmax) for m in layers_06.without_thermal_layers().metals] == \
               [(m.name, m.zmin, m.zmax) for m in layers_04.metals]
        points_04 = materials_04.get_by_name("Substrate").thermaltable.points
        points_06 = materials_06.get_by_name("Substrate").thermaltable.points
        assert [v for p in points_06 for v in p] == pytest.approx([v for p in points_04 for v in p])
    assert layers_06.simulators == ["FEM_EM", "FEM_thermal"]
    assert [m.name for m in layers_06.metals if m.is_thermal] == ["HEAT_TRANSISTOR"]
    assert materials_06.get_by_name("TopMetal2").sigma_at(125) == pytest.approx(30.3e6 / (1 + 0.0038 * (125 - 27)))
    assert materials_06.get_by_name("RHIGH").Rs_at(125) == pytest.approx(1360 * (1 - 2.3e-3 * 98 + 2.1e-6 * 98 ** 2))
    assert reader.simulator_note(layers_06, "FDTD").startswith("WARNING:")
