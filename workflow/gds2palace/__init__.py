# Utilities for gds2palace 
########################################################################
#
# Copyright 2025 Volker Muehlhaus and IHP PDK Authors
#
# Licensed under the GNU General Public License, Version 3.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    https://www.gnu.org/licenses/gpl-3.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
########################################################################

import importlib

__version__ = "0.13.1"   # version of gds2palace

# The modules are loaded on first use (PEP 562 module __getattr__), not when the package is imported. Only
# util_simulation_setup needs gmsh, and gmsh's library needs X11 and OpenGL libraries from the host even without a
# window. So the result and check tools (python -m gds2palace.scripts.check_system_libs, check_palace,
# palace_summary, combine_extend_snp) and stackup_reader start on a machine without them, and check_system_libs can
# name what is missing. Model scripts are unchanged: "from gds2palace import *" loads every module in __all__, so a
# missing gmsh library still stops the script at that line, as before.
_ALIASES = {
    "stackup_reader": "util_stackup_reader",
    "gds_reader": "util_gds_reader",
    "utilities": "util_utilities",
    "simulation_setup": "util_simulation_setup",
    "calibration": "util_calibration",
}
_MODULES = ("util_calibration", "util_elmer", "util_gds_reader", "util_simulation_setup", "util_stackup_reader",
            "util_utilities")

# the names that "from gds2palace import *" gave before the lazy loading, in the order that loads gmsh last
__all__ = ["stackup_reader", "gds_reader", "utilities", "calibration", "simulation_setup", *_MODULES]


def __getattr__(name):
    module_name = _ALIASES.get(name, name if name in _MODULES else None)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module = importlib.import_module(f"{__name__}.{module_name}")
    globals()[name] = module
    return module


def __dir__():
    return sorted(set(globals()) | set(__all__))

