"""Elmer S-parameters with ports of unequal size or impedance (scripts/combine_extend_snp.py).

Elmer writes ratios of field amplitudes, each normalized over its own port, and not power waves: with unequal
ports its matrix of a reciprocal device is not symmetric. The converter corrects that with the port sizes of
port_information.json.

    python -m pytest tests/test_elmer_unequal_ports.py
"""
import json
import math
import os
import sys

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import combine_extend_snp as ce  # noqa: E402

DATA = os.path.join(HERE, 'data', 'elmer_unequal_ports')
# the capacitor of DATA solved with Palace 0.20 (order 2, same mesh size), S21 at 1 GHz: magnitude, degrees
PALACE_S21_1GHZ = (0.39379, 66.149)


def write_elmer_result(folder, matrices):
    """scalar_results and scalar_results.names as Elmer's SaveScalars writes them, from {frequency in Hz: matrix}.
    matrix[i][j] is Elmer's entry "i+1 j+1"."""
    ports = len(next(iter(matrices.values())))
    pairs = [(i, j) for i in range(ports) for j in range(ports)]
    names = ['angular frequency'] + [f'cmf {i+1} {j+1}' for i, j in pairs] + [f'cmf im {i+1} {j+1}' for i, j in pairs]
    path = os.path.join(str(folder), 'scalar_results')
    with open(path + '.names', 'w') as f:
        f.write('Metadata for SaveScalars file: mesh/scalar_results\nVariables in columns of matrix: \n')
        for n, name in enumerate(names):
            f.write(f'{n+1:4d}: res: {name}\n')
    with open(path, 'w') as f:
        for frequency, matrix in matrices.items():
            row = [2 * math.pi * frequency] + [matrix[i][j].real for i, j in pairs] + [matrix[i][j].imag for i, j in pairs]
            f.write(' '.join(f'{value:.12E}' for value in row) + '\n')
    return path + '.names'


def as_elmer_writes(s, ports):
    """Elmer's matrix for the S-matrix s (s[m][n]: response at m, drive at n): its entry [n][m] is the drive at n,
    a field amplitude ratio (the factor), with the time factor exp(-i w t) (the conjugate)."""
    k = [p['Z0'] * p['width'] / p['length'] for p in ports]
    size = len(s)
    return [[np.conj(s[m][n]) * math.sqrt(k[m] / k[n]) for m in range(size)] for n in range(size)]


def read(names_file, ports):
    """The S-matrices that the converter reads, per frequency in GHz"""
    freq, s_db, s_arg = [], [], []
    num_ports, unit = ce.parse_elmer_results(names_file, freq, s_db, s_arg, ports)
    assert unit == 'GHz'
    result = {}
    for f, db, arg in zip(freq, s_db, s_arg):
        result[round(f, 6)] = np.array([[10 ** (db[f'{m+1} {n+1}'] / 20) * np.exp(1j * math.radians(arg[f'{m+1} {n+1}']))
                                         for n in range(num_ports)] for m in range(num_ports)])
    return result


def series_impedance(z, z1, z2):
    """S-matrix of an impedance z between port 1 (reference z1) and port 2 (reference z2)"""
    total = z + z1 + z2
    through = 2 * math.sqrt(z1 * z2) / total
    return np.array([[(z + z2 - z1) / total, through], [through, (z + z1 - z2) / total]])


UNEQUAL = [{'portnumber': 1, 'Z0': 50, 'length': 4.97, 'width': 10.0},
           {'portnumber': 2, 'Z0': 100, 'length': 3.63, 'width': 5.0}]


def test_unequal_ports_give_the_power_wave_matrix(tmp_path):
    s = series_impedance(20 - 300j, 50, 100)
    names_file = write_elmer_result(tmp_path, {1e9: as_elmer_writes(s, UNEQUAL)})
    got = read(names_file, UNEQUAL)[1.0]
    assert np.allclose(got, s, atol=1e-9)
    assert abs(got[0, 1] - got[1, 0]) < 1e-9


def test_what_elmer_writes_is_not_symmetric_for_these_ports():
    """the reason for the correction: the test data must show the effect"""
    raw = as_elmer_writes(series_impedance(20 - 300j, 50, 100), UNEQUAL)
    assert abs(raw[0][1] / raw[1][0]) == pytest.approx((100 * 5.0 / 3.63) / (50 * 10.0 / 4.97))


