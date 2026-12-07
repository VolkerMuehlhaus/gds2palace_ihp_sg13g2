"""Fill factor stored on vias merged before reading (gds_prepare_for_EM 1.10.0 and newer): a GDS property with the
value "fill_factor=0.2770" on each merged via. With settings['fill_factor_correction'], read_gds() and
compute_via_fill_factors() use it: without run-time merging the via keeps it, with run-time merging its area counts
with that weight. A pre-merged via without the property stays solid (fill factor 1.0), with a note.

    python -m pytest tests/test_stored_fill_factor.py
"""
import gdstk
import numpy as np
import pytest

from gds2palace import gds_reader, stackup_reader
from gds2palace.util_gds_reader import stored_fill_factor

STACKUP = '''<?xml version="1.0" encoding="UTF-8"?>
<Stackup schemaVersion="2.0">
  <Materials>
    <Material Name="Ox" Type="Dielectric" Permittivity="4" />
    <Material Name="Cu" Type="Conductor" Conductivity="5.8e7" />
  </Materials>
  <ELayers LengthUnit="um">
    <Dielectrics>
      <Dielectric Name="Box" Material="Ox" Zmin="0" Zmax="10" />
    </Dielectrics>
    <Layers>
      <Layer Name="M1" Type="conductor" Material="Cu" Layer="8" Zmin="1" Zmax="2" />
      <Layer Name="V1" Type="via" Material="Cu" Layer="19" Zmin="2" Zmax="3" />
      <Layer Name="M2" Type="conductor" Material="Cu" Layer="10" Zmin="3" Zmax="4" />
    </Layers>
  </ELayers>
</Stackup>'''

ARRAY_FILL = 100 * 0.25 / 9.5 ** 2       # 10 x 10 vias of 0.5 at pitch 1.0, merged into 9.5 x 9.5


def write(tmp_path, vias):
    """M1 and M2 plates, vias: list of (x0, y0, x1, y1, stored fill factor or None)"""
    lib = gdstk.Library()
    cell = lib.new_cell("top")
    cell.add(gdstk.rectangle((-1, -1), (25, 12), layer=8), gdstk.rectangle((-1, -1), (25, 12), layer=10))
    for x0, y0, x1, y1, fill_factor in vias:
        via = gdstk.rectangle((x0, y0), (x1, y1), layer=19)
        if fill_factor is not None:
            via.set_gds_property(1, f"fill_factor={fill_factor:.4f}")
        cell.add(via)
    lib.write_gds(str(tmp_path / "layout.gds"))
    (tmp_path / "stackup.xml").write_text(STACKUP, encoding="utf-8")


def via_fill_factors(tmp_path, merge):
    _, _, metals = stackup_reader.read_substrate(str(tmp_path / "stackup.xml"))
    polygons = gds_reader.read_gds(str(tmp_path / "layout.gds"), metals.getlayernumbers(), [0], metals,
                                   merge_polygon_size=merge)
    polygons.compute_via_fill_factors()
    vias = [p for p in polygons.polygons if int(p.layernum) == 19]
    return [(p.fill_factor, abs(gdstk.Polygon(list(zip(p.pts_x, p.pts_y))).area())) for p in vias]


def array(x0=0):
    return [(x0 + i, j, x0 + i + 0.5, j + 0.5, None) for i in range(10) for j in range(10)]


def test_stored_fill_factor_read():
    via = gdstk.rectangle((0, 0), (1, 1))
    assert stored_fill_factor(via) is None
    via.set_gds_property(7, "fill_factor=0.25\0")               # any attribute, NUL as read from a file
    assert stored_fill_factor(via) == 0.25


def test_run_time_merge_as_before(tmp_path):
    write(tmp_path, array())
    assert via_fill_factors(tmp_path, 0.6) == [(pytest.approx(ARRAY_FILL), pytest.approx(9.5 ** 2))]


@pytest.mark.parametrize("merge", [0, 0.6])
def test_pre_merged_via_keeps_its_fill_factor(tmp_path, merge):
    write(tmp_path, [(0, 0, 9.5, 9.5, ARRAY_FILL)])
    assert via_fill_factors(tmp_path, merge) == [(pytest.approx(ARRAY_FILL, abs=1e-4), pytest.approx(9.5 ** 2))]


def test_pre_merged_and_real_vias_merged_at_run_time(tmp_path):
    """a block merged before (stored fill factor) next to real vias: merged at run time into one shape, the
    block's area counts with its fill factor"""
    block = [(0, 0, 9.5, 9.5, ARRAY_FILL)]
    write(tmp_path, block + [(10 + i, j, 10.5 + i, j + 0.5, None) for i in range(10) for j in range(10)])
    (fill_factor, area), = via_fill_factors(tmp_path, 0.6)
    assert area == pytest.approx(19.5 * 9.5)
    assert fill_factor == pytest.approx(200 * 0.25 / area, rel=1e-3)


def test_pre_merged_without_property_stays_solid(tmp_path, capsys):
    write(tmp_path, [(0, 0, 9.5, 9.5, None)])
    assert via_fill_factors(tmp_path, 0.6) == [(1.0, pytest.approx(9.5 ** 2))]
    assert "fill factor correction is not possible" in capsys.readouterr().out
