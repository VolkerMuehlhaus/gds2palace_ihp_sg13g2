"""Thermal-only layers (stackup reader 1.12.0, schemaVersion 4.0): a <Layer Type="thermal"> is a body in thermal models
and is left out of EM models, also when shapes are drawn on its GDS layer. It can share its GDS layer with an EM layer
(a resistor that is a sheet in EM models and a body in thermal models), and it can be the target of a heat source.
Checks the physical groups of small models, stopped where meshing would start.

    python -m pytest tests/test_thermal_only_layers.py
"""
import os
import sys

import gdstk
import gmsh
import pytest

from gds2palace import gds_reader, simulation_setup, stackup_reader

STACKUP = '''<?xml version="1.0" encoding="UTF-8"?>
<Stackup schemaVersion="4.0">
  <Materials>
    <Material Name="Oxide" Type="Dielectric" Permittivity="4.1" ThermalConductivity="1.1" />
    <Material Name="Cu" Type="Conductor" Conductivity="5.8e7" ThermalConductivity="400" />
    <Material Name="Poly" Type="Conductor" ThermalConductivity="{poly_k}" />
    <Material Name="Film" Type="Resistor" Rs="25" />
  </Materials>
  <ELayers LengthUnit="um">
    <Dielectrics>
      <Dielectric Name="Oxide" Material="Oxide" Zmin="0" Zmax="50" Boundary="301" />
    </Dielectrics>
    <Layers>
      <Layer Name="M_A" Type="conductor" Zmin="20" Zmax="21" Material="Cu" Layer="10" />
      <Layer Name="FILM" Type="sheet" Zmin="10" Zmax="10" Material="Film" Layer="11" />
      <Layer Name="FILM_BODY" Type="{body_type}" Zmin="10" Zmax="{body_zmax}" Material="{body_material}" Layer="11" />
      <Layer Name="HEAT_ONLY" Type="thermal" Zmin="25" Zmax="26" Material="Poly" Layer="14" />
      <Layer Name="BOTTOM" Type="sheet" Zmin="0" Zmax="0" Material="PEC" Layer="13" />
    </Layers>
  </ELayers>
</Stackup>'''

FILM_AREA = 4 * 4
HEAT_ONLY_AREA = 2 * 3


def write_stackup(tmp_path, body_type="thermal", body_zmax="10.5", body_material="Poly", poly_k="20"):
    xml = tmp_path / "stackup.xml"
    xml.write_text(STACKUP.format(body_type=body_type, body_zmax=body_zmax, body_material=body_material,
                                  poly_k=poly_k), encoding="utf-8")
    return str(xml)


def layout(path, heat_only=True):
    """Oxide outline 50 x 50 um (301), a metal (10), a resistor film (11), a shape on the thermal-only layer 14,
    the bottom sheet (13) with its constant temperature (201), a heat source on the film (203) and a via port line
    from the bottom sheet to the metal (202)."""
    lib = gdstk.Library()
    cell = lib.new_cell("top")
    cell.add(gdstk.rectangle((-20, -20), (30, 30), layer=301))
    cell.add(gdstk.rectangle((0, 0), (4, 4), layer=10))
    cell.add(gdstk.rectangle((10, 0), (14, 4), layer=11))
    if heat_only:
        cell.add(gdstk.rectangle((0, 10), (2, 13), layer=14))
    cell.add(gdstk.rectangle((-20, -20), (30, 30), layer=13))
    cell.add(gdstk.rectangle((-20, -20), (30, 30), layer=201))
    cell.add(gdstk.rectangle((1, 1), (1, 3), layer=202))
    cell.add(gdstk.rectangle((11, 1), (13, 3), layer=203))
    lib.write_gds(path)


class _StopBeforeMeshing(Exception):
    pass


def physical_groups(tmp_path, em=False, heat_only=True, heat_source=False):
    """{(dim, name): volume or area} of every 2D and 3D physical group where meshing would start. em: a Palace model,
    else an Elmer thermal model."""
    xml = write_stackup(tmp_path)
    gds = str(tmp_path / "layout.gds")
    layout(gds, heat_only)
    materials, dielectrics, metals = stackup_reader.read_substrate(xml)
    settings = {"unit": 1e-6, "margin": 0.0, "refined_cellsize": 2.0, "meshsize_max": 20.0, "no_gui": True,
                "materials_list": materials, "dielectrics_list": dielectrics, "metals_list": metals,
                "model_basename": "thermal_only"}
    if em:
        ports = simulation_setup.all_simulation_ports()
        ports.add_port(simulation_setup.simulation_port(portnumber=1, voltage=1, port_Z0=50, source_layernum=202,
                                                        from_layername="BOTTOM", to_layername="M_A", direction="z"))
        layernumbers = metals.getlayernumbers() + ports.portlayers
        settings.update(fstart=1e9, fstop=10e9, fstep=1e9, air_around=10, simulation_ports=ports)
    else:
        thermal_objects = simulation_setup.all_thermal_objects()
        thermal_objects.add_consttemp(simulation_setup.constanttemp(temp=300.0, source_layernum=201,
                                                                    target_layername="BOTTOM"))
        if heat_source:
            thermal_objects.add_heatsource(simulation_setup.heatsource(power=0.001, source_layernum=203,
                                                                       target_layername="FILM_BODY"))
        layernumbers = metals.getlayernumbers() + thermal_objects.layers
        settings["thermal_objects"] = thermal_objects
    polygons = gds_reader.read_gds(gds, layernumbers, purposelist=[0], metals_list=metals,
                                   gds_boundary_layers=dielectrics.get_boundary_layers())
    sim_path = str(tmp_path / "model")
    os.makedirs(sim_path, exist_ok=True)
    settings.update(layernumbers=layernumbers, allpolygons=polygons, sim_path=sim_path)
    groups = {}

    def stop_before_meshing(*args, **kwargs):
        for dim in (2, 3):
            for _, group in gmsh.model.getPhysicalGroups(dim):
                name = gmsh.model.getPhysicalName(dim, group)
                groups[(dim, name)] = sum(gmsh.model.occ.getMass(dim, tag)
                                          for tag in gmsh.model.getEntitiesForPhysicalGroup(dim, group))
        raise _StopBeforeMeshing

    original = gmsh.model.mesh.generate
    gmsh.model.mesh.generate = stop_before_meshing
    try:
        if em:
            simulation_setup.create_palace(ports.all_active_excitations(), settings)
        else:
            simulation_setup.create_elmer_thermal(settings)
    except _StopBeforeMeshing:
        pass
    finally:
        gmsh.model.mesh.generate = original
        if gmsh.isInitialized():
            gmsh.finalize()
    assert groups, "meshing was not reached"
    assert settings["metals_list"] is metals          # the script's settings are not changed
    return groups


