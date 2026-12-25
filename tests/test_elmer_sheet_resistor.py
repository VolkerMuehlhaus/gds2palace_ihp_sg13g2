"""Elmer EM models: a sheet resistor (Type="sheet" with a Resistor material) is a boundary with its sheet resistance.

    python -m pytest tests/test_elmer_sheet_resistor.py

Elmer has no keyword for ohm per square. A boundary with "Layer Electric Conductivity" and "Layer Thickness", and
without "Good Conductor BC", is a sheet with conductivity * thickness = 1/Rs.
"""
import os
import re

import pytest

from gds2palace import simulation_setup, stackup_reader, utilities
from gds2palace.util_gds_reader import all_polygons_list

STACKUP = utilities.get_stackup_path('SG13G2_FEM_300um.xml')
TM2, M1, RSIL, RHIGH = 134, 8, 314, 312


def create(tmp_path, creator, stackup=STACKUP, shapes=()):
    """a TopMetal2 line over a Metal1 plane with a via port at each end, and two resistor sheets next to it;
    preview only, no meshing. shapes: more rectangles (x1, y1, x2, y2, layer). Returns the model folder."""
    materials, dielectrics, metals = stackup_reader.read_substrate(stackup)
    ap = all_polygons_list()
    ap.add_rectangle(0, -10, 200, 10, TM2)
    ap.add_rectangle(-20, -40, 220, 40, M1)
    ap.add_rectangle(20, 60, 40, 70, RSIL)
    ap.add_rectangle(60, 60, 80, 70, RHIGH)
    for shape in shapes:
        ap.add_rectangle(*shape)
    ap.add_rectangle(0, -10, 0, 10, 201)
    ap.add_rectangle(200, -10, 200, 10, 202)
    ports = simulation_setup.all_simulation_ports()
    for n in (1, 2):
        ports.add_port(simulation_setup.simulation_port(portnumber=n, voltage=1, port_Z0=50, source_layernum=200 + n,
                                                        from_layername='Metal1', to_layername='TopMetal2', direction='z'))
    sim_path = utilities.create_sim_path(str(tmp_path), 'line', dirname='palace_model')
    settings = dict(unit=1e-6, margin=50, air_around=50, fpoint=[10e9], refined_cellsize=5, meshsize_max=70,
                    no_gui=True, preview_only=True,
                    simulation_ports=ports, materials_list=materials, dielectrics_list=dielectrics, metals_list=metals,
                    allpolygons=ap, sim_path=sim_path, model_basename='line')
    getattr(simulation_setup, creator)(ports.all_active_excitations(), settings)
    return sim_path


def boundaries(sim_path):
    """{name: {keyword: value}} of the boundary conditions in physics.sif"""
    with open(os.path.join(sim_path, 'physics.sif')) as f:
        text = f.read()
    found = {}
    for block in re.findall(r'Boundary Condition \d+\n(.*?)\nEnd', text, re.S):
        lines = [line.strip() for line in block.splitlines() if '=' in line and not line.strip().startswith('!')]
        values = dict(tuple(part.strip() for part in line.split('=', 1)) for line in lines)
        found[values['Name'].strip('"')] = values
    return found


def number(value):
    return float(value.replace('Real', '').replace('True', '1'))


@pytest.mark.parametrize('layer, ohm_per_square', [('RSIL', 7.0), ('RHIGH', 1360.0)])
def test_a_sheet_resistor_is_a_boundary_with_its_sheet_resistance(tmp_path, layer, ohm_per_square):
    sheet = boundaries(create(tmp_path, 'create_elmer'))[layer]
    conductance = number(sheet['Layer Electric Conductivity']) * number(sheet['Layer Thickness'])
    assert conductance == pytest.approx(1 / ohm_per_square, rel=1e-6)
    # with it, Elmer would take the conductivity for a thick conductor and not use the thickness
    assert 'Good Conductor BC' not in sheet


def test_a_metal_keeps_the_boundary_of_a_good_conductor(tmp_path):
    found = boundaries(create(tmp_path, 'create_elmer'))
    metals = [values for name, values in found.items() if name.startswith(('TopMetal2', 'Metal1'))]
    assert metals
    for metal in metals:
        assert metal['Good Conductor BC'] == 'True' and 'Layer Thickness' not in metal


def test_a_sheet_without_sheet_resistance_stops_the_model(tmp_path, capsys):
    with open(STACKUP) as f:
        text = f.read()
    assert text.count('Name="RSIL" Type="Resistor" Rs="7"') == 1
    stackup = tmp_path / 'no_rs.xml'
    stackup.write_text(text.replace('Name="RSIL" Type="Resistor" Rs="7"', 'Name="RSIL" Type="Resistor" Rs="0"'))
    with pytest.raises(SystemExit):
        create(tmp_path, 'create_elmer', str(stackup))
    assert 'RSIL' in capsys.readouterr().out
