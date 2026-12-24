"""settings['conductor_model'] = 'hybrid' (util_surface_impedance.py): the impedance by local width, which layers are
meshed inside, and the model files. Layouts are built in memory; three tests mesh a short line with gmsh (no Palace).

    python -m pytest tests/test_hybrid_conductor.py
"""
import json
import math
import os
from collections import Counter
from types import SimpleNamespace

import numpy as np
import pytest
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from gds2palace import simulation_setup, stackup_reader, utilities
from gds2palace import util_surface_impedance as hybrid
from gds2palace.util_gds_reader import all_polygons_list

STACKUP = utilities.get_stackup_path('SG13G2_FEM_200um.xml')
TM2, TM1, TV2, M1, SUBGND = 134, 126, 133, 8, 250
ALUMINIUM, COPPER = 3.03e7, 5.8e7


# ---- impedance ----

def value(width, thickness, sigma, f, fmax=None):
    N, D = hybrid.impedance(width, thickness, sigma, 1e-6, fmax or f)
    s = 2j * np.pi * np.asarray(f, dtype=float)
    return np.polyval(N, s) / np.polyval(D, s)


@pytest.mark.parametrize('sigma', [ALUMINIUM, COPPER])
@pytest.mark.parametrize('width, thickness', [(2.01, 3), (5, 3), (10, 3), (30, 2), (8, 6)])
def test_dc_resistance_is_that_of_the_solid_trace(width, thickness, sigma):
    per_length = value(width, thickness, sigma, 0.0, 100e9).real / (2 * (width + thickness) * 1e-6)
    assert per_length == pytest.approx(1 / (sigma * width * thickness * 1e-12), rel=0.01)


def test_very_wide_metal_is_close_to_the_flat_formula():
    f = np.array([1e9, 10e9, 100e9])
    delta = 1 / np.sqrt(np.pi * f * hybrid.MU0 * COPPER)
    flat = (1 + 1j) / (COPPER * delta) / np.tanh((1 + 1j) * 3e-6 / (2 * delta))      # current on both faces
    ratio = value(3000, 3, COPPER, f, 100e9).real / flat.real
    # the edges still add loss: in the 2D calculation 5 to 10 %, and up to 21 % where the metal is 2 to 4 skin depths thick
    assert np.all(ratio > 1.03) and np.all(ratio < 1.23)


def test_wide_thick_copper_agrees_with_the_2d_calculation():
    """35 um copper, 5 mm wide (width / thickness 143, not an entry of the table). Zs sigma t from fem2d.py at four
    values of thickness / skin depth; the last one is the extrapolation of make_impedance_table.py"""
    reference = {1.435: 2.332 + 1.003j, 4.116: 4.697 + 4.427j, 20.0: 21.69 + 20.96j, 100.0: 105.2 + 102.7j}
    for ratio, expected in reference.items():
        f = ratio ** 2 / (math.pi * hybrid.MU0 * COPPER * 35e-6 ** 2)
        z = value(143 * 35, 35, COPPER, f, 36e9) * COPPER * 35e-6
        assert z.real == pytest.approx(expected.real, rel=0.015)
        assert z.imag == pytest.approx(expected.imag, rel=0.04)


def test_narrow_trace_has_more_loss_than_the_flat_formula():
    """what the model is for: at high frequency the edges take more than their share of the current"""
    assert value(5, 3, COPPER, 50e9).real > 1.1 * value(3000, 3, COPPER, 50e9).real


def test_one_table_for_every_metal():
    """same width / thickness and thickness / skin depth: the impedance scales with 1 / (conductivity x thickness)"""
    f = 20e9
    scaled = f * (ALUMINIUM * 9) / (COPPER * 1)                 # same skin depth relative to 3 um and 1 um
    assert (value(4, 1, COPPER, scaled) * COPPER * 1
            == pytest.approx(value(12, 3, ALUMINIUM, f) * ALUMINIUM * 3, rel=1e-6))