def test_drive_and_response_port_are_not_swapped(tmp_path):
    """Elmer's entry "i j" is the drive at port i. A matrix that is not symmetric shows a swap."""
    ports = UNEQUAL + [{'portnumber': 3, 'Z0': 50, 'length': 2.0, 'width': 8.0}]
    rng = np.random.default_rng(1)
    s = 0.3 * (rng.standard_normal((3, 3)) + 1j * rng.standard_normal((3, 3)))
    names_file = write_elmer_result(tmp_path, {1e9: as_elmer_writes(s, ports), 5e9: as_elmer_writes(2 * s, ports)})
    got = read(names_file, ports)
    assert np.allclose(got[1.0], s, atol=1e-9)
    assert np.allclose(got[5.0], 2 * s, atol=1e-9)


def test_equal_ports_stay_as_they_were(tmp_path, capsys):
    ports = [{'portnumber': n, 'Z0': 50, 'length': 4.0, 'width': 10.0} for n in (1, 2)]
    s = series_impedance(20 - 300j, 50, 50)
    names_file = write_elmer_result(tmp_path, {1e9: as_elmer_writes(s, ports)})
    with_ports = read(names_file, ports)[1.0]
    assert 'WARNING' not in capsys.readouterr().out
    without = read(names_file, None)[1.0]
    assert np.allclose(with_ports, s, atol=1e-9)
    assert np.allclose(without, s, atol=1e-9)


def test_an_elmer_that_writes_power_waves_is_left_alone(tmp_path, capsys):
    """when Elmer corrects this itself (its issue 1044), the conversion must not be done twice"""
    s = series_impedance(20 - 300j, 50, 100)
    equal = [dict(port, Z0=50, length=4.0, width=10.0) for port in UNEQUAL]
    names_file = write_elmer_result(tmp_path, {1e9: as_elmer_writes(s, equal), 2e9: as_elmer_writes(s, equal)})
    got = read(names_file, UNEQUAL)
    assert 'power waves already' in capsys.readouterr().out
    assert np.allclose(got[1.0], s, atol=1e-9) and np.allclose(got[2.0], s, atol=1e-9)


def test_the_conversion_is_reported(tmp_path, capsys):
    s = series_impedance(20 - 300j, 50, 100)
    read(write_elmer_result(tmp_path, {1e9: as_elmer_writes(s, UNEQUAL)}), UNEQUAL)
    assert 'converted to power waves' in capsys.readouterr().out


def test_ports_without_transmission_are_not_converted():
    assert not ce.elmer_needs_power_waves([[[0.5, 0], [0, 0.5]]], [100.0, 140.0])


@pytest.mark.parametrize('ports', [None, UNEQUAL[:1], [dict(UNEQUAL[0]), {'portnumber': 2, 'Z0': 50}],
                                   [dict(UNEQUAL[0]), dict(UNEQUAL[1], length=0)]])
def test_without_port_sizes_there_is_a_warning(tmp_path, capsys, ports):
    s = series_impedance(20 - 300j, 50, 100)
    names_file = write_elmer_result(tmp_path, {1e9: as_elmer_writes(s, UNEQUAL)})
    read(names_file, ports)
    assert 'WARNING: no port sizes' in capsys.readouterr().out


def test_solved_capacitor_with_unequal_ports_is_reciprocal():
    """A MIM capacitor solved with ElmerSolver 26.2: via ports of 4.97 um x 10 um and 3.63 um x 5 um.
    What Elmer wrote differs by the ratio of the ports' width/length between the two directions."""
    with open(os.path.join(DATA, 'port_information.json')) as f:
        ports = json.load(f)['ports']
    names_file = os.path.join(DATA, 'mesh', 'scalar_results.names')
    raw = read(names_file, None)
    got = read(names_file, ports)
    assert len(got) == 3
    for f in got:
        # as written: the response at port 2 for a drive at port 1 is too large, the other direction too small
        assert abs(raw[f][1, 0] / raw[f][0, 1]) == pytest.approx((5.0 / 3.63) / (10.0 / 4.9703), rel=1e-6)
        assert abs(got[f][0, 1] - got[f][1, 0]) < 1e-6 * abs(got[f][0, 1])
    # against the same capacitor solved with Palace
    assert abs(got[1.0][1, 0]) == pytest.approx(PALACE_S21_1GHZ[0], rel=2e-3)
    assert math.degrees(np.angle(got[1.0][1, 0])) == pytest.approx(PALACE_S21_1GHZ[1], abs=0.2)