def names(groups):
    return " ".join(name for _, name in groups)


def test_the_reader_knows_thermal_only_layers(tmp_path):
    materials, dielectrics, metals = stackup_reader.read_substrate(write_stackup(tmp_path))
    body, heat_only, film = (metals.getbylayername(n) for n in ("FILM_BODY", "HEAT_ONLY", "FILM"))
    assert body.is_thermal and heat_only.is_thermal and not film.is_thermal
    assert body.is_metal and not body.is_via and not body.is_sheet          # a body like a conductor
    assert body.thickness == pytest.approx(0.5)
    # no neighbor of another layer, and not an orphan layer either
    assert body not in film.above and not body.above and not body.below
    assert body not in metals.orphan_layers and heat_only not in metals.orphan_layers
    # read from the layout like every layer, for thermal models
    assert 14 in metals.getlayernumbers()
    em = metals.without_thermal_layers()
    assert [m.name for m in em.metals] == [m.name for m in metals.metals if m.name not in ("FILM_BODY", "HEAT_ONLY")]
    assert em.getbylayername("FILM") is film and em.getbylayername("HEAT_ONLY") is None
    assert em.getallbylayernumber(11) == [film] and em.getbylayernumber(14) is None
    assert len(metals.metals) == 5                                          # the list itself is unchanged


def test_a_stackup_without_thermal_only_layers_is_its_own_em_list(tmp_path):
    materials, dielectrics, metals = stackup_reader.read_substrate(write_stackup(tmp_path, body_type="conductor"))
    metals.metals.remove(metals.getbylayername("HEAT_ONLY"))
    assert metals.without_thermal_layers() is metals


def test_schema_version_4_0_is_known():
    assert stackup_reader.SUPPORTED_SCHEMA_VERSION == "4.0"


@pytest.mark.parametrize("change", [
    {"body_zmax": "10"},                    # a thermal-only layer is a volume
    {"body_material": "Film"},              # with a thermal conductivity
    {"body_material": "Unknown"},
    {"poly_k": "0"},
])
def test_a_wrong_thermal_only_layer_stops(tmp_path, change):
    with pytest.raises(SystemExit):
        stackup_reader.read_substrate(write_stackup(tmp_path, **change))


def test_a_thermal_model_has_the_thermal_only_bodies(tmp_path):
    groups = physical_groups(tmp_path)
    volumes = {name: value for (dim, name), value in groups.items() if dim == 3}
    body = [value for name, value in volumes.items() if "FILM_BODY" in name]
    heat_only = [value for name, value in volumes.items() if "HEAT_ONLY" in name]
    assert sum(body) == pytest.approx(FILM_AREA * 0.5)
    assert sum(heat_only) == pytest.approx(HEAT_ONLY_AREA * 1.0)


def test_a_heat_source_can_target_a_thermal_only_layer(tmp_path):
    groups = physical_groups(tmp_path, heat_source=True)
    volumes = {name: value for (dim, name), value in groups.items() if dim == 3}
    body = sum(value for name, value in volumes.items() if "FILM_BODY" in name)
    heat = sum(value for name, value in volumes.items() if "source_203" in name)
    assert heat == pytest.approx(2 * 2 * 0.5)                               # z range of the target layer
    assert body + heat == pytest.approx(FILM_AREA * 0.5)                    # the heat source inside the body


def test_a_thermal_model_warns_for_a_stackup_made_for_em_only(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys.modules[__name__], "STACKUP",
                        STACKUP.replace('schemaVersion="4.0"', 'schemaVersion="4.0" Simulators="FDTD FEM_EM"'))
    physical_groups(tmp_path)
    assert "made for FDTD, FEM (EM), not for FEM (thermal) models" in capsys.readouterr().out
    (tmp_path / "em").mkdir()
    physical_groups(tmp_path / "em", em=True)                         # an EM model: no warning
    assert "made for" not in capsys.readouterr().out


def test_an_em_model_leaves_thermal_only_layers_out(tmp_path):
    with_shape = physical_groups(tmp_path, em=True)
    assert "FILM_BODY" not in names(with_shape) and "HEAT_ONLY" not in names(with_shape)
    assert "FILM" in names(with_shape)                                     # the sheet on the same GDS layer stays
    (tmp_path / "second").mkdir()
    without_shape = physical_groups(tmp_path / "second", em=True, heat_only=False)
    assert sorted(with_shape) == sorted(without_shape)
    for key in with_shape:
        assert with_shape[key] == pytest.approx(without_shape[key]), key