@pytest.mark.parametrize('ratio', [0.1, 0.25, 0.7, 1.7, 3, 10, 45, 143, 200, 500, 5000])
def test_impedance_is_passive_and_finite(ratio):
    for thickness, sigma, fmax in ((3, ALUMINIUM, 350e9), (35, COPPER, 5e9), (0.5, COPPER, 700e9), (2, 1e6, 10e9)):
        N, D = hybrid.impedance(ratio * thickness, thickness, sigma, 1e-6, fmax)
        assert np.all(np.isfinite(N)) and np.all(np.isfinite(D)) and len(N) <= len(D) + 1
        assert np.all(np.roots(D).real < 0)                     # stable
        z = value(ratio * thickness, thickness, sigma, np.geomspace(1e6, 3 * fmax, 200), fmax)
        assert np.all(z.real > 0) and np.all(z.imag > 0)


# ---- local width ----

def widths_of(shape):
    """{width: share of the area}"""
    return {w: r.area / shape.area for w, r in hybrid.width_regions(shape)}


@pytest.mark.parametrize('shape, width', [
    (box(0, 0, 300, 7), 7), (box(0, 0, 80, 80), 80),
    (Polygon([(0, 0), (100, 100), (100 - 7.0711, 100 + 7.0711), (-7.0711, 7.0711)]), 10)])
def test_width_of_a_strip(shape, width):
    result = widths_of(shape)
    assert len(result) == 1 and next(iter(result)) == pytest.approx(width, rel=0.03)


def test_pad_and_trace_have_their_own_width():
    regions = sorted(hybrid.width_regions(unary_union([box(0, 0, 60, 60), box(60, 25, 260, 35)])), key=lambda r: r[0])
    assert [w for w, _ in regions] == [pytest.approx(10, rel=0.05), pytest.approx(60, rel=0.05)]
    assert [r.area for _, r in regions] == [pytest.approx(2000, rel=0.05), pytest.approx(3600, rel=0.05)]


def test_width_of_a_ring_is_that_of_its_trace():
    angle = np.linspace(0, 2 * np.pi, 9)[:-1] + np.pi / 8
    octagon = lambda r: list(zip(r * np.cos(angle), r * np.sin(angle)))
    result = widths_of(Polygon(octagon(60), [octagon(50)]))
    wide = max(result, key=result.get)
    assert result[wide] > 0.95 and wide == pytest.approx(10 * math.cos(math.pi / 8), rel=0.05)


def test_regions_cover_the_shape():
    shape = unary_union([box(0, 0, 60, 60), box(60, 25, 260, 35), box(250, 35, 260, 200), box(100, 20, 130, 40)])
    regions = [r for _, r in hybrid.width_regions(shape)]
    assert unary_union(regions).area == pytest.approx(shape.area, rel=0.03)
    assert sum(r.area for r in regions) == pytest.approx(unary_union(regions).area, rel=1e-6)


# ---- which layers are meshed inside ----

def stack(sigma=COPPER, thickness=3.0):
    """Top 2.8 above Low, Low 5.2 above an ideal ground"""
    layer = lambda name, num, zmin, zmax, material='metal': SimpleNamespace(
        name=name, layernum=str(num), zmin=zmin, zmax=zmax, thickness=zmax - zmin, material=material,
        is_metal=material == 'metal', is_sheet=material != 'metal')
    metals = SimpleNamespace(metals=[layer('Top', 1, 10, 10 + thickness), layer('Low', 2, 5.2, 7.2), layer('Ground', 3, 0, 0, 'PEC')])
    return metals, SimpleNamespace(get_by_name=lambda name: SimpleNamespace(sigma=sigma))


