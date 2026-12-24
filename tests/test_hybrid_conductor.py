"""settings['conductor_model'] = 'hybrid' (util_surface_impedance.py): the impedance by local width, which layers are
meshed inside, and the model files. Layouts are built in memory; five tests mesh a short line with gmsh (no Palace).

    python -m pytest tests/test_hybrid_conductor.py
"""
import json
import math
import os
from collections import Counter
from types import SimpleNamespace

import numpy as np
import pytest
from shapely.geometry import LineString, Polygon, box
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
@pytest.mark.parametrize('width, thickness', [(2.01, 3), (5, 3), (10, 3), (30, 2), (8, 6), (0.6, 3), (0.3, 3), (1, 35),
                                              (0.05, 10), (2000, 3), (17000, 35)])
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


@pytest.mark.parametrize('width, thickness', [(1, 4), (1.4, 4), (2, 4), (2.8, 4), (2, 8)])
def test_a_trace_turned_by_90_degrees_is_the_same_trace(width, thickness):
    """width and thickness of a trace on its own can change places. The table has both, as separate 2D calculations
    (width / thickness 0.25 to 0.7 and 1.4 to 4): they must agree"""
    f = np.array([0, 1e9, 5e9, 20e9, 50e9, 100e9])
    upright, flat = value(width, thickness, COPPER, f, 100e9), value(thickness, width, COPPER, f, 100e9)
    assert upright.real == pytest.approx(flat.real, rel=0.015)
    assert upright.imag[1:] == pytest.approx(flat.imag[1:], rel=0.02)


@pytest.mark.parametrize('width, thickness', [(0.5, 3), (0.1, 3), (2, 35)])
def test_trace_narrower_than_the_table_is_taken_turned(width, thickness):
    """below width / thickness 0.25 the table ended, and the impedance was that of a wider trace (too little loss)"""
    f = np.array([0, 1e9, 10e9, 50e9])
    assert value(width, thickness, COPPER, f, 50e9) == pytest.approx(value(thickness, width, COPPER, f, 50e9), rel=1e-12)
    # at low frequency clearly more than the first trace of the table, which it got before
    assert value(width, thickness, COPPER, 0.0, 50e9).real > 1.3 * value(0.25 * thickness, thickness, COPPER, 0.0, 50e9).real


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


def spiral(width, space, turns, size):
    """square spiral as one polygon"""
    x0, y0, x1, y1 = 0, 0, size, size
    path = [(x0, y0)]
    for _ in range(turns):
        path += [(x1, y0), (x1, y1), (x0, y1), (x0, y0 + width + space)]
        x0, y0, x1, y1 = x0 + width + space, y0 + width + space, x1 - width - space, y1 - width - space
        path.append((x0, y0))
    return LineString(path).buffer(width / 2, cap_style='flat', join_style='mitre')


MEANDER = LineString([(0, 0)] + [p for k in range(20) for p in ((k * 20, 0 if k % 2 else 400), (k * 20 + 20, 0 if k % 2 else 400))]
                     ).buffer(1, cap_style='flat', join_style='mitre')


@pytest.mark.parametrize('shape, width', [(spiral(2, 2, 6, 300), 2), (spiral(3, 3, 5, 400), 3), (MEANDER, 2)],
                         ids=['spiral 2 um, 300 across', 'spiral 3 um, 400 across', 'meander 2 um, 400 across'])
def test_narrow_trace_in_a_large_shape_keeps_its_width(shape, width):
    """a trace much narrower than the shape is large: the search for the width started at 2 % of the size of the
    shape, and gave this width to everything narrower (2 um in 300 um: 6 um, 60 % of the resistance)"""
    result = widths_of(shape)
    assert len(result) == 1 and next(iter(result)) == pytest.approx(width, rel=0.03)


