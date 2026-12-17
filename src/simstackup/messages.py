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

"""How simstackup reports problems."""


class StackupError(ValueError):
  """The stackup can't be used. The text tells the user what is wrong, and where in the file."""


class StackupWarning(UserWarning):
  """The stackup can be used, but something in it has no effect."""
