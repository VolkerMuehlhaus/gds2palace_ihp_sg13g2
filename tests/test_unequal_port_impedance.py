"""Ports of unequal impedance in scripts/combine_extend_snp.py: the _dc and _deembedded files.

scikit-rf writes one reference impedance per file and refuses a network with unequal port impedances, so these
files were not written (issue 153). They now have one impedance per port in the option line, as the main file.

    python -m pytest tests/test_unequal_port_impedance.py
"""
import json
import os
import sys

import numpy as np
import pytest
import skrf as rf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
sys.path.insert(0, HERE)
import combine_extend_snp as ce  # noqa: E402
import test_deembedding as wall_case  # noqa: E402

UNIT = 1e-6
# as gds2palace writes a sweep from 0 Hz: two low points, then the regular steps
F_SWEEP = np.concatenate(([10e6, 20e6], np.arange(1e9, 50.5e9, 1e9)))
PORTS = [{'portnumber': 1, 'Z0': 50, 'length': 5.0, 'width': 10.0, 'element': 1},
         {'portnumber': 2, 'Z0': 100, 'length': 3.6, 'width': 10.0, 'element': 1}]


def device_abcd(f):
    """series R + L between the ports, C to ground at both"""
    w = 2 * np.pi * f
    z = 2.0 + 1j * w * 1e-9
    y = 1j * w * 25e-15
    abcd = np.zeros((len(f), 2, 2), complex)
    abcd[:, 0, 0] = abcd[:, 1, 1] = 1 + z * y
    abcd[:, 0, 1] = z
    abcd[:, 1, 0] = y * (2 + z * y)
    return abcd


def series(f, inductance):
    abcd = np.zeros((len(f), 2, 2), complex)
    abcd[:, 0, 0] = abcd[:, 1, 1] = 1
    abcd[:, 0, 1] = 1j * 2 * np.pi * f * inductance
    return abcd


def network(f, abcd, z0):
    z0 = np.array(z0, dtype=complex) * np.ones((len(f), 2))
    return rf.Network(frequency=rf.Frequency.from_f(f, unit='hz'), s=rf.network.a2s(abcd, z0), z0=z0)


def write_main_file(path, nw, impedances):
    """the main Touchstone file as combine_extend_snp.py writes it: one R value per port"""
    with open(path, 'w') as f:
        f.write(f"#  HZ S DB R {' '.join(str(z) for z in impedances)}\n")
        for k, frequency in enumerate(nw.f):
            row = [repr(float(frequency))]
            for m, n in ((0, 0), (1, 0), (0, 1), (1, 1)):
                row += [repr(float(20 * np.log10(abs(nw.s[k, m, n])))), repr(float(np.degrees(np.angle(nw.s[k, m, n]))))]
            f.write(' ' + ' '.join(row) + '\n')


def option_line(path):
    lines = [line for line in open(path) if line.startswith('#')]
    assert len(lines) == 1
    return lines[0].split()


@pytest.mark.parametrize('impedances', [[50, 100], [50, 75, 100], [12.5, 50]])
def test_file_keeps_each_ports_impedance(tmp_path, impedances):
    n = len(impedances)
    rng = np.random.default_rng(3)
    s = 0.3 * (rng.standard_normal((4, n, n)) + 1j * rng.standard_normal((4, n, n)))
    nw = rf.Network(frequency=rf.Frequency.from_f([1e9, 2e9, 3e9, 4e9], unit='hz'), s=s, z0=impedances)
    nw.comments = 'port 1: something'
    name = str(tmp_path / f'net.s{n}p')
    ce.write_touchstone(nw, name, skrf_comment=True)
    assert option_line(name)[-n - 1:] == ['R'] + [f'{z:g}' for z in impedances]
    assert '!port 1: something' in open(name).read()
    back = rf.Network(name)
    assert np.allclose(back.z0, np.array(impedances)[None, :])
    assert np.allclose(back.s, s, atol=1e-8) and np.allclose(back.f, nw.f)


def test_equal_impedances_are_written_as_before(tmp_path):
    nw = network(F_SWEEP, device_abcd(F_SWEEP), [50, 50])
    ours, reference = str(tmp_path / 'a.s2p'), str(tmp_path / 'b.s2p')
    ce.write_touchstone(nw, ours, skrf_comment='text')
    nw.write_touchstone(reference, skrf_comment='text', form='db', write_noise=True)
    assert open(ours).read() == open(reference).read()


