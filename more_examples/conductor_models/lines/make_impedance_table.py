"""Table of the surface impedance for settings['conductor_model'] = 'surface_corrected' (gds2palace prototype).

For one straight trace, far from everything else, this finds the one impedance Zs on all faces of the hollow conductor
that gives the resistance and inductance of the solid conductor. It depends on two ratios only: width / thickness and
thickness / skin depth. So the table is made once, with thickness 1 um and 1e7 S/m, and is valid for every non-magnetic
metal and thickness. Both models are solved with fem2d.py (2D finite elements; the hollow conductor is a real hole).

Stored per width / thickness: the coefficients (all >= 0, so the impedance is passive) of
    Zs * sigma * t = R0 + L0 p + sum_k Rk p / (p + pk) + sum_k Gk pk / (p + pk),   p = j w mu0 sigma t^2
with the same poles pk for all widths, so that values between two widths can be interpolated.

    python make_impedance_table.py <width/thickness>     one width: writes table_parts/<ratio>.json (about a minute)
    python make_impedance_table.py --collect             writes ../../../workflow/gds2palace/surface_data/...json
Needs numpy, scipy and gmsh.
"""
import glob
import json
import os
import sys

import numpy as np
from scipy.optimize import nnls

import fem2d as F

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', '..', '..', 'workflow', 'gds2palace', 'surface_data', 'surface_impedance.json')
SIGMA, T = 1e7, 1.0
X = np.geomspace(0.03, 20, 26)                 # thickness / skin depth, calculated
XFAR = np.geomspace(25, 100, 6)                # extrapolated: the effect of the corners falls with x^(-1/3)
POLES = np.geomspace(2 * 0.1 ** 2, 2 * 300 ** 2, 22)
FLAT = 200.0                                   # from this width / thickness on: flat metal, no correction


def freq(x):
    return x ** 2 / (np.pi * F.MU0 * SIGMA * (T * F.UM) ** 2)


def basis(x):
    p = 2j * x ** 2
    return np.array([np.ones_like(p), p] + [p / (p + q) for q in POLES] + [q / (p + q) for q in POLES]).T


def fit(x, z):
    A, w = basis(x), 1 / np.abs(z)
    c, _ = nnls(np.vstack([A.real * w[:, None], A.imag * w[:, None]]), np.concatenate([z.real * w, z.imag * w]), maxiter=100000)
    e = basis(x) @ c / z - 1
    return c, float(np.abs(e).max())


def flat(x):
    return np.array([F.slab(freq(v), SIGMA, T) for v in x]) * SIGMA * T * F.UM


def one(ratio):
    w, h = ratio * T, 10 * max(ratio, 1) * T
    P, Ta, _, E, far = F.mesh(w, T, h, False, 0.04)
    K = F.tri(P, Ta)[0] / F.MU0
    M, B = F.line(P, E)
    M, B = M * F.UM, B * F.UM
    fix = (np.abs(P[:, 1]) < 1e-9) | (np.abs(P[:, 0] - far) < 1e-6 * far) | (np.abs(P[:, 1] - far) < 1e-6 * far)
    used = np.zeros(len(P), bool)
    used[Ta.ravel()] = True
    fr = np.where(used & ~fix)[0]
    Kr, Mr = K.tocsr()[fr][:, fr].tocsc(), M.tocsr()[fr][:, fr].tocsc()

    def hollow(f, zs):
        om = 2 * np.pi * f
        x = F.spl.spsolve(Kr + 1j * om / zs * Mr, B[fr] / zs)
        return 1 / (2 * (B.sum() / zs - 1j * om * (B[fr] / zs) @ x))

    z = []
    for v in X:
        f = freq(v)
        solid = F.solve(*F.mesh(w, T, h, True, min(0.12, 1 / v / 3)), f, SIGMA)[0]
        zs = F.slab(f, SIGMA, w * T / (w + T)) * 1.1
        for _ in range(15):
            a, b = hollow(f, zs), hollow(f, zs * (1 + 1e-4))
            d = (a - solid) / ((b - a) / (zs * 1e-4))
            zs -= d
            if abs(d) < 1e-7 * abs(zs):
                break
        z.append(zs)
    z = np.array(z) * SIGMA * T * F.UM
    # above the calculated range: Zs / Zs(thick metal) - 1 = k x^(-1/3), k from the last points
    thick = lambda x: (1 + 1j) * x
    k = np.mean((z[-3:] / thick(X[-3:]) - 1) * X[-3:] ** (1 / 3))
    x, z = np.r_[X, XFAR], np.r_[z, thick(XFAR) * (1 + k * XFAR ** (-1 / 3))]
    c, err = fit(x, z)
    os.makedirs(os.path.join(HERE, 'table_parts'), exist_ok=True)
    json.dump(dict(ratio=ratio, coefficients=c.tolist(), fit_error=err, x=x.tolist(), re=z.real.tolist(), im=z.imag.tolist()),
              open(os.path.join(HERE, 'table_parts', f'{ratio:g}.json'), 'w'))
    print(f'w/t {ratio:6g}: largest fit error {100 * err:.2f} %, Re Zs / Re Zs(thick metal) at t/skin 5, 20, 100: '
          + ', '.join(f'{np.interp(q, x, z.real) / q:.3f}' for q in (5, 20, 100)), flush=True)


def collect():
    parts = sorted((json.load(open(f)) for f in glob.glob(os.path.join(HERE, 'table_parts', '*.json'))), key=lambda p: p['ratio'])
    x = np.r_[X, XFAR]
    c, err = fit(x, flat(x))
    print(f'flat metal: fit error {100 * err:.2f} %')
    rows = [(p['ratio'], p['coefficients']) for p in parts if p['ratio'] < FLAT] + [(FLAT, c.tolist())]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({'about': "Surface impedance of hollow conductors, made by more_examples/conductor_models/lines/make_impedance_table.py",
               'poles': POLES.tolist(), 'width_to_thickness': [r for r, _ in rows], 'coefficients': [q for _, q in rows]},
              open(OUT, 'w', newline='\n'), indent=1)
    print(len(rows), 'widths ->', os.path.normpath(OUT))


if __name__ == '__main__':
    collect() if '--collect' in sys.argv else one(float(sys.argv[1]))
