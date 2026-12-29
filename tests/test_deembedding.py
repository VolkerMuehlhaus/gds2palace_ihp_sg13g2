"""Calibrated de-embedding in scripts/combine_extend_snp.py, checked with ideal circuits: a known port, line and device
are turned into Palace result files, and the de-embedding must give the device back. No Palace needed.

    python -m pytest tests/test_deembedding.py
"""
import json
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import combine_extend_snp as ce  # noqa: E402
import skrf as rf  # noqa: E402

F_DEV = np.linspace(1e9, 100e9, 12)
F_STD = np.array([5e9, 20e9, 100e9])
F_STD_LOW = np.array([1e9, 5e9, 20e9, 100e9])   # with the model's lowest frequency, as gds2palace writes them
# gds2palace 0.11.1: nine frequencies from fmax/100 to fmax, and the model's lowest frequency before them
F_STD_NINE = np.array([0.1e9, 1e9, 2e9, 3e9, 5e9, 10e9, 20e9, 40e9, 70e9, 100e9])
UNIT = 1e-6


def port_elements(f):
    """a 2-line port group: shunt C with coupling, small series L with coupling"""
    w = 2 * np.pi * f[:, None, None]
    C = np.array([[3.0e-15, -0.4e-15], [-0.4e-15, 2.8e-15]])
    Ls = np.array([[0.20e-12, 0.05e-12], [0.05e-12, 0.25e-12]])
    return 1j * w * C, 1j * w * Ls


def line_t(f, length, loss=False, thin_ground=False):
    """coupled 2-line section, length in drawing units: T = expm(K length), K = [[0, Z'], [Y', 0]]"""
    w = 2 * np.pi * f[:, None, None]
    Lp = np.array([[0.45e-6, 0.10e-6], [0.10e-6, 0.45e-6]])           # H/m
    if thin_ground:
        # a line over a thin ground: the inductance rises towards low frequency, here by 40 % below about 3 GHz
        Lp = Lp * (1 + 0.4 / (1 + (f[:, None, None] / 3e9) ** 2))
    Cp = np.array([[0.20e-9, -0.04e-9], [-0.04e-9, 0.20e-9]])         # F/m
    # loss: skin effect, R' ~ sqrt(f); loss 'dc': a thin line, R' flat at low frequency and ~ sqrt(f) above 10 GHz
    Rp = {False: 0, True: 2e3 * np.sqrt(f[:, None, None] / 1e9),
          'dc': 6e3 * np.sqrt(1 + f[:, None, None] / 10e9)}[loss]
    Zp = 1j * w * Lp + np.eye(2) * Rp
    Yp = 1j * w * Cp
    K = ce._join(np.zeros_like(Zp), Zp, Yp, np.zeros_like(Yp)) * (length * UNIT)
    return ce._eig_fun(K, np.exp)


def dut_s(f):
    """a reciprocal, lossy 2-port: a coil-like series RL between the two ports with shunt C to ground at both"""
    w = 2 * np.pi * f
    z = 2.0 + 1j * w * 230e-12
    y = 1j * w * 20e-15
    Y = np.zeros((len(f), 2, 2), dtype=complex)
    Y[:, 0, 0] = Y[:, 1, 1] = 1 / z + y
    Y[:, 0, 1] = Y[:, 1, 0] = -1 / z
    I = np.eye(2)
    return (I - 50 * Y) @ np.linalg.inv(I + 50 * Y)


def embed(S_dut, Se):
    s11, s12, s21, s22 = ce._blocks(Se)
    I = np.eye(S_dut.shape[-1])
    return s11 + s12 @ S_dut @ np.linalg.inv(I - s22 @ S_dut) @ s21


def write_palace_csv(path, f, S):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    n = S.shape[-1]
    names = [(i, j) for j in range(n) for i in range(n)]
    head = '        f (GHz),' + ''.join(f'  |S[{i + 1}][{j + 1}]| (dB),  arg(S[{i + 1}][{j + 1}]) (deg.),' for i, j in names)
    with open(path, 'w') as fh:
        fh.write(head + '\n')
        for k in range(len(f)):
            row = [f'{f[k] / 1e9:.8e}']
            for i, j in names:
                row += [f'{20 * np.log10(abs(S[k, i, j])):+.12e}', f'{np.degrees(np.angle(S[k, i, j])):+.12e}']
            fh.write(', '.join(row) + ',\n')


