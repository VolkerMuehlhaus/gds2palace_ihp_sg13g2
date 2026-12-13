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

# THERMAL MODEL FOR GMSH WITH ELMER

# The simplest Elmer thermal model: one heat source and one heat sink on an IHP IntM4TM2 interposer.
# See Elmer_Thermal_Workflow.md in this folder for the step-by-step description.
#
# What the GDSII file has (cell '0_INT_T595_HeatSpreader', all on purpose 0):
#   - metal planes and lines on Metal4, Metal5, TopMetal1 and TopMetal2, about 2.1 mm x 2.1 mm in total
#   - marker layer 201: the heat source, a 100 um x 224 um rectangle
#   - marker layer 202: the heat sink, a rectangle over the whole layout
#
# The marker layers give only the footprint (x, y). The height comes from the stackup layer named in the script:
# the heat source is placed at the height of the thin film resistor (TFR), the heat sink at the backside of the
# substrate (BACKSIDEGND).

import os
from gds2palace import *


# ===================== input files and path settings =======================

gds_filename = "simplest_with_source.gds"                            # layout with the two marker layers
XML_filename = "IntM4TM2_FEM_250um.xml"                              # copy of XML_stackup/latest/IHP/IntM4TM2_FEM_250um.xml
cellname = "0_INT_T595_HeatSpreader"

# merge via polygons with distance less than .. microns, set to 0 to disable via merging.
merge_polygon_size = 0.5

# get path for this simulation file
script_path = utilities.get_script_path(__file__)

# use script filename as model basename
model_basename = utilities.get_basename(__file__)

# set and create directory for simulation output
sim_path = utilities.create_sim_path(script_path, model_basename, dirname='elmer_model')
print('Simulation data directory: ', sim_path)

# change path to models script path
modelDir = os.path.dirname(os.path.abspath(__file__))
os.chdir(modelDir)

# ======================== simulation settings ================================

settings = {}

settings['unit'] = 1e-6              # geometry is in microns
settings['margin'] = 100             # microns of dielectric around the layout
settings['refined_cellsize'] = 5     # microns, mesh size at the heat source (thermal models refine only there)
settings['meshsize_max'] = 100       # microns, coarsest mesh size
settings['elmer_thermal'] = True     # thermal model for Elmer, instead of an EM model

# settings['no_gui'] = True             # no gmsh window: for unattended runs
# settings['heat_flux_output'] = True   # also write heat flux and temperature gradient to the result file

# heat source and heat sink: footprint from a marker layer in the GDSII file, height from a stackup layer
thermal_objects = simulation_setup.all_thermal_objects()
thermal_objects.add_heatsource(simulation_setup.heatsource(power=0.65, source_layernum=201, target_layername='TFR'))
thermal_objects.add_consttemp(simulation_setup.constanttemp(temp=298, source_layernum=202, target_layername='BACKSIDEGND'))


# ======================== simulation ================================

# get technology stackup data
materials_list, dielectrics_list, metals_list = stackup_reader.read_substrate(XML_filename)
# get list of layers from technology, plus the marker layers
layernumbers = metals_list.getlayernumbers()
layernumbers.extend(thermal_objects.layers)

# read geometries from GDSII, only purpose 0
allpolygons = gds_reader.read_gds(gds_filename, layernumbers, purposelist=[0], metals_list=metals_list,
                                  merge_polygon_size=merge_polygon_size, cellname=cellname)


########### create model ###########

settings['thermal_objects'] = thermal_objects
settings['materials_list'] = materials_list
settings['dielectrics_list'] = dielectrics_list
settings['metals_list'] = metals_list
settings['layernumbers'] = layernumbers
settings['allpolygons'] = allpolygons
settings['sim_path'] = sim_path
settings['model_basename'] = model_basename

config_name, data_dir = simulation_setup.create_elmer_thermal(settings)
