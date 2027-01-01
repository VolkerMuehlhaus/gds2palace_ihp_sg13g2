"""Temperature coefficients and Simulators (stackup reader 1.12.0, schemaVersion 4.0).

TC1/TC2 with TNom/TMin/TMax (degC) on a Conductor or Resistor material, as in SPICE:
R(T) = R(TNom) * (1 + TC1*dT + TC2*dT^2), so Rs scales with that factor and Conductivity with its inverse.
settings['temperature'] (degC) sets the model temperature; without it the stackup values are used unchanged.
<Stackup Simulators="FDTD FEM_EM FEM_thermal"> names the kinds of simulation a stackup is made for; another kind
gives a warning.

    python -m pytest tests/test_temperature_coefficients.py
"""
import json
import os
import xml.etree.ElementTree as ET

import gdstk
import pytest

from gds2palace import gds_reader, simulation_setup, stackup_reader

STACKUP = '''<?xml version="1.0" encoding="UTF-8"?>
<Stackup schemaVersion="4.0" {simulators}>
  <Materials>
    <Material Name="Oxide" Type="Dielectric" Permittivity="4.1" />
    <Material Name="Cu" Type="Conductor" Conductivity="5e7" {cu_tc} />
    <Material Name="Film" Type="Resistor" Rs="25" TC1="-1e-3" TC2="2e-6" TNom="25" TMin="-40" TMax="125" />
  </Materials>
  <ELayers LengthUnit="um">
    <Dielectrics>
      <Dielectric Name="Oxide" Material="Oxide" Zmin="0" Zmax="50" Boundary="301" />
    </Dielectrics>
    <Layers>
      <Layer Name="M_A" Type="conductor" Zmin="20" Zmax="21" Material="Cu" Layer="10" />
      <Layer Name="FILM" Type="sheet" Zmin="10" Zmax="10" Material="Film" Layer="11" />
      <Layer Name="BOTTOM" Type="sheet" Zmin="0" Zmax="0" Material="PEC" Layer="13" />
    </Layers>
  </ELayers>
</Stackup>'''

CU_TC = 'TC1="3.5e-3" TNom="25" TMin="-40" TMax="125"'


def parse(cu_tc=CU_TC, simulators=""):
    return stackup_reader.parse_substrate(ET.fromstring(STACKUP.format(cu_tc=cu_tc, simulators=simulators)))


def test_values_at_a_temperature():
    materials, _, _ = parse()
    cu, film, oxide = (materials.get_by_name(n) for n in ("Cu", "Film", "Oxide"))
    assert cu.sigma_at(25) == pytest.approx(5e7)
    assert cu.sigma_at(125) == pytest.approx(5e7 / (1 + 3.5e-3 * 100))
    assert film.Rs_at(125) == pytest.approx(25 * (1 - 1e-3 * 100 + 2e-6 * 100 ** 2))
    assert film.Rs_at(-40) == pytest.approx(25 * (1 + 1e-3 * 65 + 2e-6 * 65 ** 2))
    assert oxide.temperature_factor(125) == 1.0 and not oxide.has_temperature_coefficients


def test_at_temperature_copies_the_materials(capsys):
    materials, _, _ = parse()
    hot = materials.at_temperature(85)
    assert hot is not materials
    assert hot.get_by_name("Cu").sigma == pytest.approx(5e7 / (1 + 3.5e-3 * 60))
    assert hot.get_by_name("Film").Rs == pytest.approx(25 * (1 - 1e-3 * 60 + 2e-6 * 60 ** 2))
    assert materials.get_by_name("Cu").sigma == 5e7        # the stackup's own values stay
    assert hot.get_by_name("Oxide") is materials.get_by_name("Oxide")
    out = capsys.readouterr().out
    assert "Temperature 85 degC" in out and "Cu, Film" in out and "WARNING" not in out


def test_outside_the_valid_range_is_a_warning(capsys):
    materials, _, _ = parse()
    hot = materials.at_temperature(150)
    assert hot.get_by_name("Cu").sigma == pytest.approx(5e7 / (1 + 3.5e-3 * 125))
    assert "WARNING: temperature 150 degC is outside the valid range" in capsys.readouterr().out


def test_without_coefficients_the_list_stays():
    materials, _, _ = parse(cu_tc="")
    materials.materials = [m for m in materials.materials if m.name != "Film"]
    assert materials.at_temperature(85) is materials


@pytest.mark.parametrize("cu_tc, message", [
    ('TC1="3.5e-3"', "need TNom, TMin and TMax"),
    ('TC1="3.5e-3" TNom="25" TMin="-40"', "missing: TMax"),
    ('TNom="25" TMin="-40" TMax="125"', "without TC1 or TC2"),
    ('TC1="3.5e-3" TNom="150" TMin="-40" TMax="125"', "TNom=150 between them"),
    ('TC1="-0.02" TNom="25" TMin="-40" TMax="125"', "resistance of 0 or below"),
])
def test_wrong_coefficients_stop(capsys, cu_tc, message):
    with pytest.raises(SystemExit):
        parse(cu_tc=cu_tc)
    assert message in capsys.readouterr().out


