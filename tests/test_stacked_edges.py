"""find_stacked_edges(): conductor edges of several layers on one vertical plane, which Elmer thermal models refine
(issue 131: flat tetrahedra of zero volume in the oxide between edges of Metal3, TopMetal1 and TopMetal2 that were
drawn on the same line)."""

import pytest

from gds2palace import simulation_setup

find_stacked_edges = simulation_setup.find_stacked_edges
TOL = 1e-3


def face(tag, p0, p1, zmin, zmax):
    """The two horizontal edges (bottom, top) of a vertical conductor face from p0 to p1 in x/y."""
    (x0, y0), (x1, y1) = p0, p1
    return [(tag, (x0, y0, zmin), (x1, y1, zmin)), (tag + 1, (x0, y0, zmax), (x1, y1, zmax))]


def test_single_face_is_not_stacked():
    assert find_stacked_edges(face(1, (0, 0), (10, 10), 740.3, 742.3), TOL) == {}


@pytest.mark.parametrize('p0, p1', [((-105.97, 299.355), (-80.2, 273.585)),    # 45 degree edge of the reproducer
                                    ((-105.97, 299.355), (-105.97, 335.825)),  # axis-parallel
                                    ((0, 0), (30, 7))])                        # any angle
def test_three_layers_on_one_line_are_stacked(p0, p1):
    curves = face(1, p0, p1, 736.9, 737.39) + face(3, p0, p1, 740.3, 742.3) + face(5, p0, p1, 745.1, 748.1)
    stacked = find_stacked_edges(curves, TOL)
    assert set(stacked) == {1, 2, 3, 4, 5, 6}
    assert stacked[1] == pytest.approx(748.1 - 736.9)


def test_end_points_in_either_order_and_split_edges():
    # the same line, an edge given backwards and one layer's edge split in two pieces
    curves = (face(1, (0, 0), (20, 20), 0, 1) + face(3, (20, 20), (0, 0), 3, 4)
              + face(5, (0, 0), (8, 8), 6, 7) + face(7, (8, 8), (20, 20), 6, 7))
    assert set(find_stacked_edges(curves, TOL)) == set(range(1, 9))


def test_rounding_differences_within_the_tolerance():
    curves = face(1, (0, 0), (10, 10), 0, 1) + face(3, (0.0004, 0.0001), (10.0002, 10.0003), 3, 4)
    assert len(find_stacked_edges(curves, TOL)) == 4


@pytest.mark.parametrize('dx', [1e-10, -1e-10, 1e-6, -1e-6])
def test_vertical_and_horizontal_edges_with_rounding(dx):
    # end points of rebuilt edges are not always bit-exact: almost vertical and almost horizontal both ways
    vertical = face(1, (0, 0), (0, 10), 0, 1) + face(3, (dx, 0), (0, 10), 3, 4) + face(5, (0, 10), (dx, 0), 6, 7)
    horizontal = face(11, (0, 0), (10, 0), 0, 1) + face(13, (0, dx), (10, 0), 3, 4) + face(15, (10, 0), (0, dx), 6, 7)
    assert len(find_stacked_edges(vertical + horizontal, TOL)) == 12


def test_parallel_edges_apart_are_not_stacked():
    # edges 0.1 um apart (e.g. a via block inside its metal): different planes
    curves = face(1, (0, 0), (10, 10), 0, 1) + face(3, (0.1, 0), (10.1, 10), 3, 4)
    assert find_stacked_edges(curves, TOL) == {}


def test_edges_on_one_line_without_overlap_are_not_stacked():
    curves = face(1, (0, 0), (10, 0), 0, 1) + face(3, (20, 0), (30, 0), 3, 4)
    assert find_stacked_edges(curves, TOL) == {}


def test_only_the_overlapping_part_of_a_line_counts():
    # a long Metal3 edge; TopMetal1 only above its left part: the right piece of Metal3 is a separate edge
    curves = (face(1, (0, 0), (10, 0), 0, 1) + face(3, (10, 0), (30, 0), 0, 1) + face(5, (0, 0), (10, 0), 3, 4))
    assert set(find_stacked_edges(curves, TOL)) == {1, 2, 5, 6}


def test_vertical_curves_are_ignored():
    curves = face(1, (0, 0), (10, 0), 0, 1) + [(9, (0, 0, 0), (0, 0, 5)), (10, (0, 0, 5), (0, 0, 9))]
    assert find_stacked_edges(curves, TOL) == {}


# distance_to_segments_xy(): which zero-volume elements lie at stacked edges, for the error message (issue 134)
distance_to_segments_xy = simulation_setup.distance_to_segments_xy


def test_distance_to_a_45_degree_segment_ignores_height():
    segments = [((0, 0, 736.9), (10, 10, 736.9))]
    assert distance_to_segments_xy((0, 2, 740.0), segments) == pytest.approx(2 ** 0.5)


def test_distance_beyond_the_end_of_a_segment():
    segments = [((0, 0, 0), (10, 0, 0))]
    assert distance_to_segments_xy((13, 4, 5), segments) == pytest.approx(5)


def test_distance_to_the_nearest_of_several_segments():
    segments = [((0, 0, 0), (10, 0, 0)), ((0, 5, 1), (10, 5, 1)), ((3, 3, 2), (3, 3, 2))]   # the last one a point
    assert distance_to_segments_xy((5, 4.5, 0), segments) == pytest.approx(0.5)
    assert distance_to_segments_xy((3, 2.9, 0), segments) == pytest.approx(0.1)


def test_distance_without_segments():
    assert distance_to_segments_xy((0, 0, 0), []) == float('inf')
