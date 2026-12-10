"""Via array merging next to another array (split_bridging_via_merges): vias with metal on one side only merge per
metal shape of that side, as they do when no other array is near. Case: the base contacts of an npn13G2 (Metal1
above, polysilicon below, which the stackup doesn't have) next to the emitter windows drawn on Cont."""
import numpy as np
from shapely.geometry import box

from gds2palace import util_gds_reader as reader


def rect(x1, y1, x2, y2):
    return np.array([(x1, y1), (x2, y1), (x2, y2), (x1, y2)], dtype=float)


def test_vias_with_metal_on_one_side_merge_per_island():
    row_a = [rect(x, 0.0, x + 0.2, 0.2) for x in (0.0, 1.0, 2.0)]        # metal above and below
    row_b = [rect(x, 0.6, x + 0.2, 0.8) for x in (0.0, 1.0, 2.0)]        # metal above only
    lone = [rect(5.0, 0.0, 5.2, 0.2)]                                    # no metal at all, close to row A
    vias = row_a + row_b + lone
    above = [box(-0.5, -0.1, 2.7, 0.3), box(-0.5, 0.5, 2.7, 0.9)]        # one metal shape over each row
    below = [box(-0.5, -0.1, 2.7, 0.3)]                                  # only under row A
    merged = reader.merge_via_array(vias, 3.5)
    assert len(merged) == 1                                              # one region: it bridges the two metals

    result, num_split, num_floating = reader.split_bridging_via_merges(merged, vias, above, below, 3.5)
    assert (num_split, num_floating) == (1, 1)
    bounds = sorted(tuple(np.round([p[:, 0].min(), p[:, 1].min(), p[:, 0].max(), p[:, 1].max()], 6)) for p in map(np.asarray, result))
    assert bounds == [(0.0, 0.0, 2.2, 0.2),      # row A, merged
                      (0.0, 0.6, 2.2, 0.8),      # row B, merged too: one metal shape above, none below
                      (5.0, 0.0, 5.2, 0.2)]      # the via without any metal stays as drawn
