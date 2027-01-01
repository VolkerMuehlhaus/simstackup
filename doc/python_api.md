# Python API

For programmers and AI agents that use simstackup. The file format itself is described in [XML_stackup_format.md](XML_stackup_format.md).

There are two ways to work with a file:

| | Reader | Writer |
|---|---|---|
| Module | `simstackup.reader` | `simstackup.writer` |
| Works with | the calculated stackup: objects with numbers | the XML tree as it is in the file |
| Use it to | build a simulation model | check, edit and save a file |
| On a problem | raises `StackupError` at the first one | `validate_stackup()` returns a list of all |

The most used functions are also in `simstackup` itself: `read_substrate`, `parse_substrate`, `read_file_description`, `load_stackup_tree`, `new_stackup_tree`, `save_stackup_tree`, `validate_stackup`.

## Reading

```python
import simstackup

materials, dielectrics, layers = simstackup.read_substrate("stackup.xml")

metal = layers.getbylayernumber(134)                   # by GDS layer number
print(metal.name, metal.zmin, metal.zmax, metal.is_via)
print(materials.get_by_name(metal.material).sigma)     # S/m
```

All heights are final numbers: variables, expressions, references between layers and the substrate offset are already applied.

`parse_substrate(root)` does the same for an XML tree in memory, for example after an edit.

### Other values for Variables

```python
simstackup.read_substrate("stackup.xml", variable_overrides={"total_thickness": 300, "table_choice": "Si_b"})
```

Each name must be a `<Variable>` of the file, and the value must be in its allowed range. Otherwise there is a `StackupError`.

### What you get