def test_coefficients_only_on_conductor_and_resistor(capsys):
    xml = STACKUP.format(cu_tc="", simulators="").replace(
        '<Material Name="Oxide" Type="Dielectric" Permittivity="4.1" />',
        '<Material Name="Oxide" Type="Dielectric" Permittivity="4.1" TC1="1e-3" TNom="25" TMin="-40" TMax="125" />')
    with pytest.raises(SystemExit):
        stackup_reader.parse_substrate(ET.fromstring(xml))
    assert "Conductor and Resistor materials only" in capsys.readouterr().out


def test_known_attributes():
    xml = ET.fromstring(STACKUP.format(cu_tc=CU_TC, simulators='Simulators="FEM_EM FDTD"'))
    assert stackup_reader.find_unknown_names(xml) == []


def test_simulators(capsys):
    _, _, metals = parse(simulators='Simulators="fem_em, FDTD"')
    assert metals.simulators == ["FEM_EM", "FDTD"]                     # spelled as the format does
    for simulator in ("FEM_EM", "palace", "elmer", "FDTD", "openEMS"):
        assert stackup_reader.simulator_note(metals, simulator) is None
    note = stackup_reader.simulator_note(metals, "elmer_thermal")
    assert "made for FEM (EM), FDTD, not for FEM (thermal) models" in note
    assert stackup_reader.simulator_note(metals, "FEM_thermal") == note
    assert metals.without_thermal_layers().simulators == ["FEM_EM", "FDTD"]
    _, _, metals = parse(simulators='Simulators="FEM_thermal"')
    assert "made for FEM (thermal), not for FDTD models" in stackup_reader.simulator_note(metals, "openems")
    _, _, metals = parse(simulators='Simulators="mom FEM_EM"')           # MoM: a name for solvers of other tools
    assert metals.simulators == ["MOM", "FEM_EM"] and capsys.readouterr().out == ""
    assert stackup_reader.simulator_note(metals, "palace") is None
    assert "made for MoM, FEM (EM), not for FDTD models" in stackup_reader.simulator_note(metals, "openems")
    _, _, metals = parse()
    assert metals.simulators is None and stackup_reader.simulator_note(metals, "FEM_EM") is None
    _, _, metals = parse(simulators='Simulators="FEM_EM palace"')        # simulator names are not kinds
    assert metals.simulators == ["FEM_EM", "palace"]
    assert 'unknown kind of simulation "palace"' in capsys.readouterr().out


def palace_model(tmp_path, settings_extra, simulators=""):
    """A Palace model of a metal plate above the bottom sheet with a via port; returns the conductivity of the
    metal in the Palace configuration file and the printed text is left for capsys."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    xml = tmp_path / "stackup.xml"
    xml.write_text(STACKUP.format(cu_tc=CU_TC, simulators=simulators), encoding="utf-8")
    lib = gdstk.Library()
    cell = lib.new_cell("top")
    cell.add(gdstk.rectangle((-20, -20), (30, 30), layer=301))
    cell.add(gdstk.rectangle((0, 0), (4, 4), layer=10))
    cell.add(gdstk.rectangle((-20, -20), (30, 30), layer=13))
    cell.add(gdstk.rectangle((1, 1), (1, 3), layer=202))
    gds = str(tmp_path / "layout.gds")
    lib.write_gds(gds)
    materials, dielectrics, metals = stackup_reader.read_substrate(str(xml))
    ports = simulation_setup.all_simulation_ports()
    ports.add_port(simulation_setup.simulation_port(portnumber=1, voltage=1, port_Z0=50, source_layernum=202,
                                                    from_layername="BOTTOM", to_layername="M_A", direction="z"))
    layernumbers = metals.getlayernumbers() + ports.portlayers
    polygons = gds_reader.read_gds(gds, layernumbers, purposelist=[0], metals_list=metals,
                                   gds_boundary_layers=dielectrics.get_boundary_layers())
    sim_path = str(tmp_path / "model")
    os.makedirs(sim_path, exist_ok=True)
    settings = {"unit": 1e-6, "margin": 0.0, "refined_cellsize": 4.0, "meshsize_max": 20.0, "no_gui": True,
                "materials_list": materials, "dielectrics_list": dielectrics, "metals_list": metals,
                "model_basename": "tc", "fstart": 1e9, "fstop": 10e9, "fstep": 1e9, "air_around": 10,
                "simulation_ports": ports, "layernumbers": layernumbers, "allpolygons": polygons,
                "sim_path": sim_path, "conductor_model": "solve_inside"}
    settings.update(settings_extra)
    simulation_setup.create_palace(ports.all_active_excitations(), settings)
    config = json.load(open(os.path.join(sim_path, "config.json"), encoding="utf-8"))
    conductivities = [m.get("Conductivity") for m in config["Domains"]["Materials"] if m.get("Conductivity")]
    return conductivities


def test_palace_model_at_a_temperature(tmp_path, capsys):
    hot = palace_model(tmp_path / "hot", {"temperature": 125})
    room = palace_model(tmp_path / "room", {})
    assert room and hot
    assert max(hot) == pytest.approx(5e7 / (1 + 3.5e-3 * 100), rel=1e-6)
    assert max(room) == pytest.approx(5e7, rel=1e-6)
    assert "Temperature 125 degC" in capsys.readouterr().out


def test_palace_model_warns_for_another_simulator(tmp_path, capsys):
    palace_model(tmp_path, {}, simulators='Simulators="FDTD FEM_thermal"')
    assert "made for FDTD, FEM (thermal), not for FEM (EM) models" in capsys.readouterr().out
