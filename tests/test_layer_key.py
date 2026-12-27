"""layernum of a stackup layer is a reader.layer_key: a whole number that knows its GDS layer number and datatype."""
import io
import json
import xml.etree.ElementTree as ET

import pytest

import simstackup
from simstackup import StackupError, reader
from simstackup.reader import layer_key

STACKUP = '''<Stackup schemaVersion="3.2">
  <Materials><Material Name="Cu" Type="Conductor" Conductivity="5e7" /></Materials>
  <ELayers LengthUnit="um">
    <Dielectrics>
      <Dielectric Name="Oxide" Material="AIR" Thickness="50" Boundary="301" BoundaryDatatype="5" />
      <Dielectric Name="Bulk" Material="AIR" Thickness="50" Boundary="302" />
      <Dielectric Name="Base" Material="AIR" Thickness="50" />
    </Dielectrics>
    <Layers>
      <Layer Name="Metal1" Type="conductor" Zmin="1" Zmax="2" Material="Cu" Layer="68" Datatype="20" />
      <Layer Name="Via1" Type="via" Zmin="2" Zmax="3" Material="Cu" Layer="68" Datatype="44" />
      <Layer Name="Zero" Type="conductor" Zmin="5" Zmax="6" Material="Cu" Layer="70" Datatype="0" />
      <Layer Name="Top" Type="conductor" Zmin="3" Zmax="4" Material="Cu" Layer="134" />
      <Layer Name="Both" Type="conductor" Zmin="7" Zmax="8" Material="Cu" Layer="311" />
    </Layers>
    <DerivedLayers>
      <DerivedLayer Name="Both" Layer="311" Operation="OR"><Operand Layer="69" Datatype="20" /><Operand Layer="134" /></DerivedLayer>
    </DerivedLayers>
  </ELayers>
</Stackup>'''


@pytest.fixture
def stackup():
  return reader.parse_substrate(ET.parse(io.StringIO(STACKUP)).getroot())


def test_number_and_datatype():
  plain, typed = layer_key(134), layer_key(68, 20)
  assert (plain.number, plain.datatype, plain.text) == (134, None, "134")
  assert (typed.number, typed.datatype, typed.text) == (68, 20, "68/20")
  assert repr(typed) == "layer_key(68, 20)" and repr(plain) == "layer_key(134)"
  assert simstackup.layer_key is layer_key


def test_is_a_whole_number():
  """What programs did with the layer number goes on: compare, sort, calculate, print, store."""
  plain, typed = layer_key(134), layer_key(68, 20)
  assert isinstance(plain, int) and plain == 134 and typed == 10006800020 and typed != 68
  assert int(plain) == 134 and str(plain) == "134" and f"{plain}" == "134" and "%d" % plain == "134"
  assert str(typed) == "10006800020" and int(str(typed)) == typed
  assert plain + 1000 == 1134 and type(plain + 1000) is int          # a layer number with an offset
  assert json.loads(json.dumps({"layer": typed, "all": [plain]})) == {"layer": 10006800020, "all": [134]}
  assert sorted([layer_key(134), layer_key(8), 30]) == [8, 30, 134]
  assert reader.split_layer_id(typed) == (68, 20) and reader.layer_text(typed) == "68/20"
  table = {typed: "a", plain: "b"}
  assert table[layer_key.of("68/20")] == "a" and table[134] == "b" and table[10006800020] == "a"
  assert len({typed, layer_key.of((68, 20)), 10006800020}) == 1


def test_equal_to_a_text_with_the_same_meaning():
  """layernum was a text: a comparison with a text gives what it gave."""
  plain, typed = layer_key(134), layer_key(68, 20)
  assert plain == "134" and "134" == plain and not plain != "134" and plain != "135"
  assert typed == "10006800020" and typed == "68/20" and typed != "68"
  assert plain != "Metal1" and plain != "" and plain != None   # noqa: E711
  assert "134" in [plain] and plain in ["8", "134"]
  assert layer_key(68) != layer_key(68, 0) and layer_key(68, 20) != layer_key(68, 44)


@pytest.mark.parametrize("value, expected", [
    (134, layer_key(134)), ("134", layer_key(134)), (134.0, layer_key(134)), (" 68 / 20 ", layer_key(68, 20)),
    ("68/20", layer_key(68, 20)), ((68, 20), layer_key(68, 20)), ([134, None], layer_key(134)),
    (10006800020, layer_key(68, 20)), ("10006800020", layer_key(68, 20)), (layer_key(5, 1), layer_key(5, 1)),
])
def test_of(value, expected):
  key = layer_key.of(value)
  assert type(key) is layer_key and key == expected and (key.number, key.datatype) == (expected.number, expected.datatype)


@pytest.mark.parametrize("value", ["Metal1", None, "68/", "68/x", -1, 1.5, (68, 20, 1), (68, 100000)])
def test_of_no_layer(value):
  with pytest.raises(StackupError, match="GDS layer"):
    layer_key.of(value)


def test_layers_of_a_stackup(stackup):
  _, dielectrics, layers = stackup
  metal1, top = layers.getbylayername("Metal1"), layers.getbylayername("Top")
  for value in [metal1.layernum, top.layernum, *layers.getlayernumbers()]:
    assert type(value) is layer_key
  assert (metal1.layernum.number, metal1.layernum.datatype, metal1.layernum.text) == (68, 20, "68/20")
  assert (top.layernum.number, top.layernum.datatype, top.layernum.text) == (134, None, "134")
  assert layers.getbylayername("Zero").layernum == layer_key(70, 0)
  assert metal1.layernum == "10006800020" and top.layernum == "134"       # as when it was a text
  assert "Layer=134" in str(top)
  assert layers.get_layer_datatypes()["Metal1"] == (68, 20) and layers.get_layer_datatypes()["Top"] == (134, None)

  oxide, bulk = dielectrics.get_by_name("Oxide"), dielectrics.get_by_name("Bulk")
  assert type(oxide.gdsboundary) is layer_key and oxide.gdsboundary == layer_key(301, 5)
  assert bulk.gdsboundary == 302 and dielectrics.get_by_name("Base").gdsboundary is None
  assert dielectrics.get_boundary_layers() == [10030100005, 302]

  derived = layers.derived_layers.getbylayernumber(311)
  assert type(derived.layernum) is layer_key and derived.layernum == 311
  assert derived.operands == [layer_key(69, 20), layer_key(134)] and type(derived.operands[0]) is layer_key
  assert layers.derived_layers.getlayernumbers() == [311] and "Layer=311" in str(derived)
  assert layers.derived_layers.getbylayernumber("311") is derived
  assert layers.derived_layers.getbylayernumber("no layer") is None
  assert layers.derived_layers.get_ordered() == [derived]


def test_find_a_layer(stackup):
  _, _, layers = stackup
  metal1, top = layers.getbylayername("Metal1"), layers.getbylayername("Top")
  for key in (134, "134", layer_key(134), (134, None)):
    assert layers.getbylayernumber(key) is top and layers.getallbylayernumber(key) == [top]
  for key in ("68/20", (68, 20), layer_key(68, 20), 10006800020, "10006800020", metal1.layernum):
    assert layers.getbylayernumber(key) is metal1 and layers.getallbylayernumber(key) == [metal1]
  # as before: the number alone doesn't find a layer with a Datatype, and what is no layer finds nothing
  for key in (68, "68", 999, "Metal1", None):
    assert layers.getbylayernumber(key) is None and layers.getallbylayernumber(key) is None
