"""Thermal conductivity per direction: ThermalConductivity.xy / .z and ThermalConductivityTable.xy / .z."""
import pytest

from simstackup import StackupError, reader

TABLES = '''
  <Tables>
    <Table Name="k_lat"><Point Temperature="300" Value="200" /><Point Temperature="400" Value="150" /></Table>
    <Table Name="k_vert"><Point Temperature="250" Value="120" /><Point Temperature="350" Value="100" /></Table>
  </Tables>'''


def read_material(tmp_path, attributes, variables=''):
    xml = f'''<?xml version="1.0" encoding="UTF-8"?>
<Stackup schemaVersion="3.2">
  <Variables>{variables}</Variables>{TABLES}
  <Materials>
    <Material Name="M" Type="Dielectric" Permittivity="4" {attributes} />
  </Materials>
  <ELayers LengthUnit="um">
    <Dielectrics><Dielectric Name="D" Material="M" Thickness="10" /></Dielectrics>
    <Layers></Layers>
  </ELayers>
</Stackup>'''
    path = tmp_path / 'stackup.xml'
    path.write_text(xml, encoding='utf-8')
    materials, _, _ = reader.read_substrate(str(path))
    return materials.get_by_name('M')


def described(material):
    return [str(spec) for spec in material.thermal_xyz]


def test_plain_value_is_used_in_all_directions(tmp_path):
    m = read_material(tmp_path, 'ThermalConductivity="1.4"')
    assert described(m) == ['1.4', '1.4', '1.4']
    assert not m.thermal_is_directional()
    assert m.thermalcond == 1.4


def test_lateral_and_vertical_override_the_plain_value(tmp_path):
    m = read_material(tmp_path, 'ThermalConductivity="1.4" ThermalConductivity.z="0.3"')
    assert described(m) == ['1.4', '1.4', '0.3']
    m = read_material(tmp_path, 'ThermalConductivity.xy="0.9" ThermalConductivity.z="0.3"')
    assert described(m) == ['0.9', '0.9', '0.3']
    assert m.thermal_is_directional()
    assert m.thermal_description() == 'xy 0.9, z 0.3'
    assert m.thermalcond == 0          # what an older reader sees


def test_direction_beats_the_plain_table_and_the_other_way(tmp_path):
    m = read_material(tmp_path, 'ThermalConductivityTable="k_lat" ThermalConductivity.z="0.3"')
    assert described(m) == ['table k_lat', 'table k_lat', '0.3']
    assert m.thermal_xyz[0].table.points == [(300, 200), (400, 150)]
    m = read_material(tmp_path, 'ThermalConductivity="1.4" ThermalConductivityTable.z="k_vert"')
    assert described(m) == ['1.4', '1.4', 'table k_vert']
    assert m.thermal_xyz[2].table.name == 'k_vert'


def test_expressions_and_empty_attributes(tmp_path):
    m = read_material(tmp_path, 'ThermalConductivity="1.4" ThermalConductivity.z="=k_z * 2" ThermalConductivity.xy=""',
                      variables='<Variable Name="k_z" Value="0.15" />')
    assert described(m) == ['1.4', '1.4', '0.3']


def test_equal_directions_are_not_directional(tmp_path):
    m = read_material(tmp_path, 'ThermalConductivity.xy="2" ThermalConductivity.z="2"')
    assert not m.thermal_is_directional()


@pytest.mark.parametrize('attributes', [
    'ThermalConductivity.z="1" ThermalConductivityTable.z="k_vert"',   # constant and table, same direction
    'ThermalConductivity.x="1"',                                       # only .xy and .z
    'Permittivity.z="3"',                                              # only thermal conductivity
])
def test_unsupported_attributes_stop(tmp_path, attributes):
    with pytest.raises(StackupError):
        read_material(tmp_path, attributes)
