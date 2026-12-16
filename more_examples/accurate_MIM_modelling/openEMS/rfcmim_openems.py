"""openEMS model of the RF MIM capacitor cap_rfcmim and of its four calibration lines, with the modified FDTD stackup.
Needs gds2openEMS and an openEMS build with the GPU engine (for the CPU, change settings['engine']).

Usage: python rfcmim_openems.py [cell size in um, default 0.5] [end criterion in dB, default -100] [resonance]
       with the word resonance, resonance estimation stops openEMS as soon as the result has converged (much faster)
Then:  python calibrate.py <cell size> [resonance]      (removes the ports and feed lines, see there)"""
import os, sys
import numpy as np
from openEMS import openEMS
from gds2openEMS import *

here = os.path.dirname(os.path.abspath(__file__))
cellsize = float(sys.argv[1]) if len(sys.argv) > 1 else 0.5       # um, 0.25 um for the result in the report
energy_limit = float(sys.argv[2]) if len(sys.argv) > 2 else -100  # dB, the series resistance needs this low value (the capacitance is fine with -60)
resonance = 'resonance' in sys.argv[3:]
XML_filename = os.path.join(here, '..', 'SG13G2_FDTD_modified.xml')

# model: layout, metals at port 1 and port 2, excited ports (the lines are symmetric, so one port is enough)
MODELS = {'cap': (os.path.join(here, '..', 'rfcmim_boxwall.gds'), 'TopMetal1', 'Metal5', [1, 2])}
for metal in ('TopMetal1', 'Metal5'):
    for length in ('L', '2L'):                                    # 80 um and 160 um, same cross section as the feed lines
        MODELS[f'line_{metal}_{length}'] = (os.path.join(here, f'line_{metal}_{length}.gds'), metal, metal, [1])


def simulate(name):
    gds_filename, metal1, metal2, excited = MODELS[name]
    os.chdir(here)
    model_basename = f'{name}_{round(cellsize * 1000)}nm' + ('_resonance' if resonance else '')
    sim_path = utilities.create_sim_path(here, model_basename)     # output/<model>_data

    settings = {'unit': 1e-6, 'margin': 20, 'fstart': 0, 'fstop': 100e9, 'numfreq': 1001,
                'refined_cellsize': cellsize, 'cells_per_wavelength': 20, 'energy_limit': energy_limit,
                'resonance_estimation': resonance,
                'merge_polygon_size': 2.0, 'fill_factor_correction': True,       # via arrays become one block
                'Boundaries': ['PEC'] * 6, 'engine': 'gpu', 'no_gui': True, 'preview_only': False}

    ports = simulation_setup.all_simulation_ports()
    for number, layer, metal in ((1, 201, metal1), (2, 202, metal2)):
        ports.add_port(simulation_setup.simulation_port(portnumber=number, voltage=1, port_Z0=50, source_layernum=layer,
                                                        from_layername='Metal1', to_layername=metal, direction='z'))

    materials_list, dielectrics_list, metals_list = stackup_reader.read_substrate(
        XML_filename, variable_overrides={'total_thickness': 200, 'air_thickness': 200})
    layernumbers = metals_list.getlayernumbers()
    layernumbers.extend(ports.portlayers)
    allpolygons = gds_reader.read_gds(gds_filename, layernumbers, purposelist=[0], metals_list=metals_list,
                                      merge_polygon_size=settings['merge_polygon_size'])

    FDTD = openEMS(EndCriteria=10 ** (energy_limit / 10), NrTS=20000000)
    FDTD.SetGaussExcite(settings['fstop'] / 2, settings['fstop'] / 2)
    FDTD.SetBoundaryCond(settings['Boundaries'])
    settings.update(simulation_ports=ports, materials_list=materials_list, dielectrics_list=dielectrics_list,
                    metals_list=metals_list, layernumbers=layernumbers, allpolygons=allpolygons,
                    sim_path=sim_path, model_basename=model_basename)
    for number in excited:
        settings['excite_portnumbers'] = [number]
        simulation_setup.setupSimulation(FDTD=FDTD, settings=settings)
        simulation_setup.runSimulation(FDTD=FDTD, settings=settings)

    f = np.linspace(settings['fstart'], settings['fstop'], settings['numfreq'])
    S = np.empty((len(f), 2, 2), complex)
    for i in (1, 2):
        for j in excited:
            S[:, i - 1, j - 1] = utilities.calculate_Sij(i, j, f, sim_path, ports)
    if len(excited) == 1:
        S[:, 0, 1], S[:, 1, 1] = S[:, 1, 0], S[:, 0, 0]
    np.savez(os.path.join(here, 'output', model_basename + '.npz'), f=f, S=S)     # openEMS changes the working directory


if __name__ == '__main__':
    for name in MODELS:
        simulate(name)
