"""A stackup with several chips, used for a layout that shows only some of them (dielectrics_in_layout()): chips that
are not in the layout are left out of the model. Before, their dielectrics got the size of the whole model, because
their outlines are missing, and filled the place of the other chips.

    python -m pytest tests/test_chips_in_layout.py
"""
import os

import pytest

import gdstk
import gmsh

from gds2palace import gds_reader, simulation_setup as setup, stackup_reader

# two dies at the same height on an interposer; DieB is higher
STACKUP = '''<?xml version="1.0" encoding="UTF-8"?>
<Stackup schemaVersion="3.2">
  <Materials>
    <Material Name="Si" Type="Semiconductor" Permittivity="11.9" Conductivity="2" Color="01e0ff" />
    <Material Name="Cu" Type="Conductor" Conductivity="5.8e7" Color="ff8000" />
  </Materials>
  <ELayers LengthUnit="um">
    <Dielectrics>
      <Dielectric Name="Interposer" Material="Si" Thickness="50" {interposer} />
      <Dielectric Name="FillA" Material="Si" Thickness="5" Reference="Interposer" ReferenceEdge="Top" Boundary="901" {a} />
      <Dielectric Name="DieA" Material="Si" Thickness="20" Reference="FillA" ReferenceEdge="Top" Boundary="1039" {a} />
      <Dielectric Name="FillB" Material="Si" Thickness="5" Reference="Interposer" ReferenceEdge="Top" Boundary="902" />
      <Dielectric Name="DieB" Material="Si" Thickness="40" Reference="FillB" ReferenceEdge="Top" Boundary="2039" />
    </Dielectrics>
    <Layers>
      <Layer Name="M_I" Type="conductor" Reference="Interposer" ReferenceEdge="Bottom" Zmin="40" Zmax="41" Material="Cu" Layer="10" />
      <Layer Name="M_A" Type="conductor" Reference="DieA" ReferenceEdge="Bottom" Zmin="2" Zmax="3" Material="Cu" Layer="1010" />
      <Layer Name="M_B" Type="conductor" Reference="DieB" ReferenceEdge="Bottom" Zmin="2" Zmax="3" Material="Cu" Layer="2010" />
      <Layer Name="N_B" Type="conductor" Reference="M_B" ReferenceEdge="Top" Zmin="2" Zmax="3" Material="Cu" Layer="2011" />
    </Layers>
  </ELayers>
</Stackup>'''

CHIP, DIE = (0, 0, 300, 100), (10, 10, 110, 90)
A = {901: DIE, 1039: DIE, 1010: (20, 20, 60, 30)}
B = {902: (150, 10, 250, 90), 2039: (150, 10, 250, 90), 2011: (160, 20, 200, 30)}
ALL = ["Interposer", "FillA", "DieA", "FillB", "DieB"]


def read(tmp_path, drawn, interposer='Boundary="39"', a="", boundary_layers=True):
    """(dielectrics, metals, polygons) for a layout with the rectangles in drawn, {layer: (x1, y1, x2, y2)}"""
    xml = tmp_path / "stackup.xml"
    xml.write_text(STACKUP.format(interposer=interposer, a=a), encoding="utf-8")
    gds = str(tmp_path / "layout.gds")
    lib = gdstk.Library()
    cell = lib.new_cell("top")
    for layer, (x1, y1, x2, y2) in {39: CHIP, 10: (5, 5, 290, 8), **drawn}.items():
        cell.add(gdstk.rectangle((x1, y1), (x2, y2), layer=layer))
    lib.write_gds(gds)
    _, dielectrics, metals = stackup_reader.read_substrate(str(xml))
    polygons = gds_reader.read_gds(gds, metals.getlayernumbers(), [0], metals,
                                   gds_boundary_layers=dielectrics.get_boundary_layers() if boundary_layers else [])
    return dielectrics, metals, polygons


def names(dielectrics):
    return [d.name for d in dielectrics.dielectrics]