@pytest.mark.parametrize('line, width', [((30, 398, 500, 402), 4), ((30, 399.5, 200, 400.5), 1)])
def test_narrow_trace_on_a_large_ground_keeps_its_width(line, width):
    """a line connected to a wide ground frame is a small share of that piece of metal (here 1 % and 0.1 %): what
    counts is its length in widths. It had the width of the frame before"""
    frame = box(0, 0, 800, 800).difference(box(60, 60, 740, 740))
    regions = sorted(hybrid.width_regions(unary_union([frame, box(*line)])), key=lambda r: r[0])
    assert [w for w, _ in regions] == [pytest.approx(width, rel=0.03), pytest.approx(60, rel=0.03)]
    outside = box(*line).difference(frame)
    assert regions[0][1].area == pytest.approx(outside.area, rel=0.05)
    assert regions[0][1].intersection(outside).area == pytest.approx(outside.area, rel=0.05)


def test_very_narrow_trace_on_a_plane():
    """0.16 um Metal1 line at a plane of 5 mm"""
    regions = sorted(hybrid.width_regions(unary_union([box(0, 0, 5000, 5000), box(5000, 2500, 5100, 2500.16)])), key=lambda r: r[0])
    assert [w for w, _ in regions] == [pytest.approx(0.16, rel=0.03), pytest.approx(5000, rel=0.01)]


@pytest.mark.parametrize('stub, widths', [((80, 39, 80.6, 41), [80]), ((80, 35, 110, 45), [10, 80])],
                         ids=['0.3 squares', '3 squares'])
def test_a_width_class_needs_half_a_square_of_metal(stub, widths):
    """less is no trace: it stays with the wider metal next to it, and no part of the shape is left out"""
    shape = unary_union([box(0, 0, 80, 80), box(*stub)])
    regions = sorted(hybrid.width_regions(shape), key=lambda r: r[0])
    assert [w for w, _ in regions] == [pytest.approx(w, rel=0.03) for w in widths]
    assert unary_union([r for _, r in regions]).area == pytest.approx(shape.area, rel=1e-6)


def test_taper_has_classes_down_to_its_narrow_end():
    """along a taper, one step in width has little metal: it adds up to classes, it is not dropped"""
    shape = Polygon([(0, -1), (300, -25), (300, 25), (0, 1)])           # 2 um to 50 um
    regions = sorted(hybrid.width_regions(shape), key=lambda r: r[0])
    widths = [w for w, _ in regions]
    assert widths[0] < 3 and widths[-1] > 40 and len(widths) >= 6
    assert max(b / a for a, b in zip(widths, widths[1:])) < 1.6
    assert unary_union([r for _, r in regions]).area == pytest.approx(shape.area, rel=1e-6)
    # every class is where the taper has its width
    for w, region in regions:
        x = region.centroid.x
        assert 2 + 48 * x / 300 == pytest.approx(w, rel=0.25)


@pytest.mark.parametrize('shape', [
    Polygon([(0, 0), (300, 0), (0, 10)]),                               # a needle
    box(0, 0, 1000, 0.01), box(0, 0, 20000, 15000),
    unary_union([box(0, y, 100, y + 6) for y in range(0, 100, 10)] + [box(x, 0, x + 6, 96) for x in range(0, 100, 10)]),
], ids=['needle', 'sliver', 'board', 'ground mesh'])
def test_awkward_shapes_are_split_completely(shape):
    regions = hybrid.width_regions(shape)
    assert all(0 < w < 20001 and math.isfinite(w) for w, _ in regions)
    assert unary_union([r for _, r in regions]).area == pytest.approx(shape.area, rel=1e-3)
    assert sum(r.area for _, r in regions) == pytest.approx(shape.area, rel=1e-3)


def test_ground_mesh_has_the_width_of_its_bars():
    """6 um bars with 4 um holes, 400 um across: 2 % of the size is more than the bars are wide"""
    shape = unary_union([box(0, y, 400, y + 6) for y in range(0, 400, 10)] + [box(x, 0, x + 6, 396) for x in range(0, 400, 10)])
    result = widths_of(shape)
    assert len(result) == 1 and next(iter(result)) == pytest.approx(6, rel=0.03)


