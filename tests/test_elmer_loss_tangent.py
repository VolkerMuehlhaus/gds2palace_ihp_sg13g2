"""Elmer EM models leave out the dielectric loss tangent: a warning says so. Palace models use it.

    python -m pytest tests/test_elmer_loss_tangent.py
"""
import glob
import json
import os

import pytest

from test_elmer_sheet_resistor import STACKUP, create

SIO2 = 'Name="SiO2" Type="Dielectric" Permittivity="4.1" DielectricLossTangent="0.0"'


@pytest.fixture
def lossy_stackup(tmp_path):
    with open(STACKUP, encoding='utf-8') as f:
        text = f.read()
    assert text.count(SIO2) == 1
    path = tmp_path / 'lossy.xml'
    path.write_text(text.replace(SIO2, SIO2.replace('"0.0"', '"0.015"')), encoding='utf-8')
    return str(path)


def warnings(capsys):
    return [line for line in capsys.readouterr().out.splitlines() if 'WARNING' in line and 'loss tangent' in line]


def test_elmer_warns_once_and_names_the_material(tmp_path, capsys, lossy_stackup):
    create(tmp_path, 'create_elmer', lossy_stackup)
    found = warnings(capsys)
    assert len(found) == 1 and 'SiO2' in found[0]


def test_no_warning_without_a_loss_tangent(tmp_path, capsys):
    create(tmp_path, 'create_elmer')
    assert warnings(capsys) == []


def test_palace_uses_the_loss_tangent(tmp_path, capsys, lossy_stackup):
    sim_path = create(tmp_path, 'create_palace', lossy_stackup)
    assert warnings(capsys) == []
    with open(glob.glob(os.path.join(sim_path, 'config*.json'))[0]) as f:
        materials = json.load(f)['Domains']['Materials']
    assert [m['LossTan'] for m in materials if 'LossTan' in m] == [0.015]