@pytest.mark.parametrize("drawn, expected", [
    ({**A, **B}, ALL),
    (A, ["Interposer", "FillA", "DieA"]),
    (B, ["Interposer", "FillB", "DieB"]),
    ({}, ["Interposer"]),                                                   # only the interposer is in the layout
])
def test_chips_that_are_not_in_the_layout_are_left_out(tmp_path, drawn, expected):
    dielectrics, metals, polygons = read(tmp_path, drawn)
    result, lines = setup.dielectrics_in_layout(dielectrics, metals, polygons)
    assert names(result) == expected
    assert names(dielectrics) == ALL                                        # the stackup itself is not changed
    assert len(lines) == (5 - len(expected)) // 2
    if expected == ["Interposer", "FillA", "DieA"]:
        assert lines == ["Not in this layout, left out of the model: FillB, DieB (nothing is drawn on outline layer 902, 2039)"]
        assert [d.name for d in result.dielectrics if d.is_top] == ["DieA"]         # DieB was the top of the stackup
        assert [d.name for d in dielectrics.dielectrics if d.is_top] == ["DieB"]


def test_interposer_without_an_outline_in_the_stackup(tmp_path):
    dielectrics, metals, polygons = read(tmp_path, A, interposer="")
    assert names(setup.dielectrics_in_layout(dielectrics, metals, polygons)[0]) == ["Interposer", "FillA", "DieA"]


@pytest.mark.parametrize("extra", [{2011: (160, 20, 200, 30)}, {2039: (150, 10, 250, 90)}])
def test_a_chip_with_anything_drawn_stays(tmp_path, extra):
    """Metal without the outline, or only one of two outlines: a mistake in the layout, not a missing chip."""
    dielectrics, metals, polygons = read(tmp_path, {**A, **extra})
    result, lines = setup.dielectrics_in_layout(dielectrics, metals, polygons)
    assert names(result) == ALL and not lines


def test_no_outlines_read_at_all(tmp_path):
    """A model script that doesn't read the boundary layers: nothing is known about the chips."""
    dielectrics, metals, polygons = read(tmp_path, {**A, **B}, boundary_layers=False)
    assert names(setup.dielectrics_in_layout(dielectrics, metals, polygons)[0]) == ALL


def test_a_dielectric_over_the_whole_model_stays(tmp_path):
    """Not in the place of another one because of its Priority (e.g. mold around a die): as large as the model, as before."""
    dielectrics, metals, polygons = read(tmp_path, B, a='Priority="-1"')
    assert names(setup.dielectrics_in_layout(dielectrics, metals, polygons)[0]) == ALL


def test_model(tmp_path, capsys):
    """The Palace model of a layout with one of the two dies, stopped where meshing would start."""
    dielectrics, metals, polygons = read(tmp_path, {**A, 201: (20, 22, 20, 28)})
    materials = stackup_reader.read_substrate(str(tmp_path / "stackup.xml"))[0]
    ports = setup.all_simulation_ports()
    ports.add_port(setup.simulation_port(portnumber=1, voltage=1, port_Z0=50, source_layernum=201, from_layername="M_I",
                                         to_layername="M_A", direction="z"))
    layers = metals.getlayernumbers() + ports.portlayers
    polygons = gds_reader.read_gds(str(tmp_path / "layout.gds"), layers, [0], metals,
                                   gds_boundary_layers=dielectrics.get_boundary_layers())
    sim_path = str(tmp_path / "model")
    os.makedirs(sim_path, exist_ok=True)
    settings = {"unit": 1e-6, "margin": 200, "air_around": 10, "refined_cellsize": 5.0, "meshsize_max": 50.0,
                "no_gui": True, "fstart": 1e9, "fstop": 10e9, "fstep": 1e9, "simulation_ports": ports,
                "materials_list": materials, "dielectrics_list": dielectrics, "metals_list": metals,
                "layernumbers": layers, "allpolygons": polygons, "sim_path": sim_path, "model_basename": "chips"}
    found = {}

    class Stop(Exception):
        pass

    def stop_before_meshing(*args, **kwargs):
        for dim, group in gmsh.model.getPhysicalGroups(3):
            found[gmsh.model.getPhysicalName(dim, group)] = [
                gmsh.model.occ.getBoundingBox(3, tag) for tag in gmsh.model.getEntitiesForPhysicalGroup(dim, group)]
        raise Stop

    original = gmsh.model.mesh.generate
    gmsh.model.mesh.generate = stop_before_meshing
    try:
        setup.create_palace(ports.all_active_excitations(), settings)
    except Stop:
        pass
    finally:
        gmsh.model.mesh.generate = original
        if gmsh.isInitialized():
            gmsh.finalize()
    assert "DieA" in found and "Interposer" in found and "DieB" not in found and "FillB" not in found
    assert max(box[5] for box in found["airbox"]) == pytest.approx(75 + 10)         # air above DieA, not above DieB
    assert "Not in this layout, left out of the model: FillB, DieB" in capsys.readouterr().out
