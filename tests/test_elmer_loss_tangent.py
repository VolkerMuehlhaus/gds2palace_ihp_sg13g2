"""Loss tangent of dielectrics, of the stack and drawn (Type="dielectric"). Elmer EM models write it as
"relative permittivity im" = permittivity * tan delta, Palace models as "LossTan". A material that also has a
conductivity gets only the loss tangent, for both solvers.

    python -m pytest tests/test_elmer_loss_tangent.py
"""
import glob
import json
import os
import re

import pytest

from gds2palace import utilities
from test_elmer_sheet_resistor import STACKUP, create

SIO2 = 'Name="SiO2" Type="Dielectric" Permittivity="4.1" DielectricLossTangent="0.0"'
PASSI3D = utilities.get_stackup_path('SG13G2_FEM_300um_passi3D.xml')
OXIDE_ABOVE_LINE = (0, -10, 200, 10, 900)      # on SiO2_above_TM2, a layer with Type="dielectric"


def lossy(tmp_path, stackup=STACKUP, more=''):
    """copy of the stackup with a loss tangent of 0.015 for SiO2, and more attributes"""
    with open(stackup, encoding='utf-8') as f:
        text = f.read()
    assert text.count(SIO2) == 1
    path = tmp_path / 'lossy.xml'
    path.write_text(text.replace(SIO2, SIO2.replace('"0.0"', '"0.015"') + more), encoding='utf-8')
    return str(path)


def elmer_bodies(sim_path):
    """{name of the body: {keyword: value} of its material} in physics.sif"""
    with open(os.path.join(sim_path, 'physics.sif'), encoding='utf-8') as f:
        text = f.read()

    def blocks(kind):
        return [dict(tuple(part.strip() for part in line.split('=', 1)) for line in block.splitlines())
                for block in re.findall(rf'^{kind} \d+\n(.*?)\nEnd', text, re.S | re.M)]
    materials = blocks('Material')
    return {body['Name'].strip('"'): materials[int(body['material']) - 1] for body in blocks('Body')}


def palace_materials(sim_path):
    with open(glob.glob(os.path.join(sim_path, 'config*.json'))[0]) as f:
        return json.load(f)['Domains']['Materials']


def is_sio2(material):
    return material['name'] == 'string "SiO2"'


def test_elmer_writes_the_imaginary_permittivity(tmp_path, capsys):
    bodies = elmer_bodies(create(tmp_path, 'create_elmer', lossy(tmp_path)))
    sio2 = [m for m in bodies.values() if is_sio2(m)]
    assert sio2
    for material in sio2:
        assert float(material['relative permittivity']) == 4.1
        assert float(material['relative permittivity im']) == pytest.approx(4.1 * 0.015)
    assert not any('relative permittivity im' in m for m in bodies.values() if not is_sio2(m))
    assert 'loss tangent' not in capsys.readouterr().out


def test_no_imaginary_permittivity_without_a_loss_tangent(tmp_path):
    bodies = elmer_bodies(create(tmp_path, 'create_elmer'))
    assert not any('relative permittivity im' in m for m in bodies.values())


def test_palace_uses_the_loss_tangent(tmp_path):
    materials = palace_materials(create(tmp_path, 'create_palace', lossy(tmp_path)))
    assert [m['LossTan'] for m in materials if 'LossTan' in m] == [0.015]


def test_drawn_dielectric_in_elmer(tmp_path):
    bodies = elmer_bodies(create(tmp_path, 'create_elmer', lossy(tmp_path, PASSI3D), [OXIDE_ABOVE_LINE]))
    assert float(bodies['SiO2_above_TM2']['relative permittivity im']) == pytest.approx(4.1 * 0.015)


def test_drawn_dielectric_in_palace(tmp_path):
    materials = palace_materials(create(tmp_path, 'create_palace', lossy(tmp_path, PASSI3D), [OXIDE_ABOVE_LINE]))
    sio2 = [m for m in materials if m['Permittivity'] == 4.1]
    assert len(sio2) == 2                       # the oxide of the stack and the drawn one
    assert [m.get('LossTan') for m in sio2] == [0.015, 0.015]


def test_loss_tangent_and_conductivity_in_elmer(tmp_path):
    bodies = elmer_bodies(create(tmp_path, 'create_elmer', lossy(tmp_path, more=' Conductivity="0.5"')))
    for material in (m for m in bodies.values() if is_sio2(m)):
        assert 'relative permittivity im' in material and float(material['electric conductivity']) == 0
    assert float(bodies['Substrate']['electric conductivity']) > 0


def test_loss_tangent_and_conductivity_in_palace(tmp_path):
    materials = palace_materials(create(tmp_path, 'create_palace', lossy(tmp_path, more=' Conductivity="0.5"')))
    sio2, = [m for m in materials if m['Permittivity'] == 4.1]
    assert sio2['LossTan'] == 0.015 and 'Conductivity' not in sio2
