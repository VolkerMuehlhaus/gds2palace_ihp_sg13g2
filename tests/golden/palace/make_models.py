"""Build the small reference models for the Palace tests (marker `palace`) and the smoke test.

The models are deliberately coarse: a few discrete frequencies, no adaptive sweep, large mesh
cells, so that each solves in seconds. Their meshes are stored, not regenerated, so the tests
isolate Palace from gmsh. Rebuild them only when the config schema that gds2palace writes
changes, then store new expected results (see README.md in this folder).

    python tests/golden/palace/make_models.py [output_dir] [model ...]

Writes output_dir/<model>/{config.json, <model>.msh, port_information.json} and prints the
mesh size. Default output_dir is a folder `built` next to this file.
"""
import os
import sys

import gdstk

from gds2palace import gds_reader, simulation_setup, stackup_reader, utilities

HERE = os.path.dirname(os.path.abspath(__file__))
WORKFLOW = os.path.normpath(os.path.join(HERE, "..", "..", "..", "workflow"))
STACKUP = utilities.get_stackup_path("SG13G2_FEM_200um.xml")

# frequencies in Hz: one low, one in the band, one high. Each point is a full solve.
FPOINTS = [1e9, 20e9, 60e9]


def make_smoke_gds(path):
    """The smoke test layout: a 120 um long, 10 um wide TopMetal2 line over a Metal1 ground, with a via
    port (zero-width line on layers 201 and 202) from Metal1 to TopMetal2 at each end. Written by code
    so that the smoke test needs no example layout; small, so that it solves in seconds."""
    lib = gdstk.Library(unit=1e-6, precision=1e-9)
    cell = lib.new_cell("smoke_line")
    cell.add(gdstk.rectangle((-40, -30), (160, 30), layer=8))        # Metal1 ground, GDS layer 8
    cell.add(gdstk.rectangle((0, -5), (120, 5), layer=134))          # TopMetal2 line, GDS layer 134
    cell.add(gdstk.rectangle((0, -5), (0, 5), layer=201))            # port 1: zero-width box at x = 0
    cell.add(gdstk.rectangle((120, -5), (120, 5), layer=202))        # port 2: zero-width box at x = 120
    lib.write_gds(path)
    return path


def viaport(number, layer, from_layer, to_layer):
    return simulation_setup.simulation_port(portnumber=number, voltage=1, port_Z0=50, source_layernum=layer,
                                            from_layername=from_layer, to_layername=to_layer, direction="z")


MODELS = {
    # the smoke test model: a short thru line written by make_smoke_gds(), shipped in the package as
    # gds2palace/testdata/palace_smoke. Thin chip and air, so that it solves in seconds
    "smoke_line": dict(
        gds=None,
        ports=[viaport(1, 201, "Metal1", "TopMetal2"), viaport(2, 202, "Metal1", "TopMetal2")],
        margin=20, refined_cellsize=10, meshsize_max=50, merge=0,
        variables={"total_thickness": 25, "air_thickness": 40}, fpoints=[1e9, 60e9]),
    # an inductor: merged via arrays, substrate, two ports to the substrate ground sheet
    "inductor_L2n0": dict(
        gds="L_2n0_twoport.gds",
        ports=[viaport(1, 201, "SUBGND", "TopMetal1"), viaport(2, 202, "SUBGND", "TopMetal1")],
        margin=100, refined_cellsize=10, meshsize_max=100, merge=2, variables=None),
    # a MIM capacitor: thin dielectric, via arrays, ports to Metal1
    "capacitor_rfcmim": dict(
        gds="rfcmim_30x15x10_full.gds",
        ports=[viaport(1, 201, "Metal1", "TopMetal1"), viaport(2, 202, "Metal1", "Metal5")],
        margin=30, refined_cellsize=5, meshsize_max=70, merge=1, variables=None),
}


def build(name, out_dir):
    m = MODELS[name]
    sim_path = os.path.join(out_dir, name)
    os.makedirs(sim_path, exist_ok=True)
    gds_path = os.path.join(WORKFLOW, m["gds"]) if m["gds"] else make_smoke_gds(os.path.join(sim_path, name + ".gds"))

    settings = {}
    settings["unit"] = 1e-6
    settings["margin"] = m["margin"]
    settings["fpoint"] = m.get("fpoints", FPOINTS)
    settings["refined_cellsize"] = m["refined_cellsize"]
    settings["cells_per_wavelength"] = 10
    settings["meshsize_max"] = m["meshsize_max"]
    settings["order"] = 2
    settings["no_gui"] = True

    ports = simulation_setup.all_simulation_ports()
    for p in m["ports"]:
        ports.add_port(p)

    if m["variables"]:
        materials, dielectrics, metals = stackup_reader.read_substrate(STACKUP, variable_overrides=m["variables"])
    else:
        materials, dielectrics, metals = stackup_reader.read_substrate(STACKUP)
    layernumbers = metals.getlayernumbers()
    layernumbers.extend(ports.portlayers)
    polygons = gds_reader.read_gds(gds_path, layernumbers, purposelist=[0],
                                   metals_list=metals, merge_polygon_size=m["merge"],
                                   gds_boundary_layers=dielectrics.get_boundary_layers())

    settings["simulation_ports"] = ports
    settings["materials_list"] = materials
    settings["dielectrics_list"] = dielectrics
    settings["metals_list"] = metals
    settings["layernumbers"] = layernumbers
    settings["allpolygons"] = polygons
    settings["sim_path"] = sim_path
    settings["model_basename"] = name

    simulation_setup.create_palace(ports.all_active_excitations(), settings)

    msh = os.path.join(sim_path, name + ".msh")
    print(f"\n[make_models] {name}: mesh {os.path.getsize(msh) / 1e6:.2f} MB -> {sim_path}\n", flush=True)


if __name__ == "__main__":
    args = sys.argv[1:]
    out_dir = args[0] if args and args[0] not in MODELS else os.path.join(HERE, "built")
    names = [a for a in args if a in MODELS] or list(MODELS)
    for n in names:
        build(n, out_dir)