def test_common_width_of_a_class_is_close_to_every_member():
    """widths within WIDTH_STEP share one impedance. No member is more than half a step from the common width, also
    not a narrow one with little metal: it has the most resistance per length"""
    widths = np.array([21.0, 18.3, 5.0, 5.7, 5.2, 2.0])
    classes = hybrid._classes(widths)
    assert classes[0] == classes[1] and classes[2] == classes[3] == classes[4] and len(set(classes)) == 3
    assert np.all(np.abs(np.log(classes / widths)) <= np.log(hybrid.WIDTH_STEP) / 2 + 1e-12)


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


def test_layers_thicker_than_the_table_covers():
    """above MAX_SKIN_DEPTHS skin depths the impedance of the table leaves the values of thick metal"""
    metals, materials = stack(thickness=35.0)                   # Top: 35 um copper, 100 skin depths at 35.7 GHz
    assert hybrid.thick_layers(metals, materials, 30e9, 1e-6) == {}
    found = hybrid.thick_layers(metals, materials, 77e9, 1e-6)
    assert list(found) == ['Top'] and found['Top'] == pytest.approx(35 / (hybrid.skin_depth(COPPER, 77e9) * 1e6))
    assert found['Top'] == pytest.approx(147, abs=1)
    # an ideal conductor has no skin depth
    metals, materials = stack(sigma=1e10, thickness=35.0)
    assert hybrid.thick_layers(metals, materials, 77e9, 1e-6) == {}


def test_impedance_up_to_the_limit_is_that_of_thick_metal():
    """why the limit is where it is: up to MAX_SKIN_DEPTHS, the impedance is the flat value 1 / (sigma x skin depth)
    plus a few percent for the edges, in both parts. At 250 skin depths it is 30 % above in resistance."""
    def relative(depths, ratio=30, thickness=35.0):
        f = depths ** 2 / (math.pi * hybrid.MU0 * COPPER * (thickness * 1e-6) ** 2)
        return value(ratio * thickness, thickness, COPPER, f) * COPPER * thickness * 1e-6 / depths
    for depths in (20, 50, hybrid.MAX_SKIN_DEPTHS):
        z = relative(depths)
        assert 1.03 < z.real < 1.12 and 1.0 < z.imag < 1.08
    assert relative(250).real > 1.25                            # beyond: not usable


@pytest.mark.parametrize('rectangles, f, expected', [
    (LINE_ALONE := [(0, -5, 200, 5, 1)], 30e9, {}),
    (LINE_ALONE, 77e9, {'Top': 'skin depths thick at 77 GHz'}),
    (LINE_ALONE + [(-50, -50, 250, 50, 2)], 77e9, {'Top': 'it has a plane', 'Low': 'it has a plane'}),
    ([(-50, -50, 250, 50, 2)], 77e9, {}),
], ids=['thin enough', 'too thick', 'plane comes first', 'thick layer without metal'])
def test_layers_meshed_inside_with_skin_layers(rectangles, f, expected):
    """planes, and layers beyond the table. Low is 2 um thick: never beyond the table here"""
    metals, materials = stack(thickness=35.0)
    ap = all_polygons_list()
    for r in rectangles:
        ap.add_rectangle(*r)
    found = hybrid.inside_layers(ap, metals, materials, {'Top', 'Low'}, f, 1e-6)
    assert set(found) == set(expected)
    for name, text in expected.items():
        assert text in found[name]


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


# ---- notes: what the model does not cover ----

GROUND_FRAME_FAR = [(-120, -120, 120, -70, 1), (-120, 70, 120, 120, 1), (-120, -120, -70, 120, 1), (70, -120, 120, 120, 1)]
GROUND_FRAME_CLOSE = [(-100, -100, 100, -52, 1), (-100, 52, 100, 100, 1), (-100, -100, -52, 100, 1), (52, -100, 100, 100, 1)]