**Materials** (`stackup_materials_list`): `.materials`, `.eps_max`, `.get_by_name(name)` (upper and lower case don't matter). Each material has:

| Attribute | Meaning |
|---|---|
| `name`, `type`, `color` | type in capital letters, e.g. `"CONDUCTOR"` |
| `eps`, `tand` | permittivity, loss tangent |
| `sigma` | conductivity in S/m |
| `Rs` | sheet resistance in ohm |
| `density` | density |
| `thermalcond`, `thermaltable` | thermal conductivity: a number, or a table over temperature |
| `thermal_xyz` | thermal conductivity for x, y and z, each a number or a table |
| `tc1`, `tc2`, `tnom`, `tmin`, `tmax`, `has_temperature_coefficients` | temperature coefficients (1/K, 1/K²) and their temperatures in °C |
| `sigma_at(T)`, `Rs_at(T)`, `outside_valid_range(T)` | values at a temperature in °C |

`materials.at_temperature(T)` gives the materials at a model temperature in °C: copies of those with temperature coefficients, with `sigma` and `Rs` at that temperature. `materials.temperature_lines(T)` gives the lines your program should show about it; a line that starts with `WARNING:` says that the temperature is outside the range of the data.

**Dielectrics** (`dielectric_layers_list`): `.dielectrics`, `.get_by_name(name)`, `.get_boundary_layers()`. Each dielectric has `name`, `material`, `zmin`, `zmax`, `thickness`, `priority`, `gdsboundary` (the layer with its outline, a `layer_key`, or `None`) and `metals_inside`.

**Layers** (`metal_layers_list`): the drawn layers, also vias, sheets and dielectric bricks. `.metals`, `.getbylayernumber(n)`, `.getbylayername(name)`, `.getlayernumbers()`, `.getallplanarmetals()`. Each layer has:

| Attribute | Meaning |
|---|---|
| `name`, `material`, `priority` | |
| `layernum` | identifies the layer: a `layer_key`, see below |
| `gds_layernum`, `datatype` | what is read from the layout, as in the file (`gds_layernum` is a text) |
| `zmin`, `zmax`, `thickness` | height |
| `is_metal`, `is_via`, `is_sheet`, `is_dielectric`, `is_thermal` | what it is; `is_thermal`: a layer of thermal models only |
| `above`, `below` | the neighbouring layers |

`layers.without_thermal_layers()` is the list of an EM model, without the thermal-only layers. `layers.simulators` is the list of kinds of simulation the file is made for (`FDTD`, `FEM_EM`, `MOM`, `FEM_thermal`), or `None`; `reader.simulator_note(layers, kind)` gives the warning for a model of another kind, or `None`.

**Derived layers** are in `layers.derived_layers`: the definitions only. simstackup reads no layout, so your program calculates the shapes. `get_ordered()` gives them in an order in which each one can be calculated. `layernum` and each entry of `operands` is a `layer_key`.

### Which layer: `layer_key`

A layer of the layout is a GDS layer number and a datatype. `layernum` holds both: it is a `layer_key`, a whole number that knows its two parts.

```python
metal = layers.getbylayername("Metal1")
key = metal.layernum
print(key.number, key.datatype)        # 68 20; datatype None: the layer is read from the datatypes of the model
print(key.text)                        # 68/20, or 134 for a layer without a Datatype

polygons = {metal.layernum: [] for metal in layers.metals}     # a key of a dictionary
if polygon_layer == metal.layernum:                            # no int() or str() needed
    ...
```

`simstackup.layer_key.of(x)` makes one from what your program has: a number (`134`), a text (`"134"`, `"68/20"`) or a pair (`(68, 20)`). `getbylayernumber()` takes all of these too:

```python
layers.getbylayernumber(134)
layers.getbylayernumber("68/20")
layers.getbylayernumber((68, 20))
```

As a number, a layer without a `Datatype` is its GDS layer number (`134`). A layer with a `Datatype` is a longer number that holds both: 68/20 is `10006800020`. So `int(key)`, `str(key)`, sorting, and storing it in a file work as with any number.

A layer without a `Datatype` is not equal to the same number with a datatype, also not with datatype 0.

### Good to know

- **`layernum` was a text** (`"134"`) in the first test version of simstackup (0.1.0b1), and still is in gds2palace's stackup reader. Programs written for that keep working: `int(layernum)` and `str(layernum)` give what they gave, and `layernum == "134"` is true. One thing differs: as the key of a dictionary or in a set, the text `"134"` no longer finds it; use the number or the `layer_key` there. `"Layer " + layernum` needs `str(layernum)`.
- **`Material="PEC"` is an ideal conductor** and not in the list of materials: `materials.get_by_name("PEC")` gives `None`. Your program must look for the name, `reader.PEC_MATERIAL_NAME`.
- **`AIR` is always there.** If the file has no material with this name, the reader adds it.

## Errors and warnings

`StackupError` is the only exception for a bad file, also if the file is missing or is no XML. It is a `ValueError`. Its text is written for the user of your program:

```python
try:
    stackup = simstackup.read_substrate(path)
except simstackup.StackupError as e:
    show_message(str(e))
```

`StackupWarning` is a normal Python warning. It says that something in the file has no effect: an unknown attribute, often a typing error, or a newer format. Python prints it. To show it in your program:

```python
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    stackup = simstackup.read_substrate(path)
for w in caught:
    show_message(str(w.message))
```

`parse_substrate()` gives no warnings.

## Checking, editing and writing

```python
from simstackup import writer

tree = writer.load_stackup_tree("stackup.xml")          # or writer.new_stackup_tree()
root = tree.getroot()

writer.add_material(root, Name="Copper", Type="Conductor", Conductivity="5.8e7")
problems = writer.validate_stackup(root)                # a list of texts, empty if all is well
if not problems:
    writer.save_stackup_tree(tree, "stackup.xml")
```

The tree is a normal `xml.etree.ElementTree`. For each section of the file there are three functions: `get_..._element(root)`, `add_...(root, **attributes)` and `remove_...(root, element)`. Attributes that are `None` or empty are not written.

| More functions | |
|---|---|
| `move_dielectric()`, `reorder_layers()` | change the order |
| `get_operand_layers()`, `set_operands()` | the operands of a derived layer |
| `add_point()`, `remove_point()` | the points of a table |
| `set_substrate_offset()` | the substrate offset |
| `stamp_header_comments()` | write name of the program, description and date to the top of the file |
| `get_file_description()`, `get_last_changed()` | read them |
| `find_reserved_material_definitions()` | a note if the file defines `PEC` itself, which has no effect |

### What saving changes

`save_stackup_tree()` writes the whole file again. Comments are kept. In addition, it

- raises `schemaVersion` if the content needs it, and never lowers it
- adds a comment with the version of gds2palace's reader that the file needs
- sorts the `<Layer>` elements by height and the points of a table by temperature

## Writing an older format

A program with an older stackup reader can't use a file in a newer format. `downgrade_file()` writes the file in an older format (`schemaVersion`): `"3.2"`, `"3.1"`, `"3.0"` or `"2.0"`. Take `"2.0"` if you don't know what the other program reads.

```python
notes = simstackup.downgrade_file("stackup.xml", "stackup_2.0.xml", "2.0")
for note in notes:
    print(note)
```

The same from the command line. Without a name for the new file, it is `stackup_schemaVersion2.0.xml`:

```
stackup_downgrade stackup.xml 2.0
```

The original file is not changed. The notes say what was done. A note that starts with `WARNING:` names something that the older format can't describe, so the new file no longer has it.

| In the file | Written for an older format | From |
|---|---|---|
| `Simulators` | removed | 3.2 and older |
| Table temperatures in °C | changed to kelvin | 3.2 and older |
| Temperature coefficients | removed. `Conductivity` and `Rs` stay as they are, the values at the nominal temperature | 3.2 and older |
| Thermal-only layers | removed, with a warning | 3.2 and older |
| Allowed values of Variables | removed | 3.1 and older |
| Thermal conductivity per direction | one value, with a warning: the one for all directions, else the vertical one | 3.1 and older |
| `Datatype`, `Priority` | removed, with a warning | 3.1 and older |
| Variables and expressions | replaced by their values | 3.0 and older |
| `Reference` | replaced by heights: `Zmin` and `Zmax` for layers, a `Thickness` for each dielectric from top to bottom | 2.0 |
| Derived layers | removed, with a warning: these shapes must be drawn in the layout | 2.0 |

Two options, both also for the command (`--temperature 85`, `--thermal`):

- `temperature=85` writes `Conductivity` and `Rs` at 85 °C, from the temperature coefficients.
- `thermal=True` is for a thermal model: the thermal-only layers are kept and written as conductors.

Comments are kept, also those about something that was removed. A comment at the top says that the file was downgraded.

`downgrade_stackup(tree, "2.0")` does the same for a tree from `load_stackup_tree()`. It changes the tree and returns the notes.

## Names

The names of functions and classes are those of gds2palace's stackup reader and setupEM's stackup writer, so that programs can change over easily. "Substrate" in `read_substrate` means the whole stackup, and `metal_layer` is any drawn layer.
