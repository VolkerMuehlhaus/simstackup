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

"""Read, check, edit and write XML stackup files: the layers and materials of a chip process for EM and thermal
simulation.

    import simstackup
    materials, dielectrics, layers = simstackup.read_substrate("stackup.xml")

A file that can't be used raises StackupError. simstackup.reader has all classes of the resolved stackup,
simstackup.writer edits, checks and saves stackup files.
"""

__version__ = "0.1.0b1"

from . import reader, writer
from .messages import StackupError, StackupWarning
from .reader import (SUPPORTED_SCHEMA_VERSION, layer_key, parse_substrate, read_file_description,
                     read_substrate)
from .writer import load_stackup_tree, new_stackup_tree, save_stackup_tree, validate_stackup
from .downgrade import downgrade_file, downgrade_stackup

__all__ = ["SUPPORTED_SCHEMA_VERSION", "StackupError", "StackupWarning", "downgrade_file", "downgrade_stackup",
           "layer_key", "load_stackup_tree", "new_stackup_tree", "parse_substrate", "read_file_description", "read_substrate",
           "reader", "save_stackup_tree", "validate_stackup", "writer"]
