"""Dielectrics with an outline in the layout (Boundary in the stackup) have exactly the size of that outline:
settings['margin'] is only added to dielectrics without one. Checks the dielectrics of a small Palace model of two dies
on an interposer, stopped where meshing would start.

    python -m pytest tests/test_dielectric_outline.py
"""
import os

import gdstk
import gmsh
import pytest

from gds2palace import gds_reader, simulation_setup, stackup_reader

STACKUP = '''<?xml version="1.0" encoding="UTF-8"?>
<Stackup schemaVersion="3.2">
  <Materials>
    <Material Name="Si" Type="Semiconductor" Permittivity="11.9" Conductivity="2" />
    <Material Name="Cu" Type="Conductor" Conductivity="5.8e7" />
  </Materials>
  <ELayers LengthUnit="um">
    <Dielectrics>
      <Dielectric Name="Interposer" Material="Si" Zmin="0" Zmax="50" {interposer} />
      <Dielectric Name="Die1" Material="Si" Zmin="50" Zmax="70" Boundary="301" />
      <Dielectric Name="Die2" Material="Si" Zmin="50" Zmax="70" Boundary="302" />
    </Dielectrics>
    <Layers>
      <Layer Name="M_A" Type="conductor" Zmin="55" Zmax="56" Material="Cu" Layer="10" />
      <Layer Name="M_B" Type="conductor" Zmin="60" Zmax="61" Material="Cu" Layer="11" />
    </Layers>
  </ELayers>
</Stackup>'''

DIE1, DIE2 = (0, 0, 100, 100), (110, 0, 210, 80)        # 10 um apart
CHIP = (-30, -20, 240, 120)


class _StopBeforeMeshing(Exception):
    pass


def dielectrics(tmp_path, margin, interposer='Boundary="300"', air_around=15):
    """{name: (x1, y1, x2, y2)} of the dielectrics, and of the whole model as 'model'"""
    xml = tmp_path / "stackup.xml"
    xml.write_text(STACKUP.format(interposer=interposer), encoding="utf-8")
    gds = str(tmp_path / "layout.gds")
    lib = gdstk.Library()
    cell = lib.new_cell("top")
    for layer, (x1, y1, x2, y2) in ((300, CHIP), (301, DIE1), (302, DIE2), (10, (20, 20, 60, 30)), (11, (20, 20, 60, 30))):
        cell.add(gdstk.rectangle((x1, y1), (x2, y2), layer=layer))
    cell.add(gdstk.rectangle((20, 22), (20, 28), layer=201))        # via port
    lib.write_gds(gds)

    materials, dielectrics_list, metals = stackup_reader.read_substrate(str(xml))
    ports = simulation_setup.all_simulation_ports()
    ports.add_port(simulation_setup.simulation_port(portnumber=1, voltage=1, port_Z0=50, source_layernum=201,
                                                    from_layername="M_A", to_layername="M_B", direction="z"))
    layernumbers = metals.getlayernumbers() + ports.portlayers
    polygons = gds_reader.read_gds(gds, layernumbers, purposelist=[0], metals_list=metals,
                                   gds_boundary_layers=dielectrics_list.get_boundary_layers())
    sim_path = str(tmp_path / "model")
    os.makedirs(sim_path, exist_ok=True)
    settings = {"unit": 1e-6, "margin": margin, "refined_cellsize": 5.0, "meshsize_max": 50.0,
                "no_gui": True, "fstart": 1e9, "fstop": 10e9, "fstep": 1e9, "simulation_ports": ports,
                "materials_list": materials, "dielectrics_list": dielectrics_list, "metals_list": metals,
                "layernumbers": layernumbers, "allpolygons": polygons, "sim_path": sim_path, "model_basename": "outline"}
    if air_around is not None:
        settings["air_around"] = air_around
    found = {}

    def box(tags):
        boxes = [gmsh.model.occ.getBoundingBox(3, tag) for tag in tags]
        return tuple(round(value, 3) for value in (min(b[0] for b in boxes), min(b[1] for b in boxes),
                                                   max(b[3] for b in boxes), max(b[4] for b in boxes)))

    def stop_before_meshing(*args, **kwargs):
        for dim, group in gmsh.model.getPhysicalGroups(3):
            found[gmsh.model.getPhysicalName(dim, group)] = box(gmsh.model.getEntitiesForPhysicalGroup(dim, group))
        found["model"] = box([tag for _, tag in gmsh.model.getEntities(3)])
        raise _StopBeforeMeshing

    original = gmsh.model.mesh.generate
    gmsh.model.mesh.generate = stop_before_meshing
    try:
        simulation_setup.create_palace(ports.all_active_excitations(), settings)
    except _StopBeforeMeshing:
        pass
    finally:
        gmsh.model.mesh.generate = original
        if gmsh.isInitialized():
            gmsh.finalize()
    assert found, "meshing was not reached"
    return found


@pytest.mark.parametrize("margin", [0, 200, [10, 20, 30, 40]])
def test_drawn_outlines_are_exact(tmp_path, margin):
    """Whatever the oversize is. With 200 um on every side, the dies would overlap."""
    found = dielectrics(tmp_path, margin)
    assert (found["Interposer"], found["Die1"], found["Die2"]) == (CHIP, DIE1, DIE2)
    assert found["model"] == (CHIP[0] - 15, CHIP[1] - 15, CHIP[2] + 15, CHIP[3] + 15)


def test_no_air_setting_still_takes_the_margin(tmp_path):
    """Without settings['air_around'], the air around the model is as wide as the margin."""
    assert dielectrics(tmp_path, 50, air_around=None)["model"] == (CHIP[0] - 50, CHIP[1] - 50, CHIP[2] + 50, CHIP[3] + 50)


@pytest.mark.parametrize("interposer", ["", 'Boundary="399"'])       # 399: nothing is drawn there
def test_dielectric_without_an_outline_gets_the_margin(tmp_path, interposer):
    found = dielectrics(tmp_path, [1, 2, 3, 4], interposer)
    assert found["Interposer"] == (0 - 1, 0 - 3, 210 + 2, 100 + 4)      # around what the model uses of the layout: the dies
    assert (found["Die1"], found["Die2"]) == (DIE1, DIE2)