def test_thin_layers_go_by_the_skin_depth():
    metals, materials = stack()
    delta = lambda f: hybrid.skin_depth(COPPER, f) * 1e6
    f = 5e9
    assert delta(f) == pytest.approx(0.935, abs=0.005)          # 3 um: 3.2, 2 um: 2.1 skin depths
    assert hybrid.thin_layers(metals, materials, f, 1e-6) == {'Low'}
    assert hybrid.thin_layers(metals, materials, 1e9, 1e-6) == {'Top', 'Low'}
    assert hybrid.thin_layers(metals, materials, 50e9, 1e-6) == set()


def test_ideal_conductor_is_never_a_thin_layer():
    metals, materials = stack(sigma=1e10)
    assert hybrid.thin_layers(metals, materials, 1e3, 1e-6) == set()


def coil(w, s, turns, layer):
    """concentric square turns"""
    result = []
    for k in range(turns):
        a = 30 + k * (w + s)
        b = a + w
        result += [(-b, -b, b, -a, layer), (-b, a, b, b, layer), (-b, -b, -a, b, layer), (a, -b, b, b, layer)]
    return result


LINE = [(0, -5, 200, 5, 1)]
PLANE = [(-50, -50, 250, 50, 2)]
PLANE_WITH_HOLES = [(-50, y, 250, y + 6, 2) for y in range(-50, 50, 10)] + [(x, -50, x + 6, 50, 2) for x in range(-50, 250, 10)]
CUTOUT = [(-50, -50, 250, -20, 2), (-50, 20, 250, 50, 2), (-50, -50, -20, 50, 2), (220, -50, 250, 50, 2)]


@pytest.mark.parametrize('rectangles, planes', [
    (LINE + PLANE, {'Top', 'Low'}),
    (LINE + PLANE_WITH_HOLES, {'Top', 'Low'}),
    (coil(5, 2, 3, 1) + [(-120, -120, 120, 120, 2)], {'Low'}),
    ([(0, 0, 80, 80, 1), (0, 0, 80, 80, 2)], set()),
    (LINE + CUTOUT, set()),
    (LINE + [(95, -50, 105, 50, 2)], set()),
    (LINE + [(-99, -99, 300, 99, 3)], set()),
    (coil(7, 2.1, 4, 1) + [(-3.5, 25, 3.5, 75, 2)], set()),
    (coil(7, 2, 2, 1) + coil(7, 2, 2, 2), set()),
], ids=['line over plane', 'plane with small holes', 'coil over plane', 'pads', 'line over cutout', 'crossing',
        'line over far ground', 'coil with underpass', 'stacked coils'])
def test_planes(rectangles, planes):
    metals, _ = stack()
    ap = all_polygons_list()
    for r in rectangles:
        ap.add_rectangle(*r)
    assert set(hybrid.plane_layers(ap, metals, {'Top', 'Low'})) == planes


# ---- model files ----

def line_model(folder, conductor_model, plane=False, port_walls=False, create=simulation_setup.create_palace, **extra):
    """100 um TopMetal2 line 10 um wide, over TopMetal1 (plane=True) or over the ideal ground SUBGND"""
    ap = all_polygons_list()
    ap.add_rectangle(0, -5, 100, 5, TM2)
    if plane:
        ap.add_rectangle(0, -40, 100, 40, TM1)
    else:
        ap.add_rectangle(0, -60, 100, 60, SUBGND)
    ap.add_rectangle(20, 40, 60, 60, M1)                        # a thin layer
    ports = simulation_setup.all_simulation_ports()
    for k, x in ((1, 0), (2, 99)):
        ap.add_rectangle(x, -5, x + 1, 5, 200 + k)
        way = dict(target_layername='TopMetal2', direction='x' if k == 1 else '-x') if port_walls else dict(
            from_layername='TopMetal1' if plane else 'SUBGND', to_layername='TopMetal2', direction='z')
        ports.add_port(simulation_setup.simulation_port(portnumber=k, voltage=1, port_Z0=50, source_layernum=200 + k, **way))
    materials, dielectrics, metals = stackup_reader.read_substrate(STACKUP)
    settings = dict(unit=1e-6, margin=40, air_around=40, fpoint=[50e9], refined_cellsize=10, cells_per_wavelength=10,
                    meshsize_max=70, order=2, adaptive_mesh_iterations=0, no_gui=True, no_preview=True,
                    boundary=['PORTWALL', 'PORTWALL'] + ['ABC'] * 4 if port_walls else ['ABC'] * 6,
                    conductor_model=conductor_model, simulation_ports=ports, materials_list=materials,
                    dielectrics_list=dielectrics, metals_list=metals,
                    layernumbers=metals.getlayernumbers() + ports.portlayers, allpolygons=ap,
                    sim_path=str(folder), model_basename='line')
    settings.update(extra)
    create(ports.all_active_excitations(), settings)
    return folder