def make_case(tmp_path, shift=0.0, loss=False, interior=False, extension=0.0, f_std=F_STD, thin_ground=False,
              bad_standards_below=0.0):
    """sim folder with port_information.json, the two standards' results and the device's result"""
    sim = tmp_path / 'dev_data'
    L = 200.0
    Ys, Zs = port_elements(f_std)
    P = ce.shunt_t(Ys) @ ce.series_t(Zs)
    for name, factor in (('cal_xmin_L', 1), ('cal_xmin_2L', 2)):
        T = P @ line_t(f_std, factor * L, loss, thin_ground) @ ce.rev_t(P)
        if bad_standards_below:
            # a solver that is not accurate at low frequency: there, the standards see a port with 1.5 x the capacitance
            Pb = ce.shunt_t(1.5 * Ys) @ ce.series_t(Zs)
            Tb = Pb @ line_t(f_std, factor * L, loss, thin_ground) @ ce.rev_t(Pb)
            T = np.where((f_std < bad_standards_below)[:, None, None], Tb, T)
        write_palace_csv(str(sim / 'output' / f'dev_{name}' / 'port-S.csv'), f_std, ce.t2s(T))
    Ys, Zs = port_elements(F_DEV)
    E = ce.shunt_t(Ys) @ ce.series_t(Zs) @ line_t(F_DEV, shift + extension, loss, thin_ground)
    S_dut = dut_s(F_DEV)
    if interior:
        # 3-port device: ports 1 and 3 on the wall, port 2 interior with the estimated port inductance
        S3 = np.zeros((len(F_DEV), 3, 3), dtype=complex)
        S3[:, np.ix_([0, 2], [0, 2])[0], np.ix_([0, 2], [0, 2])[1]] = S_dut
        S3[:, 1, 1] = -0.3 + 0.2j
        S_dut = S3
        Lest = ce.flat_strip_inductance(1.0, 10.0, 0, UNIT)
        e_wall = ce.t2s(E)
        e_int = ce.t2s(ce.series_t((1j * 2 * np.pi * F_DEV * Lest)[:, None, None]))
        Se = np.zeros((len(F_DEV), 6, 6), dtype=complex)
        for a, pa in enumerate([0, 2]):
            for b, pb in enumerate([0, 2]):
                Se[:, pa, pb], Se[:, pa, 3 + pb] = e_wall[:, a, b], e_wall[:, a, 2 + b]
                Se[:, 3 + pa, pb], Se[:, 3 + pa, 3 + pb] = e_wall[:, 2 + a, b], e_wall[:, 2 + a, 2 + b]
        Se[:, 1, 1], Se[:, 1, 4], Se[:, 4, 1], Se[:, 4, 4] = e_int[:, 0, 0], e_int[:, 0, 1], e_int[:, 1, 0], e_int[:, 1, 1]
        ports_wall = [1, 3]
    else:
        Se = ce.t2s(E)
        ports_wall = [1, 2]
    S_meas = embed(S_dut, Se)
    write_palace_csv(str(sim / 'output' / 'dev' / 'port-S.csv'), F_DEV, S_meas)
    ports = [{'portnumber': p, 'Z0': 50, 'length': 1.0, 'width': 10.0, 'element': 1} for p in range(1, S_dut.shape[-1] + 1)]
    info = {'ports': ports, 'unit': UNIT, 'name': 'dev', 'port_walls': [{
        'side': 'xmin', 'ports': ports_wall, 'D': 50.0, 'L': L, 'shift': shift, 'extension': extension, 'eps_max': 11.9, 'fmax_GHz': 100.0,
        'port_details': [{'portnumber': p, 'gap': 1.0} for p in ports_wall], 'warnings': [],
        'standards': [{'name': n, 'model': f'dev_{n}', 'output': f'output/dev_{n}', 'length': L * k}
                      for n, k in (('cal_xmin_L', 1), ('cal_xmin_2L', 2))]}]}
    (sim / 'port_information.json').write_text(json.dumps(info))
    return sim, S_dut


