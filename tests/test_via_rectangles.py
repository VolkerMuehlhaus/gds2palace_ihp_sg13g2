"""Via shapes as rectangles in thermal models (util_gds_reader.via_rectangles, settings['via_rectangles']).

The tests use a made-up two-metal stackup with generic layer names (TOP, VIA, BOT), not an IHP one: the function
reads only the stackup's layer types and order, so it must work for any technology.
"""

import pytest
from shapely.geometry import box

from gds2palace import stackup_reader, util_gds_reader

STACKUP = """<?xml version='1.0' encoding='UTF-8'?>
<Stackup schemaVersion="2.0">
  <Materials>
    <Material Name="Copper" Type="Conductor" Conductivity="5.8e7" ThermalConductivity="390" />
    <Material Name="Fill" Type="Conductor" Conductivity="1e7" ThermalConductivity="60" />
    <Material Name="Core" Type="Dielectric" Permittivity="4.0" ThermalConductivity="0.3" />
    <Material Name="AIR" Type="Dielectric" Permittivity="1.0" ThermalConductivity="0.026" />
  </Materials>
  <ELayers LengthUnit="um">
    <Dielectrics>
      <Dielectric Name="AIR" Material="AIR" Thickness="100" />
      <Dielectric Name="Core" Material="Core" Thickness="100" />
    </Dielectrics>
    <Layers>
      <Substrate Offset="0" />
      <Layer Name="BOT" Type="conductor" Zmin="0" Zmax="20" Material="Copper" Layer="1" />
      <Layer Name="VIA" Type="via" Zmin="20" Zmax="80" Material="Fill" Layer="2" />
      <Layer Name="TOP" Type="conductor" Zmin="80" Zmax="100" Material="Copper" Layer="3" />
    </Layers>
  </ELayers>
</Stackup>
"""


@pytest.fixture(scope="module")
def metals(tmp_path_factory):
    path = tmp_path_factory.mktemp("stackup") / "board.xml"
    path.write_text(STACKUP, encoding="utf-8")
    return stackup_reader.read_substrate(str(path))[2]


def layout(shapes, merge_polygon_size=0.0):
    """all_polygons_list of shapes = [(layer, [(x, y), ...], fill factor)] or [(layer, (x1, y1, x2, y2))]."""
    result = util_gds_reader.all_polygons_list()
    result.merge_polygon_size = merge_polygon_size
    for shape in shapes:
        layer, points = shape[0], shape[1]
        if len(points) == 4 and not isinstance(points[0], tuple):
            x1, y1, x2, y2 = points
            points = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
        poly = util_gds_reader.gds_polygon(layer)
        for x, y in points:
            poly.add_vertex(x, y)
        poly.process_pts()
        poly.fill_factor = shape[2] if len(shape) > 2 else 1.0
        result.polygons.append(poly)
    return result


def vias(allpolygons):
    return [p for p in allpolygons.polygons if p.layernum == 2]


def conductance(allpolygons):
    """sum of via area times fill factor: the vertical heat conductance up to a constant"""
    return sum(util_gds_reader.polygon_shape(p).area * p.fill_factor for p in vias(allpolygons))


PLANES = [(1, (0, 0, 100, 100)), (3, (0, 0, 100, 100))]
# a merged via array with a notch, as via array merging leaves it where vias are missing
NOTCHED = (2, [(10, 10), (40, 10), (40, 20), (30, 20), (30, 30), (40, 30), (40, 40), (10, 40)], 0.3)


def test_a_notched_via_becomes_its_rectangle_with_the_same_conductance(metals):
    before = layout(PLANES + [NOTCHED])
    after, changed, messages = util_gds_reader.via_rectangles(before, metals)
    (rect,) = vias(after)
    assert (rect.xmin, rect.ymin, rect.xmax, rect.ymax) == (10, 10, 40, 40) and len(rect.pts_x) == 4
    assert conductance(after) == pytest.approx(conductance(before))
    assert rect.fill_factor == pytest.approx(0.3 * 800 / 900)
    assert changed == ["VIA"] and messages[1] == "  VIA: 1 via shape(s) -> 1 rectangle(s)"
    # the input stays as it is
    assert len(vias(before)[0].pts_x) == 8