def test_dc_file_with_unequal_impedances(tmp_path):
    nw = network(F_SWEEP, device_abcd(F_SWEEP), [50, 100])
    name = str(tmp_path / 'model.s2p')
    write_main_file(name, nw, [50, 100.0])
    out_name = ce.extrapolate_to_DC(name)
    assert out_name == str(tmp_path / 'model_dc.s2p')
    out = rf.Network(out_name)
    assert np.allclose(out.z0, [[50, 100]])
    assert out.f[0] == 0 and np.allclose(out.f[1:], F_SWEEP) and np.allclose(out.s[1:], nw.s, atol=1e-8)
    # series resistance at 0 Hz: 2 ohm in this circuit
    assert abs((-1 / out.y[0, 1, 0]).real - 2.0) < 0.01


def test_port_inductance_is_removed_with_unequal_impedances(tmp_path):
    """the device with the estimated port inductance in series at each port: the _deembedded file is the device"""
    inductance = [ce.flat_strip_inductance(p['length'], p['width'], 0, UNIT) for p in PORTS]
    device = network(F_SWEEP, device_abcd(F_SWEEP), [50, 100])
    solved = network(F_SWEEP, series(F_SWEEP, inductance[0]) @ device_abcd(F_SWEEP) @ series(F_SWEEP, inductance[1]),
                     [50, 100])
    name = str(tmp_path / 'model.s2p')
    write_main_file(name, solved, [50, 100.0])
    ce.port_deembedding(name, True, {'unit': UNIT, 'ports': PORTS})
    out = rf.Network(str(tmp_path / 'model_deembedded.s2p'))
    assert np.allclose(out.z0, [[50, 100]])
    assert np.max(np.abs(out.s - device.s)) < 1e-7
    assert np.max(np.abs(solved.s - device.s)) > 1e-3      # the port inductance is seen in the data


def test_whole_conversion_with_unequal_impedances(tmp_path):
    """a Palace result with ports of 50 and 100 ohm: main file, _dc and both _deembedded files, as run_sim does"""
    solved = network(F_SWEEP, device_abcd(F_SWEEP), [50, 100])
    sim = tmp_path / 'model_data'
    wall_case.write_palace_csv(str(sim / 'output' / 'model' / 'port-S.csv'), F_SWEEP, solved.s)
    (sim / 'port_information.json').write_text(json.dumps({'ports': PORTS, 'unit': UNIT, 'name': 'model'}))
    wall_case.run_combine(sim)
    for name in ('model.s2p', 'model_dc.s2p', 'model_deembedded.s2p', 'model_dc_deembedded.s2p'):
        nw = rf.Network(str(sim / 'output' / 'model' / name))
        assert np.allclose(nw.z0, [[50, 100]]), name


def test_port_wall_calibration_with_unequal_impedances(tmp_path):
    """the standards have 50 ohm ports; the device's result and its _deembedded file keep the device's impedances"""
    sim, s_device = wall_case.make_case(tmp_path)
    csv = str(sim / 'output' / 'dev' / 'port-S.csv')
    f, s_solved = ce.read_palace_s(csv)
    frequency = rf.Frequency.from_f(f, unit='hz')
    solved = rf.Network(frequency=frequency, s=s_solved, z0=50)
    solved.renormalize([50, 100])
    wall_case.write_palace_csv(csv, f, solved.s)
    info = json.loads((sim / 'port_information.json').read_text())
    info['ports'][1]['Z0'] = 100
    (sim / 'port_information.json').write_text(json.dumps(info))
    wall_case.run_combine(sim)
    out = rf.Network(str(sim / 'output' / 'dev' / 'dev_deembedded.s2p'))
    assert np.allclose(out.z0, [[50, 100]])
    expected = rf.Network(frequency=frequency, s=s_device, z0=50)
    expected.renormalize([50, 100])
    assert np.max(np.abs(out.s - expected.s)) < 1e-6
    assert '!port 1: calibrated at port wall xmin' in (sim / 'output' / 'dev' / 'dev_deembedded.s2p').read_text()
