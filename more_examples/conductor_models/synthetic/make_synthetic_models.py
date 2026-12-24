"""Made-up cases for the conductor model study: copper, planes and neighbouring traces that the six structures don't have.

  coil_cu3, coil_cu6   L2n0 inductor (coil of ../../ground_cutout_inductor), TopMetal1 and TopMetal2 of copper,
                       TopMetal2 3 or 6 um thick
  line_over_metal1     15 um TopMetal2 line over a Metal1 ground plane, metals of SG13G2
  line_over_plane      10 um TopMetal2 line, 2.8 um above a plane on TopMetal1 (2 um thick), all copper
  plane_between_lines  the same, and a second line below the plane, on Metal5
  coplanar             10 um TopMetal2 line, 3 um beside a 50 um wide ground on the same layer, copper
  stacked_opposite     5 um lines on TopMetal2 and TopMetal1, one above the other, current forth and back
  stacked_same         the same lines connected in parallel
  walls_ground         10 um TopMetal2 line over the ideal ground, port walls with calibration lines
  walls_plane          line_over_plane with port walls

Lines are 200 um long. The copper has 5.8e7 S/m (annealed copper, IACS, 20 C). Each case is made with 'surface' and
'hybrid' at 2 um, and as the reference with 'solve_inside_skin' at 1 um.

Run in the palace venv:  python make_synthetic_models.py [name part ...]     (writes stackup/, gds/, palace_model/)
"""
import os
import sys

import gdspy
from gds2palace import gds_reader, simulation_setup, stackup_reader, utilities

HERE = os.path.dirname(os.path.abspath(__file__)).replace(os.sep, '/')
STACKUP = f'{HERE}/../../../XML_stackup/latest/IHP/SG13G2_FEM_200um.xml'
COPPER = 5.8e7
MODELS = {'surface_mesh2': ('surface', 2.0), 'hybrid_mesh2': ('hybrid', 2.0),
          'solve_inside_skin_mesh1': ('solve_inside_skin', 1.0)}
CASES = {   # thickness of TopMetal2 (um), copper
    'coil_cu3': (3, True), 'coil_cu6': (6, True), 'line_over_metal1': (3, False), 'line_over_plane': (3, True), 'plane_between_lines': (3, True),
    'coplanar': (3, True), 'stacked_opposite': (3, False), 'stacked_same': (3, False), 'walls_ground': (3, False),
    'walls_plane': (3, True)}
FREQS = [0.5e9, 1e9, 3e9, 5e9, 10e9, 20e9, 40e9, 80e9, 150e9]
LENGTH = 200
TM2, TM1, M5, TV2, SUBGND, M1 = 134, 126, 67, 133, 250, 8


def stackup(case):
    """the SG13G2 stackup with the metal of this case"""
    thickness, copper = CASES[case]
    with open(STACKUP, encoding='utf-8') as f:
        text = f.read()
    changes = [('Layer="134" Zmin="0.0000" Zmax="3.0000"', f'Layer="134" Zmin="0.0000" Zmax="{thickness:.4f}"'),
               ('Thickness="15.7303"', f'Thickness="{15.7303 + thickness - 3:.4f}"')]       # oxide around TopMetal2
    if copper:
        changes += [(f'Name="{name}" Type="Conductor" Conductivity="{sigma}"', f'Name="{name}" Type="Conductor" Conductivity="{COPPER}"')
                    for name, sigma in (('TopMetal1', '27800000.0'), ('TopMetal2', '30300000.0'))]
    for old, new in changes:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    os.makedirs(f'{HERE}/stackup', exist_ok=True)
    path = f'{HERE}/stackup/{case}.xml'
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    return path


