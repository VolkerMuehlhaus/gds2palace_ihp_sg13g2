"""Remove the ports and feed lines from the openEMS result of the MIM capacitor (double delay calibration, the same method and
functions as for port walls in gds2palace) and write a Touchstone file. Needs numpy and scikit-rf, not openEMS.

Usage: python calibrate.py [cell size in um, default 0.5] [resonance]      (after rfcmim_openems.py with the same options)"""
import os, sys
import numpy as np
import skrf as rf
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, '..', '..', '..', 'scripts'))
from combine_extend_snp import s2t, t2s, rev_t, shunt_t, series_t, port_from_double, deembed_s, _eig_fun

LINE, FEED = 80, 35          # um: shorter calibration line; feed line between each port and the capacitor
tag = f'{round(1000 * float(sys.argv[1] if len(sys.argv) > 1 else 0.5))}nm' + ('_resonance' if 'resonance' in sys.argv[2:] else '')


def load(name):              # without the point at 0 Hz
    d = np.load(os.path.join(here, 'output', f'{name}_{tag}.npz'))
    return d['f'][1:], d['S'][1:]


def port_and_feed(metal):
    """S-parameters of one port with its feed line, from the two calibration lines"""
    T1, T2 = (s2t(load(f'line_{metal}_{length}')[1]) for length in ('L', '2L'))
    T1i = np.linalg.inv(T1)
    Y, Z = port_from_double(T1i @ T2 @ T1i)
    port = shunt_t(Y) @ series_t(Z)
    line = np.linalg.inv(port) @ T1 @ np.linalg.inv(rev_t(port))
    return t2s(port @ _eig_fun(line, lambda w: np.exp(np.log(w) * FEED / LINE)))


f, S = load('cap')
S = (S + S.swapaxes(1, 2)) / 2
errors = np.zeros((len(f), 4, 4), complex)
for p, metal in enumerate(('TopMetal1', 'Metal5')):
    e = port_and_feed(metal)
    errors[:, p, p], errors[:, p, 2 + p], errors[:, 2 + p, p], errors[:, 2 + p, 2 + p] = e[:, 0, 0], e[:, 0, 1], e[:, 1, 0], e[:, 1, 1]
result = rf.Network(f=f, f_unit='Hz', s=deembed_s(S, errors), z0=50, name=f'rfcmim_openEMS_{tag}_deembedded')
result.write_touchstone(dir=os.path.join(here, '..', 'results'))

series = -1 / result.y[:, 1, 0]          # series element of the pi circuit
for f0 in (5.4e9, 18e9):
    k = np.argmin(abs(f - f0))
    print(f'{f[k] / 1e9:.1f} GHz: series R {series[k].real:.3f} ohm, Q {-series[k].imag / series[k].real:.0f}')
