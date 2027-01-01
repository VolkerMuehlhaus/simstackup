# Changes

## 0.1.0 (in development)

Test versions: 0.1.0b1 to 0.1.0b3. New in 0.1.0b3: a file can name MoM solvers (`MOM` in `Simulators`). New in 0.1.0b2: writing an older format (`stackup_downgrade`), and `layernum` as a number that knows its layer and datatype.

First version as a package of its own. The reader is the one of gds2palace 0.17.0 (stackup reader 1.11.1), the writer the one of setupEM (stackup writer 1.7.0).

**New: stackup format 4.0**, as in the stackup reader 1.12.0 of gds2palace:

- **Temperature coefficients** of metals and resistors (`TC1`, `TC2`, `TNom`, `TMin`, `TMax`). `materials.at_temperature(T)` gives the materials at a model temperature in °C, `materials.temperature_lines(T)` the lines to show about it, with a warning outside the valid range.
- **Simulators** on `<Stackup>`: the kinds of simulation a file is made for (`FDTD`, `FEM_EM`, `MOM`, `FEM_thermal`). `layers.simulators` and `reader.simulator_note()`.
- **Thermal-only layers** (`Type="thermal"`), left out of EM models by `layers.without_thermal_layers()`.
- **Table temperatures in °C** with `TemperatureUnit="C"` on `<Table>`.
- The writer checks the new attributes and stamps the 4.0 comment when a file uses them.
- New example [06](../examples/06_temperature_coefficients_and_simulators_schemaVersion4.0.xml): the stackup of example 04 with these features.

**New: writing an older format.** `simstackup.downgrade_file("stackup.xml", "stackup_2.0.xml", "2.0")`, or the command `stackup_downgrade stackup.xml 2.0`, writes a file in an older format (3.2, 3.1, 3.0 or 2.0) for a program that can't read the newer one. Variables become their values, references become heights, table temperatures in °C become kelvin. What the older format can't describe is removed, with a warning. See [Writing an older format](python_api.md#writing-an-older-format).

**Changed: `layernum` knows its layer and datatype.** `layernum` of a stackup layer and of a derived layer, the operands of a derived layer and `gdsboundary` of a dielectric are a `layer_key`: a whole number with `number`, `datatype` and `text` (`68/20`). Before, `layernum` was a text. It can be compared with the layer number of a polygon without `int()` or `str()`. Programs written for the text keep working, except where the text is the key of a dictionary. `getbylayernumber()` also takes `"68/20"` or `(68, 20)`. See [Python API](python_api.md#which-layer-layer_key).

**Examples**: the comments in files 01 to 04 corrected for readers in a text editor (paths that only fit gds2palace, the resistor comment in front of the resistor layers, "example n of 4").

**Changed**, compared with those two:

- **Errors are exceptions.** A bad file raises `StackupError`. Before, the reader printed a message and ended the program.
- **Clearer messages.** They name the element, also for a missing attribute or a value that is no number. Before, some of these cases stopped with a Python error.
- **Warnings** about unknown attributes are Python warnings (`StackupWarning`) and no longer printed text.
- **`Name` is required** for every element, as the check of the writer already demands. `Material` is required for dielectrics and layers.
- **Public names** for functions that other programs use: `parse_schema_version`, `expression_names`, `comment_preserving_parser`.
- The comment with the reader version that a file needs names the first version with the feature, not the one that wrote the file.

**Fixes**

- The points of a table are sorted by temperature when a file is saved. Before, they kept their order in the file. The reader sorts them in any case.
- A division by zero in an expression gives a clear message. A very large power, for example `=9**9**9`, no longer blocks the program.