def line_layout(case, gds):
    """layout of a line, returns its ports: (from layer, to layer), or None for a port in the plane of TopMetal2"""
    lib, cell = gdspy.GdsLibrary(), gdspy.Cell('line', exclude_from_current=True)
    lib.add(cell)
    box = lambda x1, y1, x2, y2, layer: cell.add(gdspy.Rectangle((x1, y1), (x2, y2), layer=layer))
    w = 5 if case.startswith('stacked') else 15 if case == 'line_over_metal1' else 10
    walls = case.startswith('walls')
    beyond = 0 if walls else 20                             # the ground is longer than the line, but ends at a port wall
    box(0, -w / 2, LENGTH, w / 2, TM2)
    if case in ('line_over_plane', 'plane_between_lines', 'walls_plane'):
        box(-beyond, -50, LENGTH + beyond, 50, TM1)
        ports = [('TopMetal1', 'TopMetal2')] * 2
    elif case == 'line_over_metal1':
        box(-beyond, -50, LENGTH + beyond, 50, M1)
        ports = [('Metal1', 'TopMetal2')] * 2
    elif case == 'coplanar':
        box(0, w / 2 + 3, LENGTH, w / 2 + 53, TM2)
        ports = [None, None]
    else:
        box(-beyond, -150, LENGTH + beyond, 150, SUBGND)
        ports = [('SUBGND', 'TopMetal2')] * 2
    if case == 'plane_between_lines':
        box(0, -w / 2, LENGTH, w / 2, M5)
        ports += [('Metal5', 'TopMetal1')] * 2
    if case.startswith('stacked'):
        box(0, -w / 2, LENGTH, w / 2, TM1)
        ports = [('TopMetal1', 'TopMetal2') if case == 'stacked_opposite' else ('SUBGND', 'TopMetal1')] * 2
    if case == 'stacked_same':
        for x in (1, LENGTH - 3):
            box(x, -1, x + 2, 1, TV2)
    if walls:
        ports = [None, None]
    for k in range(len(ports)):
        right = k % 2
        if case == 'coplanar':
            box(LENGTH - 2 if right else 0, w / 2, LENGTH if right else 2, w / 2 + 3, 201 + k)
        else:
            depth = 1 if walls else 0.1
            box(LENGTH - depth if right else 0, -w / 2, LENGTH if right else depth, w / 2, 201 + k)
    lib.write_gds(gds)
    return ports


def make_line(case, name, conductor_model, cellsize):
    os.makedirs(f'{HERE}/gds', exist_ok=True)
    gds = f'{HERE}/gds/{case}.gds'
    ports = simulation_setup.all_simulation_ports()
    for k, layers in enumerate(line_layout(case, gds)):
        if layers:
            way = dict(from_layername=layers[0], to_layername=layers[1], direction='z')
        else:
            way = dict(target_layername='TopMetal2', direction='y' if case == 'coplanar' else 'x')
        ports.add_port(simulation_setup.simulation_port(portnumber=k + 1, voltage=1, port_Z0=50, source_layernum=201 + k, **way))
    materials, dielectrics, metals = stackup_reader.read_substrate(stackup(case))
    layers = metals.getlayernumbers() + ports.portlayers
    allpolygons = gds_reader.read_gds(gds, layers, purposelist=[0], metals_list=metals, preprocess=True,
                                      merge_polygon_size=0, gds_boundary_layers=dielectrics.get_boundary_layers())
    settings = dict(unit=1e-6, margin=80, air_around=50, boundary=['ABC'] * 6, fpoint=FREQS, refined_cellsize=cellsize,
                    cells_per_wavelength=10, meshsize_max=70, order=2, adaptive_mesh_iterations=0, no_gui=True,
                    no_preview=True, conductor_model=conductor_model, simulation_ports=ports, materials_list=materials,
                    dielectrics_list=dielectrics, metals_list=metals, layernumbers=layers, allpolygons=allpolygons,
                    sim_path=utilities.create_sim_path(HERE, name), model_basename=name)
    if case.startswith('walls'):
        settings['boundary'] = ['PORTWALL', 'PORTWALL', 'ABC', 'ABC', 'ABC', 'ABC']
    simulation_setup.create_palace(ports.all_active_excitations(), settings)


def make_coil(case, name, conductor_model, cellsize):
    sys.path.insert(0, f'{HERE}/../../ground_cutout_inductor')
    import study
    os.makedirs(f'{HERE}/gds', exist_ok=True)
    gdspy.current_library = gdspy.GdsLibrary()              # the coil has the same cell names in every model
    study.HERE, study.XML = HERE, stackup(case)
    study.layout_file = lambda *a: f'{HERE}/gds/coil.gds'
    study.make_model(name, 'L2n0', 147.7, 30.0, False, conductor_model=conductor_model, refined_cellsize=cellsize)


if __name__ == '__main__':
    for case in CASES:
        for suffix, (conductor_model, cellsize) in MODELS.items():
            name = f'syn_{case}_{suffix}'
            if len(sys.argv) > 1 and not any(part in name for part in sys.argv[1:]):
                continue
            (make_coil if case.startswith('coil') else make_line)(case, name, conductor_model, cellsize)