def run_combine(sim):
    cwd = os.getcwd()
    try:
        os.chdir(sim)
        ce.main()
    finally:
        os.chdir(cwd)


def test_round_trip_s_t():
    rng = np.random.default_rng(1)
    A = rng.normal(size=(3, 4, 4)) + 1j * rng.normal(size=(3, 4, 4))
    S = 0.3 * (A + A.swapaxes(-1, -2)) / 2
    assert np.max(np.abs(ce.t2s(ce.s2t(S)) - S)) < 1e-12


def test_deembed_s_inverts_embedding():
    Ys, Zs = port_elements(F_DEV)
    Se = ce.t2s(ce.shunt_t(Ys) @ ce.series_t(Zs))
    S = dut_s(F_DEV)
    assert np.max(np.abs(ce.deembed_s(embed(S, Se), Se) - S)) < 1e-10


def test_deembed_s_at_dc_with_a_shorted_device():
    """at DC the coil is a short between its ports: Y is singular, the S-domain removal is not"""
    S = np.array([[[0, 1], [1, 0]]], dtype=complex)
    Se = ce.t2s(ce.shunt_t(np.zeros((1, 2, 2), dtype=complex)) @ ce.series_t(np.zeros((1, 2, 2), dtype=complex)))
    assert np.max(np.abs(ce.deembed_s(S, Se) - S)) < 1e-12


@pytest.mark.parametrize('shift', [0.0, 60.0])
def test_calibrated_deembedding_recovers_the_device(tmp_path, shift):
    sim, S_dut = make_case(tmp_path, shift=shift)
    run_combine(sim)
    out = rf.Network(str(sim / 'output' / 'dev' / 'dev_deembedded.s2p'))
    assert np.max(np.abs(out.s - S_dut)) < 1e-6
    text = (sim / 'output' / 'dev' / 'dev_deembedded.s2p').read_text()
    where = 'at the wall' if not shift else '60 um into the layout'
    assert f'!port 1: calibrated at port wall xmin, reference plane {where}' in text
    side = json.loads((sim / 'output' / 'dev' / 'dev_deembedding.json').read_text())
    wall = side['port_walls'][0]
    assert abs(wall['port_C_fF'][1][0][0] - 3.0) < 1e-3 and abs(wall['port_series_L_pH'][1][1][1] - 0.25) < 1e-3
    assert [m['mode'] for m in wall['line']] == ['common', 'differential']
    assert wall['calibration_doubtful'] == []


def test_standards_are_not_processed_as_devices(tmp_path):
    sim, _ = make_case(tmp_path)
    run_combine(sim)
    assert not list((sim / 'output' / 'dev_cal_xmin_L').glob('*.s*p'))


def test_interior_port_gets_the_estimated_inductance(tmp_path):
    sim, S_dut = make_case(tmp_path, interior=True)
    run_combine(sim)
    out = rf.Network(str(sim / 'output' / 'dev' / 'dev_deembedded.s3p'))
    assert np.max(np.abs(out.s - S_dut)) < 1e-6
    text = (sim / 'output' / 'dev' / 'dev_deembedded.s3p').read_text()
    assert '!port 2: estimated port inductance' in text and 'Terman' not in text


