# Copyright 2025-2026 Volker Muehlhaus
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Write a stackup file in an older format (schemaVersion), for a program that can't read the newer one.

    import simstackup
    notes = simstackup.downgrade_file("stackup.xml", "stackup_2.0.xml", "2.0")

or from the command line:

    stackup_downgrade stackup.xml 2.0

Everything that the older format can say is kept: variables become their values, references become heights, tables
in degC become tables in kelvin. What the older format can't say is removed. The notes tell what was done; a note
that starts with "WARNING:" names something that the new file no longer describes.
"""

import argparse
import datetime
import os
import sys
import xml.etree.ElementTree as ET

from . import reader, writer
from .messages import StackupError

# the formats a file can be written in, oldest first
DOWNGRADE_VERSIONS = ("2.0", "3.0", "3.1", "3.2")

DOWNGRADE_COMMENT_PREFIX = "Downgraded from schemaVersion"

_LAYER_NUMBER_ATTRIBUTES = ("Layer", "Datatype", "Boundary", "BoundaryDatatype")
_Z_TOLERANCE = 1e-9


def _number_text(value):
  """A number as it is written to the file, without the noise of float arithmetic (0.1+0.2)."""
  return f"{float(value):.12g}"


def _variables(root):
  """The resolved <Variables> of the tree."""
  variables = reader.variables_list()
  for data in root.iter("Variable"):
    variables.append(reader.variable(data))
  variables.resolve_all()
  return variables


def _remove_with_comments(parent, element):
  """Remove an element and the comments directly in front of it, which describe it."""
  children = list(parent)
  index = children.index(element)
  first = index
  while first > 0 and children[first - 1].tag is ET.Comment:
    first -= 1
  for child in children[first:index + 1]:
    parent.remove(child)


def _set_absolute_z(layer_el, metal):
  """Give a <Layer> its calculated height instead of a Reference."""
  layer_el.set("Zmin", _number_text(metal.zmin))
  layer_el.set("Zmax", _number_text(metal.zmax))
  for key in ("Reference", "ReferenceEdge"):
    layer_el.attrib.pop(key, None)


# -------------------- 4.0 -> 3.2 --------------------

def _remove_format_40(root, notes, temperature, thermal):
  """Simulators, table temperatures in degC, temperature coefficients, thermal-only layers."""
  if root.attrib.pop("Simulators", None) is not None:
    notes.append("Simulators removed: the file no longer says which kinds of simulation it is made for")

  for table_el in root.iter("Table"):
    unit = (table_el.attrib.pop("TemperatureUnit", None) or "K").strip().upper()
    if unit != "C":
      continue
    for point_el in table_el.findall("Point"):
      raw = point_el.get("Temperature", "")
      if raw.startswith("="):
        point_el.set("Temperature", f"=({raw[1:]})+273.15")
      else:
        point_el.set("Temperature", _number_text(float(raw) + 273.15))
    notes.append(f'Table "{table_el.get("Name")}": temperatures changed from degC to kelvin')

  if writer._uses_temperature_coefficients(root):
    variables = _variables(root)
    names = []
    for material_el in root.iter("Material"):
      if not any(material_el.get(key) not in (None, "") for key in writer.TEMPERATURE_COEFFICIENT_ATTRIBUTES):
        continue
      material = reader.stackup_material(material_el, variables)
      if temperature is not None:
        if material_el.get("Conductivity") is not None:
          material_el.set("Conductivity", _number_text(material.sigma_at(temperature)))
        if material_el.get("Rs") is not None:
          material_el.set("Rs", _number_text(material.Rs_at(temperature)))
        if material.outside_valid_range(temperature):
          notes.append(f'WARNING: {temperature:g} degC is outside the valid range of the temperature coefficients '
                       f'of {material.name} ({material.tmin:g} to {material.tmax:g} degC)')
      names.append(f"{material.name} ({material.tnom:g} degC)" if temperature is None else material.name)
      for key in writer.TEMPERATURE_COEFFICIENT_ATTRIBUTES:
        material_el.attrib.pop(key, None)
    if temperature is None:
      notes.append("Temperature coefficients removed, Conductivity and Rs stay at their nominal temperature: "
                   + ", ".join(names))
    else:
      notes.append(f"Temperature coefficients removed, Conductivity and Rs are now the values at {temperature:g} "
                   "degC: " + ", ".join(names))

  if writer._uses_thermal_layers(root):
    _, _, metals = reader.parse_substrate(root)
    by_name = {metal.name: metal for metal in metals.metals}
    layers_el = writer.get_layers_element(root)
    thermal_els = [el for el in layers_el.findall("Layer") if (el.get("Type") or "").strip().lower() == "thermal"]
    for layer_el in thermal_els:
      name = layer_el.get("Name")
      if thermal:
        layer_el.set("Type", "conductor")
        shared = [el.get("Name") for el in layers_el.findall("Layer")
                  if el is not layer_el and el.get("Layer") == layer_el.get("Layer")]
        notes.append(f'Layer "{name}": thermal-only layer written as conductor'
                     + (f' (same GDS layer as {", ".join(shared)})' if shared else ''))
        continue
      # layers that stand on the removed one keep their height
      for other_el in layers_el.findall("Layer"):
        if other_el.get("Reference") == name and other_el not in thermal_els:
          _set_absolute_z(other_el, by_name[other_el.get("Name")])
      _remove_with_comments(layers_el, layer_el)
      notes.append(f'WARNING: Layer "{name}" removed: a thermal-only layer, which EM models leave out. '
                   'For a thermal model, downgrade with thermal=True')


# -------------------- 3.2 -> 3.1 --------------------

def _remove_format_32(root, notes):
  """Allowed values of Variables, thermal conductivity per direction, Datatype, Priority."""
  if writer._uses_variable_limits(root):
    for variable_el in root.iter("Variable"):
      for key in writer.VARIABLE_LIMIT_ATTRIBUTES:
        variable_el.attrib.pop(key, None)
    notes.append("Allowed values and descriptions of the Variables removed")

  for material_el in root.iter("Material"):
    directional = [key for key in material_el.attrib if "." in key]
    if not directional:
      continue
    name = material_el.get("Name")
    plain = [key for key in reader.DIRECTIONAL_MATERIAL_ATTRIBUTES if material_el.get(key) not in (None, "")]
    if plain:
      used = f'{plain[0]}="{material_el.get(plain[0])}", the value for all directions'
    else:
      source = next((f"{base}.{suffix}" for suffix in ("z", "xy") for base in reader.DIRECTIONAL_MATERIAL_ATTRIBUTES
                     if material_el.get(f"{base}.{suffix}") not in (None, "")), None)
      if source is not None:
        material_el.set(source.rsplit(".", 1)[0], material_el.get(source))
      used = f'the value of {source}' if source else 'no value'
    for key in directional:
      del material_el.attrib[key]
    notes.append(f'WARNING: Material "{name}": one thermal conductivity for all directions instead of lateral and '
                 f'vertical values: {used}')

  # Priority: look at the overlaps before it is removed
  if writer._uses_priority(root):
    _, dielectrics, _ = reader.parse_substrate(root)
    for winner, loser in dielectrics.find_priority_overlap_pairs():
      notes.append(f'WARNING: Dielectrics "{winner.name}" and "{loser.name}" overlap, and Priority said that '
                   f'"{winner.name}" keeps the overlap. Formats before 3.2 don\'t allow overlapping dielectrics')
    for layer_el in root.iter("Layer"):
      if layer_el.get("Priority") not in (None, "", "0"):
        notes.append(f'WARNING: Layer "{layer_el.get("Name")}": Priority {layer_el.get("Priority")} removed. '
                     'Where it overlaps another layer, the order of the format before 3.2 decides')
    for tag in ("Dielectric", "Layer"):
      for element in root.iter(tag):
        element.attrib.pop("Priority", None)

  for layer_el in root.iter("Layer"):
    datatype = layer_el.attrib.pop("Datatype", None)
    if datatype not in (None, ""):
      notes.append(f'WARNING: Layer "{layer_el.get("Name")}": Datatype {datatype} removed. Layer '
                   f'{layer_el.get("Layer")} is now read from the datatype that the simulation model sets')
  for dielectric_el in root.iter("Dielectric"):
    datatype = dielectric_el.attrib.pop("BoundaryDatatype", None)
    if datatype not in (None, ""):
      notes.append(f'WARNING: Dielectric "{dielectric_el.get("Name")}": BoundaryDatatype {datatype} removed')
  for derived_el in root.iter("DerivedLayer"):
    for operand_el in derived_el.findall("Operand"):
      datatype = operand_el.attrib.pop("Datatype", None)
      if datatype not in (None, ""):
        notes.append(f'WARNING: DerivedLayer "{derived_el.get("Name")}": Datatype {datatype} of operand '
                     f'{operand_el.get("Layer")} removed')


# -------------------- 3.1 -> 3.0 --------------------

def _remove_variables(root, notes):
  """Variables and "=" expressions become their values."""
  variables = _variables(root)
  for element in root.iter():
    if not isinstance(element.tag, str) or element.tag == "Variable":
      continue
    for key, raw in list(element.attrib.items()):
      if not raw.startswith("="):
        continue
      if key in _LAYER_NUMBER_ATTRIBUTES:
        element.set(key, reader.resolve_int_attr(element, key, variables))
        continue
      reader.resolve_attr(element, key, None, variables)   # its StackupError, if the expression is bad
      value = reader._eval_expression(raw[1:], variables.as_dict())
      # a text (e.g. the name of a table) stays as it is
      element.set(key, value if isinstance(value, str) else _number_text(value))

  variables_el = writer.get_variables_element(root)
  if variables_el is not None:
    values = [f"{var.name} = {var.value:g}" if isinstance(var.value, float) else f'{var.name} = "{var.value}"'
              for var in variables.variables]
    root.remove(variables_el)
    if values:
      notes.append("Variables replaced by their values: " + ", ".join(values))
  else:
    notes.append("Expressions replaced by their values")


# -------------------- 3.0 -> 2.0 --------------------

def _remove_references_and_derived_layers(root, notes):
  """References become heights, derived layers are removed."""
  derived_els = list(root.iter("DerivedLayer"))
  for derived_el in derived_els:
    operands = ", ".join(operand_el.get("Layer", "?") for operand_el in derived_el.findall("Operand"))
    oversize = derived_el.get("Oversize")
    notes.append(f'WARNING: derived layer {derived_el.get("Layer")} ("{derived_el.get("Name")}": '
                 f'{derived_el.get("Operation")} of {operands}'
                 + (f', oversize {oversize}' if oversize not in (None, "", "0") else '')
                 + ') removed: format 2.0 has no derived layers, these shapes must be drawn in the layout')

  if writer._uses_reference_positioning(root):
    _, dielectrics, metals = reader.parse_substrate(root)
    by_name = {metal.name: metal for metal in metals.metals}
    layers_el = writer.get_layers_element(root)
    if layers_el is not None:
      for layer_el in layers_el.findall("Layer"):
        if layer_el.get("Reference"):
          _set_absolute_z(layer_el, by_name[layer_el.get("Name")])
      if layers_el.find("Substrate") is None:
        layers_el.insert(0, ET.Element("Substrate", {"Offset": "0"}))

    dielectrics_el = writer.get_dielectrics_element(root)
    dielectric_els = dielectrics_el.findall("Dielectric") if dielectrics_el is not None else []
    if any(el.get("Reference") for el in dielectric_els):
      resolved = list(zip(dielectric_els, dielectrics.dielectrics))
      resolved.sort(key=lambda pair: pair[1].zmin)
      plain_stack = abs(resolved[0][1].zmin) < _Z_TOLERANCE and all(
          abs(upper[1].zmin - lower[1].zmax) < _Z_TOLERANCE for lower, upper in zip(resolved, resolved[1:]))
      if plain_stack:
        # the form of format 2.0: from top to bottom, each with its Thickness
        groups = {}
        pending = []
        for child in list(dielectrics_el):
          pending.append(child)
          if child.tag == "Dielectric":
            groups[child] = pending
            pending = []
          dielectrics_el.remove(child)
        for dielectric_el, dielectric in reversed(resolved):
          dielectric_el.set("Thickness", _number_text(dielectric.thickness))
          for key in ("Reference", "ReferenceEdge", "Zmin", "Zmax"):
            dielectric_el.attrib.pop(key, None)
          dielectrics_el.extend(groups[dielectric_el])
        dielectrics_el.extend(pending)
      else:
        for dielectric_el, dielectric in resolved:
          dielectric_el.set("Zmin", _number_text(dielectric.zmin))
          dielectric_el.set("Zmax", _number_text(dielectric.zmax))
          for key in ("Reference", "ReferenceEdge", "Thickness"):
            dielectric_el.attrib.pop(key, None)
        notes.append("WARNING: the dielectrics are no plain stack that starts at z = 0 (they overlap, have gaps or "
                     "start elsewhere): each one is written with Zmin and Zmax instead of a Thickness")
    notes.append("References replaced by heights (Zmin, Zmax, Thickness)")

  for derived_el in derived_els:
    section = next(el for el in root.iter("DerivedLayers") if derived_el in list(el))
    _remove_with_comments(section, derived_el)
  for parent in root.iter():
    for section in parent.findall("DerivedLayers"):
      if not section.findall("DerivedLayer"):
        parent.remove(section)


# -------------------- the comments at the top --------------------

def _stamp_comments(root, old_version, schema_version):
  """Remove the comments about formats the file no longer uses and say that the file was downgraded."""
  target = reader.parse_schema_version(schema_version)
  prefixes = [DOWNGRADE_COMMENT_PREFIX, writer.FORMAT_40_COMMENT_PREFIX]
  if target < (3, 2):
    prefixes += [writer.FORMAT_32_COMMENT_PREFIX, writer.DIRECTIONAL_FORMAT_COMMENT_PREFIX]
  if target < (3, 1):
    prefixes.append(writer.VARIABLES_FORMAT_COMMENT_PREFIX)
  if target < (3, 0):
    prefixes += [writer.REFERENCE_FORMAT_COMMENT_PREFIX, writer.DERIVED_LAYERS_FORMAT_COMMENT_PREFIX]
  for child in list(root):
    if child.tag is ET.Comment and (child.text or "").strip().startswith(tuple(prefixes)):
      root.remove(child)
  if target < (4, 0) and writer.has_format_32_comment(root):
    writer.stamp_format_32_comment(root)   # names the 3.2 features that are left

  from . import __version__
  index = 0
  for child in root:
    if child.tag is not ET.Comment:
      break
    index += 1
  root.insert(index, ET.Comment(f" {DOWNGRADE_COMMENT_PREFIX} {old_version} to {schema_version} with simstackup "
                                f"{__version__} on {datetime.date.today()} "))


# -------------------- the functions to use --------------------

def downgrade_stackup(tree, schema_version, temperature=None, thermal=False):
  """Change a stackup tree to an older format. The tree itself is changed.
  Args:
      tree (xml.etree.ElementTree.ElementTree or Element): from load_stackup_tree(), or its root
      schema_version (string): the format to write: "2.0", "3.0", "3.1" or "3.2"
      temperature (float, optional): temperature in degC for the materials with temperature coefficients. Without
        it, Conductivity and Rs stay as they are in the file, the values at the nominal temperature.
      thermal (bool): True for a thermal model: the thermal-only layers are kept, as conductors. False: they are
        removed, as in an EM model.
  Returns:
      list of string: what was done. A note that starts with "WARNING:" names something that the older format
      can't describe. Empty if the file needed no change.
  """
  root = tree.getroot() if hasattr(tree, "getroot") else tree
  schema_version = str(schema_version).strip()
  if schema_version not in DOWNGRADE_VERSIONS:
    raise StackupError(f'schemaVersion "{schema_version}" is not possible for a downgrade: use one of '
                       f'{", ".join(DOWNGRADE_VERSIONS)}')
  reader.parse_substrate(root)   # a file that can't be read gives its StackupError here
  target = reader.parse_schema_version(schema_version)
  old_version = root.get("schemaVersion") or writer.required_schema_version(root)

  notes = []
  _remove_format_40(root, notes, temperature, thermal)
  if target < (3, 2):
    _remove_format_32(root, notes)
  if target < (3, 1) and writer._uses_variables_or_expressions(root):
    _remove_variables(root, notes)
  if target < (3, 0):
    _remove_references_and_derived_layers(root, notes)

  declared = reader.parse_schema_version(root.get("schemaVersion"))
  if not notes and declared is not None and declared <= target:
    return notes   # nothing to do: the file is already in this format or an older one

  needed = writer.required_schema_version(root)
  if reader.parse_schema_version(needed) > target:
    raise StackupError(f'the stackup still needs schemaVersion {needed} after the downgrade to {schema_version}')
  try:
    reader.parse_substrate(root)
  except StackupError as e:
    raise StackupError(f'the stackup can\'t be written in schemaVersion {schema_version}: {e}') from None

  root.set("schemaVersion", schema_version)
  _stamp_comments(root, old_version, schema_version)
  return notes


def downgrade_file(filename, new_filename, schema_version, temperature=None, thermal=False):
  """Read a stackup file and write it in an older format to a new file. See downgrade_stackup().
  Returns:
      list of string: what was done
  """
  if not os.path.isfile(filename):
    raise StackupError(f'stackup file not found: {filename}')
  try:
    tree = writer.load_stackup_tree(filename)
  except ET.ParseError as e:
    raise StackupError(f'{filename} is no valid XML file: {e}') from None
  if tree.getroot().tag != "Stackup":
    raise StackupError(f'{filename} is no stackup file: it starts with <{tree.getroot().tag}> and not with <Stackup>')
  notes = downgrade_stackup(tree, schema_version, temperature=temperature, thermal=thermal)
  writer.save_stackup_tree(tree, new_filename)
  return notes


def main(argv=None):
  """The command stackup_downgrade."""
  parser = argparse.ArgumentParser(
      prog="stackup_downgrade",
      description="Write a stackup file in an older format (schemaVersion).")
  parser.add_argument("file", help="the stackup XML file")
  parser.add_argument("version", choices=DOWNGRADE_VERSIONS, help="the schemaVersion to write")
  parser.add_argument("output", nargs="?", help="the new file (default: <file>_schemaVersion<version>.xml)")
  parser.add_argument("--temperature", type=float, metavar="DEGC",
                      help="temperature for materials with temperature coefficients (default: their nominal one)")
  parser.add_argument("--thermal", action="store_true",
                      help="for a thermal model: keep the thermal-only layers, as conductors")
  args = parser.parse_args(argv)

  output = args.output or f"{os.path.splitext(args.file)[0]}_schemaVersion{args.version}.xml"
  try:
    notes = downgrade_file(args.file, output, args.version, temperature=args.temperature, thermal=args.thermal)
  except StackupError as e:
    print(f"ERROR: {e}", file=sys.stderr)
    return 1
  for note in notes:
    print(note)
  if not notes:
    print(f"The file needs no change for schemaVersion {args.version}")
  print(f"Written: {output}")
  return 0

