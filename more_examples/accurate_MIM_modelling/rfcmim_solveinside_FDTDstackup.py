# RF MIM capacitor cap_rfcmim (30 x 15 um) with calibrated box wall ports: modified FDTD stackup, filled conductors
# See README.md in this folder.
import os
from gds2palace import *

script_path = utilities.get_script_path(__file__)
model_basename = utilities.get_basename(__file__)
sim_path = utilities.create_sim_path(script_path, model_basename)     # palace_model/<model>_data
here = os.path.dirname(os.path.abspath(__file__))

# ---------- input files ----------
gds_filename = os.path.join(here, 'rfcmim_boxwall.gds')
XML_filename = os.path.join(here, 'SG13G2_FDTD_modified.xml')
variable_overrides = {'total_thickness': 200, 'air_thickness': 200}
merge_polygon_size = 2.0             # um, via arrays become one block

# ---------- settings ----------
settings = {}
settings['unit'] = 1e-6
settings['fstart'] = 0
settings['fstop'] = 180e9
settings['refined_cellsize'] = 0.5
settings['cells_per_wavelength'] = 10
settings['meshsize_max'] = 100
settings['order'] = 2
settings['conductor_model'] = 'solve_inside'
settings['boundary'] = ['PORTWALL', 'PORTWALL', 'ABC', 'ABC', 'ABC', 'ABC']
settings['margin'] = 20
settings['air_around'] = 20
settings['reference_plane_shift'] = {'xmin': 35, 'xmax': 35}     # to the edge of the pcell
settings['no_gui'] = True

# ---------- ports ----------
simulation_ports = simulation_setup.all_simulation_ports()
simulation_ports.add_port(simulation_setup.simulation_port(portnumber=1, voltage=1, port_Z0=50, source_layernum=201, target_layername='TopMetal1', direction='x'))
simulation_ports.add_port(simulation_setup.simulation_port(portnumber=2, voltage=1, port_Z0=50, source_layernum=202, target_layername='Metal5', direction='-x'))

# ---------- read stackup and layout ----------
materials_list, dielectrics_list, metals_list = stackup_reader.read_substrate(XML_filename, variable_overrides=variable_overrides)
layernumbers = metals_list.getlayernumbers()
layernumbers.extend(simulation_ports.portlayers)
allpolygons = gds_reader.read_gds(gds_filename, layernumbers, purposelist=[0], metals_list=metals_list,
                                  merge_polygon_size=merge_polygon_size,
                                  gds_boundary_layers=dielectrics_list.get_boundary_layers(), cellname='rfcmim')

# ---------- create the model ----------
settings['simulation_ports'] = simulation_ports
settings['materials_list'] = materials_list
settings['dielectrics_list'] = dielectrics_list
settings['metals_list'] = metals_list
settings['layernumbers'] = layernumbers
settings['allpolygons'] = allpolygons
settings['sim_path'] = sim_path
settings['model_basename'] = model_basename

excite_ports = simulation_ports.all_active_excitations()
config_name, data_dir = simulation_setup.create_palace(excite_ports, settings)
utilities.create_run_script(sim_path)