@pytest.mark.parametrize('rectangles, found', [
    (LINE + [(0, 8, 200, 58, 1)], (10, 3)),
    (LINE + [(0, 8, 200, 58, 1), (0, -58, 200, -8, 1)], (10, 3)),
    (LINE + [(0, 8, 200, 58, 1), (0, -58, 200, -8, 1), (200, -58, 250, 58, 1)], (10, 3)),
    (LINE + [(0, 14, 200, 64, 1)], (10, 9)),
    (LINE + [(0, 16, 200, 66, 1)], None),
    (LINE + [(0, 8, 200, 33, 1)], None),
    ([(0, -5, 40, 5, 1), (0, 8, 200, 58, 1)], None),
    (LINE + [(0, 8, 200, 18, 1)], None),
    ([(0, 0, 200, 2, 1), (0, 3.5, 200, 11.5, 1)], (2, 1.5)),
    ([(0, 0, 200, 2, 1), (0, 3.5, 200, 8.5, 1)], None),
    (LINE + [(200, -40, 280, 40, 1)], None),
    (coil(5, 2, 4, 1), None),
    (coil(8, 2, 3, 1), None),
    (coil(5, 2, 3, 1) + GROUND_FRAME_FAR, None),
    (coil(5, 2, 3, 1) + GROUND_FRAME_CLOSE, (5, 3)),
], ids=['coplanar line', 'grounds on both sides', 'shorted coplanar stub', 'gap just below the width',
        'gap wider than the line', 'neighbour 2.5 times as wide', 'only 4 widths long', 'two equal lines',
        'narrow line beside a 4 times wider one', 'narrow line beside a 2.5 times wider one', 'line into a pad',
        'coil 5/2', 'coil 8/2', 'coil in a ground frame', 'coil close to a ground frame'])
def test_trace_with_much_wider_metal_beside_it(rectangles, found):
    """a trace gets a note when metal at least 3 times wider runs along it for 5 widths, closer than its width"""
    metals, _ = stack()
    ap = all_polygons_list()
    for r in rectangles:
        ap.add_rectangle(*r)
    result = hybrid.beside_wide_metal(ap, metals, {'Top'})
    if found is None:
        assert result == {}
    else:
        assert result['Top'] == pytest.approx(found, rel=0.03)


def test_no_neighbour_note_for_layers_that_are_not_asked_for():
    metals, _ = stack()
    ap = all_polygons_list()
    for r in LINE + [(0, 8, 200, 58, 1)]:
        ap.add_rectangle(*r)
    assert hybrid.beside_wide_metal(ap, metals, {'Low'}) == {}


@pytest.mark.parametrize('width, plane, note', [(4, False, False), (6.5, False, True), (8, False, True), (9, True, False)],
                         ids=['1.4 times the distance', '2.3 times', '2.9 times', '3.2 times: a plane'])
def test_metal_just_below_the_plane_limit_gets_a_note(width, plane, note):
    """Top is 2.8 above Low: from 2 to 3 times the distance it stays hollow, with a note"""
    metals, _ = stack()
    ap = all_polygons_list()
    ap.add_rectangle(0, -width / 2, 200, width / 2, 1)
    ap.add_rectangle(*PLANE[0])
    planes = hybrid.plane_layers(ap, metals, {'Top'})
    assert bool(planes) == plane
    notes = hybrid.notes(ap, metals, {'Top'} - set(planes))
    assert len(notes) == (1 if note else 0)
    if note:
        layer, text = notes[0]
        assert layer == 'Top' and text.startswith('Top has metal that is close to a plane') and 'from Low' in text


def test_notes_say_what_to_do():
    metals, _ = stack()
    ap = all_polygons_list()
    for r in LINE + [(0, 8, 200, 58, 1)]:
        ap.add_rectangle(*r)
    (layer, note), = hybrid.notes(ap, metals, {'Top'})
    assert layer == 'Top' and note.startswith('Top has a trace 10 wide with much wider metal 3 beside it') and "'solve_inside_skin'" in note
    assert hybrid.notes(ap, metals, set()) == []


# ---- model files ----

def line_model(folder, conductor_model, plane=False, port_walls=False, create=simulation_setup.create_palace,
               ground_beside=False, **extra):
    """100 um TopMetal2 line 10 um wide, over TopMetal1 (plane=True) or over the ideal ground SUBGND"""
    ap = all_polygons_list()
    ap.add_rectangle(0, -5, 100, 5, TM2)
    if ground_beside:
        ap.add_rectangle(0, -45, 100, -8, TM2)                  # as in a coplanar line with a 3 um gap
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
    assert "Note: conductor model 'hybrid':" not in log