def test_interior_tube_port_keeps_its_inductance(tmp_path):
    """a tube port stands for a conductor: nothing is removed there, and the ports at the wall are calibrated as before"""
    sim, S_dut = make_case(tmp_path, interior=True)
    path = sim / 'port_information.json'
    info = json.loads(path.read_text())
    wall = info['ports'].pop(1)
    info['ports'] += [dict(wall, element=k, tube=True) for k in (1, 2, 3, 4)]
    path.write_text(json.dumps(info))
    run_combine(sim)

    # expected: the device with the inductance that make_case put in series at port 2
    L = ce.flat_strip_inductance(1.0, 10.0, 0, UNIT)
    e = ce.t2s(ce.series_t((1j * 2 * np.pi * F_DEV * L)[:, None, None]))
    Se = np.zeros((len(F_DEV), 6, 6), dtype=complex)
    for k in (0, 2):
        Se[:, k, 3 + k] = Se[:, 3 + k, k] = 1
    Se[:, 1, 1], Se[:, 1, 4], Se[:, 4, 1], Se[:, 4, 4] = e[:, 0, 0], e[:, 0, 1], e[:, 1, 0], e[:, 1, 1]
    expected = embed(S_dut, Se)
    out_name = sim / 'output' / 'dev' / 'dev_deembedded.s3p'
    out = rf.Network(str(out_name))
    assert np.max(np.abs(out.s - expected)) < 1e-6
    assert np.max(np.abs(expected - S_dut)) > 1e-4           # the inductance is seen in the data
    lines = out_name.read_text().splitlines()
    assert lines[1] == '!port 2: not de-embedded (tube port, stands for a conductor)'
    assert lines[0].startswith('!port 1: calibrated') and lines[2].startswith('!port 3: calibrated')


def strip_by_integration(length, width, n=20000):
    """The same inductance from its definition, uniform current in a strip without thickness: mu0 / (4 pi width^2) times
    the integral of 1/distance over all pairs of points. Along the strip in closed form, across it numerically."""
    edges = width * np.linspace(0, 1, n + 1)**3             # finer where the two filaments are close
    y = (edges[1:] + edges[:-1]) / 2
    pair = 2 * (length * np.arcsinh(length / y) - np.sqrt(length**2 + y**2) + y)
    return 1e-7 * UNIT * np.sum(2 * (width - y) * pair * np.diff(edges)) / width**2


@pytest.mark.parametrize('length, width', [(10, 1), (7.71, 12), (1, 1), (0.64, 4.96), (1, 20), (1.57, 81.1), (0.54, 122.8)])
def test_inductance_of_a_flat_strip(length, width):
    """narrow and wide ports. The formula used until December 2026 gave 5 pH for the last one, the strip has 0.003"""
    assert ce.flat_strip_inductance(length, width, 0, UNIT) == pytest.approx(strip_by_integration(length, width), rel=2e-3)


def test_a_wider_port_has_less_inductance():
    values = [ce.flat_strip_inductance(1, width, 0, UNIT) for width in (0.1, 1, 3, 10, 30, 100, 1000)]
    assert all(b < a for a, b in zip(values, values[1:])) and values[-1] > 0
    # long and narrow: the known limit 2e-7 l (ln(2 l / w) + 1/2)
    assert ce.flat_strip_inductance(100, 1, 0, UNIT) == pytest.approx(2e-7 * 100e-6 * (np.log(200) + 0.5), rel=0.01)


def test_wide_port_against_a_port_wall_calibration():
    """the ports of gds2palace's example calibrated_boxwall_ports (zero_length_thru), 1.08 x 15 um: the calibration in
    Palace found 0.09 pH at 50 GHz. The estimate knows no return path, so it is not exact, but it must have the right size
    (it was 0.36 pH until December 2026)"""
    assert 0.045e-12 < ce.flat_strip_inductance(1.08, 15.0, 0, UNIT) < 0.18e-12


@pytest.mark.parametrize('loss', [True, 'dc'])
def test_lossy_line_with_shift_is_close(tmp_path, loss):
    """the line's A is interpolated between the standards' frequencies, the real part linear in sqrt(f): close for skin
    effect loss, and for a thin line whose resistance is flat down to the model's lowest frequency"""
    sim, S_dut = make_case(tmp_path, shift=60.0, loss=loss, f_std=F_STD_LOW)
    run_combine(sim)
    out = rf.Network(str(sim / 'output' / 'dev' / 'dev_deembedded.s2p'))
    assert np.max(np.abs(out.s - S_dut)) < 2e-3