def test_the_rectangle_is_clipped_to_the_metal_overlap(metals):
    # the top metal ends at x = 30: the rectangle must not reach past it
    shapes = [(1, (0, 0, 100, 100)), (3, (0, 0, 30, 100)),
              (2, [(10, 10), (30, 10), (30, 20), (20, 20), (20, 30), (30, 30), (30, 40), (10, 40)], 0.5)]
    before = layout(shapes)
    after, _, _ = util_gds_reader.via_rectangles(before, metals)
    (rect,) = vias(after)
    assert (rect.xmin, rect.ymin, rect.xmax, rect.ymax) == (10, 10, 30, 40)
    assert conductance(after) == pytest.approx(conductance(before))


def test_vias_on_different_metal_shapes_stay_apart(metals):
    # two top metal shapes: each via group keeps its own rectangle, none bridges the gap
    shapes = [(1, (0, 0, 100, 100)), (3, (0, 0, 45, 100)), (3, (55, 0, 100, 100)),
              (2, (10, 10, 40, 20)), (2, (10, 30, 40, 40)), (2, (60, 10, 90, 20))]
    after, _, _ = util_gds_reader.via_rectangles(layout(shapes, merge_polygon_size=20), metals)
    rects = sorted((p.xmin, p.ymin, p.xmax, p.ymax) for p in vias(after))
    assert rects == [(10, 10, 40, 40), (60, 10, 90, 20)]


@pytest.mark.parametrize("merge_polygon_size, expected", [(0, 2), (20, 1)])
def test_vias_closer_than_the_merge_distance_join(metals, merge_polygon_size, expected):
    shapes = PLANES + [(2, (10, 10, 20, 20)), (2, (30, 10, 40, 20))]    # 10 apart
    before = layout(shapes, merge_polygon_size)
    after, _, _ = util_gds_reader.via_rectangles(before, metals)
    assert len(vias(after)) == expected
    assert conductance(after) == pytest.approx(conductance(before))


def test_a_via_with_no_metal_on_one_side_is_grouped_by_the_other(metals):
    # no top metal at these vias (there is top metal elsewhere): they join by the bottom metal, unclipped on top
    shapes = [(1, (0, 0, 100, 100)), (3, (80, 80, 100, 100)), (2, (10, 10, 20, 20)), (2, (30, 10, 40, 20))]
    before = layout(shapes, merge_polygon_size=20)
    after, _, _ = util_gds_reader.via_rectangles(before, metals)
    (rect,) = vias(after)
    assert (rect.xmin, rect.ymin, rect.xmax, rect.ymax) == (10, 10, 40, 20)
    assert rect.fill_factor == pytest.approx(200 / 300)


def test_nothing_to_gain_leaves_the_layout_as_it_is(metals):
    # a single rectangular via: its rectangle is itself
    before = layout(PLANES + [(2, (10, 10, 20, 20))])
    after, changed, messages = util_gds_reader.via_rectangles(before, metals)
    assert after is before and changed == [] and messages == []


def test_device_blocks_and_ports_are_left_alone(metals):
    before = layout(PLANES + [NOTCHED, (2, [(50, 50), (70, 50), (70, 60), (60, 60), (60, 70), (50, 70)])])
    before.polygons[2].device_block = True
    before.polygons[3].is_port = True
    after, changed, _ = util_gds_reader.via_rectangles(before, metals)
    assert after is before and changed == []


def test_rectangle_clusters_join_until_none_overlap():
    # three boxes: a and b overlap; the joined box then overlaps c
    shapes = [box(0, 0, 10, 10), box(5, 5, 20, 12), box(18, -5, 25, 1)]
    clusters = util_gds_reader._rectangle_clusters(shapes)
    assert len(clusters) == 1 and clusters[0][0].bounds == (0, -5, 25, 12) and sorted(clusters[0][1]) == [0, 1, 2]
