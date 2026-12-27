# simstackup

Read, check, edit and write XML stackup files: the layers and materials of a chip process for EM and thermal simulation.

A stackup file describes what a field solver must know about a process: the dielectrics, the metal and via layers with their GDSII layer numbers and heights, and the electrical and thermal data of the materials. The format comes from [gds2palace](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2) and [gds2openEMS](https://github.com/VolkerMuehlhaus/gds2openEMS), which use it for the open-source PDKs of IHP. With this package, other simulation tools can use the same files.

**In development.** The interface can still change before version 1.0.

## What it does

- **Reads** a stackup file and calculates everything: variables, expressions, and the absolute height of each layer.
- **Checks** a file and lists all problems, with the name of the element and the attribute.
- **Edits and writes** files, and keeps comments and everything else it doesn't know.
- **Writes a file in an older format**, for a program that can't read the newer one.

It needs only Python 3.9 or newer, no other packages. It doesn't read layouts, has no graphical user interface, and knows no simulator.

## Install

```
pip install simstackup
```

To work on simstackup itself, from a clone of this repository: `pip install -e .`

## Use

With a file from the folder [examples](https://github.com/VolkerMuehlhaus/simstackup/blob/main/examples/README.md):

```python
import simstackup

materials, dielectrics, layers = simstackup.read_substrate("examples/02_reference_relative_positioning_schemaVersion3.0.xml")

metal = layers.getbylayername("TopMetal2")
print(metal.zmin, metal.zmax)                             # height in um, from the bottom of the stackup
print(materials.get_by_name(metal.material).sigma)        # conductivity in S/m
```

A file that can't be used gives a `simstackup.StackupError`. Its text says what is wrong and where:

```
<Layer Name="Metal1">: Zmax="h" is not a number. Did you mean "=h"?
```

To see all problems of a file at once:

```python
tree = simstackup.load_stackup_tree("my_stackup.xml")
for problem in simstackup.validate_stackup(tree.getroot()):
    print(problem)
```

To write a file in an older format (`schemaVersion`), here 2.0:

```
stackup_downgrade my_stackup.xml 2.0
```

This writes `my_stackup_schemaVersion2.0.xml` and prints what was changed. See [Writing an older format](https://github.com/VolkerMuehlhaus/simstackup/blob/main/doc/python_api.md#writing-an-older-format).

## Documentation

- [Stackup XML format](https://github.com/VolkerMuehlhaus/simstackup/blob/main/doc/XML_stackup_format.md): every element and attribute
- [Derived layers](https://github.com/VolkerMuehlhaus/simstackup/blob/main/doc/derived_layers.md): layers that are calculated from other layers
- [Evolution of the format](https://github.com/VolkerMuehlhaus/simstackup/blob/main/doc/evolution_of_stackup_file_format.md): why the format looks as it does
- [Examples](https://github.com/VolkerMuehlhaus/simstackup/blob/main/examples/README.md): six files, from the simplest format to the latest
- [Python API](https://github.com/VolkerMuehlhaus/simstackup/blob/main/doc/python_api.md): how to read, change and write files
- [Changes](https://github.com/VolkerMuehlhaus/simstackup/blob/main/doc/CHANGES.md)

## License

Apache 2.0, see [LICENSE](https://github.com/VolkerMuehlhaus/simstackup/blob/main/LICENSE). Programs with other licenses can use simstackup, also commercial ones.

The code was first published in gds2palace and setupEM under GPL-3. Its author, Volker Mühlhaus, publishes it here under Apache 2.0.