def test_line_inductance_below_a_twentieth_of_fmax(tmp_path):
    """a line over a thin ground, its inductance rising below 3 GHz, with a long reference plane shift: with the
    standards' points between fmax/100 and fmax/20 the shift follows the line (with fmax/20, fmax/5 and fmax only, the
    inductance at 1 GHz was that of 5 GHz, and the error 10 times larger)"""
    errors = {}
    for name, f_std in (('nine', F_STD_NINE), ('three', F_STD_LOW)):
        sim, S_dut = make_case(tmp_path / name, shift=400.0, thin_ground=True, f_std=f_std)
        run_combine(sim)
        out = rf.Network(str(sim / 'output' / 'dev' / 'dev_deembedded.s2p'))
        errors[name] = np.max(np.abs(out.s - S_dut))
    assert errors['nine'] < 1e-3 and errors['three'] > 5 * errors['nine']
    sidecar = json.loads((tmp_path / 'nine' / 'dev_data' / 'output' / 'dev' / 'dev_deembedding.json').read_text())['port_walls'][0]
    assert sidecar['frequencies_GHz'] == [1, 2, 3, 5, 10, 20, 40, 70, 100]
    assert sidecar['line_resistance_also_solved_at_GHz'] == [0.1] and sidecar['low_points_not_used_for_L_and_C_GHz'] == []


def test_low_points_that_disagree_are_used_for_resistance_only(tmp_path, capsys):
    """standards that are wrong below 2.5 GHz (the port's capacitance 1.5 times that at fmax/20): the points at 1 and
    2 GHz are not used for L and C, the one at 3 GHz is, and the report says so"""
    sim, S_dut = make_case(tmp_path, shift=60.0, f_std=F_STD_NINE, bad_standards_below=2.5e9)
    run_combine(sim)
    sidecar = json.loads((sim / 'output' / 'dev' / 'dev_deembedding.json').read_text())['port_walls'][0]
    assert sidecar['frequencies_GHz'] == [3, 5, 10, 20, 40, 70, 100]
    assert sidecar['low_points_not_used_for_L_and_C_GHz'] == [1, 2]
    assert sidecar['line_resistance_also_solved_at_GHz'] == [0.1, 1, 2]
    assert "the standards at 1, 2 GHz don't agree" in capsys.readouterr().out
    out = rf.Network(str(sim / 'output' / 'dev' / 'dev_deembedded.s2p'))
    assert np.max(np.abs(out.s - S_dut)) < 2e-3


def test_line_loss_at_the_lowest_frequency_is_removed(tmp_path):
    """a thin feed line, flat resistance at low frequency: with the standards solved at the model's lowest frequency,
    the shift removes the line's resistance there (0.36 ohm per line here; extrapolated with sqrt(f) from 5 GHz, only
    a part of it was removed)"""
    sim, S_dut = make_case(tmp_path, shift=60.0, loss='dc', f_std=F_STD_LOW)
    run_combine(sim)
    out = rf.Network(str(sim / 'output' / 'dev' / 'dev_deembedded.s2p'))
    assert np.max(np.abs(out.s[0] - S_dut[0])) < 1e-6


def test_missing_standards_write_no_deembedded_file(tmp_path, capsys):
    sim, _ = make_case(tmp_path)
    os.remove(sim / 'output' / 'dev_cal_xmin_2L' / 'port-S.csv')
    run_combine(sim)
    assert not (sim / 'output' / 'dev' / 'dev_deembedded.s2p').exists()
    assert 'calibrated de-embedding not possible' in capsys.readouterr().out


def test_extension_puts_the_reference_plane_back_at_the_layout_edge(tmp_path):
    """the port wall moved 40 outward: the extended feed is removed like a shift"""
    sim, S_dut = make_case(tmp_path, extension=40.0)
    run_combine(sim)
    out = rf.Network(str(sim / 'output' / 'dev' / 'dev_deembedded.s2p'))
    assert np.max(np.abs(out.s - S_dut)) < 1e-6
    text = (sim / 'output' / 'dev' / 'dev_deembedded.s2p').read_text()
    assert 'reference plane at the layout edge (port wall moved 40 um outward, feed extended)' in text
