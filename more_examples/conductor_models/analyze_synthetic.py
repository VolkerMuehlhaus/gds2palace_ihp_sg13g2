"""Made-up cases (synthetic/make_synthetic_models.py): copper, planes, neighbouring traces and port walls.

Coils: peak Q and the resistance of the differential impedance. Lines: series resistance and inductance of the line,
-1/Y21, of the 200 um line. Port walls: the same after the calibrated de-embedding (run_sim in the model folder;
its <model>_deembedded.s2p is results/<model>/calibrated.s2p). Everything relative to 'solve_inside_skin' at a 1 um mesh.
Usage: imported by analyze.py, or  python analyze_synthetic.py
"""
import os

import numpy as np
import skrf as rf

import study_data as D

LABELS = {'surface': 'surface_mesh2', 'hybrid': 'hybrid_mesh2'}
REFERENCE = 'solve_inside_skin_mesh1'
CASES = {   # case: (title, first port of the evaluated line)
    'coil_cu3': ('Copper coil, 3 um thick', 0), 'coil_cu6': ('Copper coil, 6 um thick', 0),
    'line_over_metal1': ('Line over a Metal1 plane', 0),
    'line_over_plane': ('Line over a thick plane', 0),
    'plane_between_lines': ('Plane between two lines: upper line', 0),
    'plane_between_lines ': ('Plane between two lines: lower line', 2),
    'stacked_opposite': ('Stacked lines, opposite currents', 0), 'stacked_same': ('Stacked lines in parallel', 0),
    'coplanar': ('Coplanar line, 3 um gap', 0), 'walls_ground': ('Port walls: line over ideal ground', 0),
    'walls_plane': ('Port walls: line over a thick plane', 0)}
COIL_FREQS = np.array([0.5, 1, 2, 5, 10]) * 1e9          # their self-resonances are at 18 and 20 GHz


def impedance(case, model, port):
    """(frequencies, R, L, peak Q or None) of one run, or None if it is missing"""
    name = f'syn_{case.strip()}_{model}'
    folder = os.path.join(D.RESULTS, name)
    if not os.path.exists(os.path.join(folder, 'port-S.csv')):
        return None
    if case.startswith('walls'):
        ntw = rf.Network(os.path.join(folder, 'calibrated.s2p'))
    else:
        ntw = D.palace_network(name)
    y, f = ntw.y, ntw.f
    if case.startswith('coil'):
        z = (y[:, 0, 0] + y[:, 1, 1] + y[:, 0, 1] + y[:, 1, 0]) / (y[:, 0, 0] * y[:, 1, 1] - y[:, 0, 1] * y[:, 1, 0])
        sel = f > 0
        r, l = (np.interp(COIL_FREQS, f[sel], v[sel]) for v in (z.real, z.imag / np.where(f > 0, 2 * np.pi * f, 1)))
        return COIL_FREQS, r, l, float((z.imag / z.real).max())
    z = -1 / y[:, port + 1, port]
    return f, z.real, z.imag / (2 * np.pi * f), None


def analyze():
    rows = []
    for case, (title, port) in CASES.items():
        ref = impedance(case, REFERENCE, port)
        if ref is None:
            continue
        for label, model in LABELS.items():
            run = impedance(case, model, port)
            if run is None:
                continue
            name = f'syn_{case.strip()}_{model}'
            assert np.allclose(run[0], ref[0])
            rows.append({'case': case.strip() + ('_lower' if port else ''), 'title': title, 'model': label, 'name': name,
                         'f (GHz)': list(run[0] / 1e9), 'd R (%)': list(100 * (run[1] / ref[1] - 1)),
                         'd L (%)': list(100 * (run[2] / ref[2] - 1)),
                         'd peak Q (%)': 100 * (run[3] / ref[3] - 1) if ref[3] else None, 'R ref (Ohm)': list(ref[1]),
                         **{k: D.cost(name)[k] for k in ('unknowns', 'minutes', 'peak_gb')}})
    return rows


def table(rows):
    out = ['### made-up cases', '', "Error of R and L against 'solve_inside_skin' at 1 um, in %; coils also peak Q.", '']
    for kind in (True, False):
        part = [r for r in rows if r['case'].startswith('coil') == kind]
        if not part:
            continue
        fs = part[0]['f (GHz)']
        out += ['| case | model | quantity | ' + ' | '.join(f'{x:g} GHz' for x in fs) + ' | peak Q | unknowns | minutes | peak GB |',
                '|---|---|---|' + '---:|' * (len(fs) + 4)]
        for r in part:
            q = '' if r['d peak Q (%)'] is None else f"{r['d peak Q (%)']:+.1f}"
            out.append(f"| {r['title']} | {r['model']} | d R (%) | " + ' | '.join(f'{x:+.1f}' for x in r['d R (%)']) +
                       f" | {q} | {r['unknowns'] / 1e6:.2f} M | {r['minutes']:.1f} | {r['peak_gb']:.1f} |")
            out.append('| | | d L (%) | ' + ' | '.join(f'{x:+.1f}' for x in r['d L (%)']) + ' | | | | |')
        out.append('')
    return out


if __name__ == '__main__':
    print('\n'.join(table(analyze())))