def read_model(config_file):
    """(boundaries of the config file, {physical group: name}, {physical group: number of triangles})"""
    with open(config_file, encoding='utf-8') as f:
        config = json.load(f)
    with open(os.path.join(os.path.dirname(config_file), config['Model']['Mesh'])) as f:
        lines = f.read().split('\n')
    k = lines.index('$PhysicalNames')
    names = {int(n.split()[1]): n.split('"')[1] for n in lines[k + 2:k + 2 + int(lines[k + 1])] if n.startswith('2 ')}
    k = lines.index('$Elements')
    rows = [l.split() for l in lines[k + 2:k + 2 + int(lines[k + 1])]]
    return config['Boundaries'], names, Counter(int(r[3]) for r in rows if r[1] in ('2', '9'))


def attributes(boundaries):
    result = []
    for entry in boundaries.values():
        for b in entry if isinstance(entry, list) else [entry]:
            result += b.get('Attributes', []) or [a for e in b.get('Elements', []) for a in e['Attributes']]
    return result


def test_model_files(tmp_path, capsys):
    line_model(tmp_path, 'hybrid')
    boundaries, names, triangles = read_model(tmp_path / 'config.json')
    assert 'Conductivity' not in boundaries
    entry, = boundaries['RationalImpedance']                    # one layer, one width
    group, = entry['Attributes']
    assert names[group].startswith('TopMetal2_width_') and float(names[group].split('_')[-1]) == pytest.approx(10, rel=0.02)
    N, D = hybrid.impedance(float(names[group].split('_')[-1]), 3.0, ALUMINIUM, 1e-6, 50e9)
    assert entry['Numerator'] == pytest.approx(list(N), rel=0.01) and entry['Denominator'] == pytest.approx(list(D), rel=0.01)
    # every triangle that has a group is in one boundary
    used = attributes(boundaries)
    assert len(used) == len(set(used)) and set(triangles) <= set(used)
    log = capsys.readouterr().out
    assert 'Metal1' in log.split('skin depths at 50 GHz:')[1].split('\n')[0]


def test_surface_is_as_before(tmp_path):
    line_model(tmp_path, 'surface')
    boundaries, names, triangles = read_model(tmp_path / 'config.json')
    assert 'RationalImpedance' not in boundaries and boundaries['Conductivity']
    assert not any('_width_' in name for name in names.values())


def test_calibration_lines_of_a_port_wall_follow_the_model(tmp_path):
    """line over a thick plane: the plane rule meshes both layers inside, in the model and in its standards"""
    line_model(tmp_path, 'hybrid', plane=True, port_walls=True)
    configs = sorted(str(p) for p in tmp_path.rglob('config*.json'))
    assert len(configs) == 3
    for config in configs:
        boundaries, _, _ = read_model(config)
        assert 'RationalImpedance' not in boundaries and 'Conductivity' not in boundaries, config


def test_elmer_has_no_hybrid(tmp_path, capsys):
    with pytest.raises(SystemExit):
        line_model(tmp_path, 'hybrid', create=simulation_setup.create_elmer)
    assert "'hybrid' is for Palace models only" in capsys.readouterr().out