def test_model_script_says_what_hybrid_does_not_cover(tmp_path, capsys):
    line_model(tmp_path, 'hybrid', ground_beside=True)
    log = capsys.readouterr().out
    note, = [line for line in log.split('\n') if line.startswith("Note: conductor model 'hybrid':")]
    assert 'TopMetal2 has a trace 10 wide with much wider metal 3 beside it' in note
    boundaries, names, _ = read_model(tmp_path / 'config.json')         # the model is built all the same
    widths = sorted(float(names[b['Attributes'][0]].split('_')[-1]) for b in boundaries['RationalImpedance'])
    assert widths == [pytest.approx(10, rel=0.03), pytest.approx(37, rel=0.03)]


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


def test_layer_beyond_the_table_is_a_volume_with_skin_layers(tmp_path, capsys, monkeypatch):
    """TopMetal2 is 7.3 skin depths thick at 50 GHz. With the limit of the table at 5, it is meshed inside, as a layer
    with a plane is, and gets no impedance of the table"""
    monkeypatch.setattr(hybrid, 'MAX_SKIN_DEPTHS', 5)
    line_model(tmp_path, 'hybrid')
    boundaries, names, _ = read_model(tmp_path / 'config.json')
    assert 'RationalImpedance' not in boundaries and 'Conductivity' not in boundaries
    assert not any(name.startswith('TopMetal2') for name in names.values())
    log = capsys.readouterr().out
    assert 'TopMetal2 meshed inside with skin layers, because it is 7 skin depths thick at 50 GHz' in log
    with open(tmp_path / 'config.json', encoding='utf-8') as f:
        materials = json.load(f)['Domains']['Materials']
    with open(tmp_path / 'line.msh') as f:
        mesh = f.read()
    assert '"TopMetal2"' in mesh                                # a volume
    assert any(m.get('Conductivity') == pytest.approx(ALUMINIUM) for m in materials)


def test_narrow_line_at_a_wide_pad_gets_its_own_impedance(tmp_path):
    """model files: a 2 um line that is 0.5 % of the metal it is part of"""
    ap = all_polygons_list()
    ap.add_rectangle(0, -100, 200, 100, TM2)
    ap.add_rectangle(200, -1, 300, 1, TM2)
    ap.add_rectangle(-20, -120, 320, 120, SUBGND)
    ports = simulation_setup.all_simulation_ports()
    for k, x in ((1, 0), (2, 299)):
        ap.add_rectangle(x, -1, x + 1, 1, 200 + k)
        ports.add_port(simulation_setup.simulation_port(portnumber=k, voltage=1, port_Z0=50, source_layernum=200 + k,
                                                        from_layername='SUBGND', to_layername='TopMetal2', direction='z'))
    materials, dielectrics, metals = stackup_reader.read_substrate(STACKUP)
    settings = dict(unit=1e-6, margin=40, air_around=40, fpoint=[50e9], refined_cellsize=10, cells_per_wavelength=10,
                    meshsize_max=70, order=2, adaptive_mesh_iterations=0, no_gui=True, no_preview=True, boundary=['ABC'] * 6,
                    conductor_model='hybrid', simulation_ports=ports, materials_list=materials,
                    dielectrics_list=dielectrics, metals_list=metals,
                    layernumbers=metals.getlayernumbers() + ports.portlayers, allpolygons=ap,
                    sim_path=str(tmp_path), model_basename='line')
    simulation_setup.create_palace(ports.all_active_excitations(), settings)
    boundaries, names, triangles = read_model(tmp_path / 'config.json')
    widths = sorted(float(names[b['Attributes'][0]].split('_')[-1]) for b in boundaries['RationalImpedance'])
    assert widths == [pytest.approx(2, rel=0.03), pytest.approx(200, rel=0.03)]
    assert all(triangles[b['Attributes'][0]] > 0 for b in boundaries['RationalImpedance'])


def test_elmer_has_no_hybrid(tmp_path, capsys):
    with pytest.raises(SystemExit):
        line_model(tmp_path, 'hybrid', create=simulation_setup.create_elmer)
    assert "'hybrid' is for Palace models only" in capsys.readouterr().out
