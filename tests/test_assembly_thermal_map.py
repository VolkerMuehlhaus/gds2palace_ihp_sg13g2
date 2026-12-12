"""The thermal map of an assembly of dies (format 2): a die's thermal export moved into the assembly
(util_thermal_map.place_export), several merged into one map and .tsimcfg (merge_exports, assembly_tsimcfg), the powers
across saves, and coarse device models of a die whose layers and tables have other names in the combined stackup.

The die is klayout_em_export's thermal export of an npn13G2 with Nx = 4, tests/data/thermal_npn13G2_Nx4.gds with its map
tests/data/thermalmap_footprints.json (also used by test_coarse_thermal.py). For the renamed die, the test turns that
layout by 90 degrees and moves it with gdstk, shifts its stackup layers by 1000, and gives every layer and table of the
stackup a "_2", as chiplet_xml_composer does for the second die of a technology.
"""

import copy
import json
import os
import xml.etree.ElementTree as ET

import pytest

from gds2palace import gds_reader, stackup_reader, utilities, util_thermal_devices, util_thermal_map
from gds2palace.util_thermal_map import Placement, assembly_tsimcfg, merge_exports, place_export

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
GDS = os.path.join(DATA, "thermal_npn13G2_Nx4.gds")
MAP = os.path.join(DATA, "thermalmap_footprints.json")
CELL = "npn13G2_Nx4"
POWER = 4e-5
STACKUP = utilities.get_stackup_path("SG13G2_FEM_200um.xml")
SHIFT = 1000            # the die's stackup layers in the assembly
MARKERS = 10000         # the die's marker layers in the assembly


def die_map():
    with open(MAP, encoding="utf-8") as f:
        return json.load(f)


def die_tsimcfg(power=POWER):
    return {"application": "setupThermal", "data_format": "1.0",
            "saved_values": {"unit": 1e-06, "GdsFile": GDS, "SubstrateFile": STACKUP, "cellname": CELL,
                             "purpose": [0, 20]},
            "thermal": [{"source_layernum": 202, "target_layername": "HEAT_TRANSISTOR", "type": "source",
                         "power": power},
                        {"source_layernum": 201, "target_layername": "BACKSIDEGND", "type": "constanttemp",
                         "temp": 298.0}]}


def stackup_names():
    tree = ET.parse(STACKUP)
    layers = [e.get("Name") for e in tree.getroot().iter("Layer")]
    derived = [e.get("Name") for e in tree.getroot().iter("DerivedLayer")]
    tables = [e.get("Name") for e in tree.getroot().iter("Table")]
    return layers + derived, tables


def same_names():
    layers, _ = stackup_names()
    return {name: name for name in layers}


def renamed():
    """{own name: name in the combined stackup} of the second die: every layer with "_2"; and its tables."""
    layers, tables = stackup_names()
    return {name: name + "_2" for name in layers}, {name: name + "_2" for name in tables}


TURNED = Placement((500.0, 300.0), 90.0)


# --- moving one export ---------------------------------------------------------------------------------------


def test_place_export_moves_every_kind_of_key():
    placed = place_export(die_map(), die_tsimcfg(), "U2", MARKERS, renamed()[0], TURNED)
    (source,) = placed.sources
    original = die_map()["sources"][0]
    assert source["layer"] == MARKERS + 202
    assert placed.layers == {202: MARKERS + 202}
    assert source["target_layer"] == "HEAT_TRANSISTOR_2"
    assert source["footprint"]["target_layer"] == "Activ_2"
    assert source["device"] == "U2." + original["device"]
    assert source["instance"] is None and source["lvs_name"] is None      # no LVS names in this export
    assert source["bbox_um"] == TURNED.rect(original["bbox_um"])
    assert source["footprint"]["rect_um"] == TURNED.rect(original["footprint"]["rect_um"])
    assert source["params"] == original["params"] and source["pcell"] == "npn13G2"
    assert source["part"] == "U2" and source["power_from_export_W"] == POWER
    assert placed.rows == [{"source_layernum": MARKERS + 202, "target_layername": "HEAT_TRANSISTOR_2",
                            "type": "source", "power": POWER}]
    assert placed.info["technology"] == "ihp_sg13" and placed.info["marker_offset"] == MARKERS
    assert any("boundary" in note for note in placed.notes)              # the die's own boundary is not carried


def test_placement_turns_as_gdstk_does():
    import gdstk
    cell = gdstk.Cell("A")
    cell.add(gdstk.rectangle((1, 2), (4, 3)))
    for placement in (Placement((10, 20), 90, True), Placement((-5, 7), 180), Placement((0, 0), 270, True)):
        top = gdstk.Cell("T")
        top.add(gdstk.Reference(cell, placement.origin, rotation=placement.rotation * 3.141592653589793 / 180,
                                x_reflection=placement.x_reflection))
        (x1, y1), (x2, y2) = top.bounding_box()
        assert placement.rect([1, 2, 4, 3]) == pytest.approx([x1, y1, x2, y2], abs=1e-6)


def test_a_turn_that_is_no_quarter_turn_leaves_no_footprint():
    placed = place_export(die_map(), die_tsimcfg(), "U2", MARKERS, same_names(), Placement((0, 0), 45))
    assert "footprint" not in placed.sources[0]
    assert any("45 degrees" in note for note in placed.notes)


def test_the_saved_area_leaves_out_and_cuts():
    bbox = TURNED.rect(die_map()["sources"][0]["bbox_um"])
    outside = place_export(die_map(), die_tsimcfg(), "U2", MARKERS, same_names(), TURNED,
                           area=[bbox[2] + 1, bbox[3] + 1, bbox[2] + 9, bbox[3] + 9])
    assert outside.sources == [] and outside.rows == [] and outside.layers == {}
    cut = place_export(die_map(), die_tsimcfg(), "U2", MARKERS, same_names(), TURNED,
                       area=[bbox[0], bbox[1], (bbox[0] + bbox[2]) / 2, bbox[3]])
    assert cut.sources[0]["cut_by_region"] is True and cut.sources[0]["footprint"]["cut_by_region"] is True
    assert cut.rows[0]["power"] == POWER                                   # not scaled


@pytest.mark.parametrize("where, key", [("map", "made_by_a_newer_plugin"), ("source", "hot_spot_um"),
                                        ("footprint", "corner_radius_um"), ("row", "flux")])
def test_a_key_this_gds2palace_does_not_know_is_refused(where, key):
    thermal_map, tsimcfg = die_map(), die_tsimcfg()
    target = {"map": thermal_map, "source": thermal_map["sources"][0],
              "footprint": thermal_map["sources"][0]["footprint"], "row": tsimcfg["thermal"][0]}[where]
    target[key] = 1
    with pytest.raises(ValueError, match=key):
        place_export(thermal_map, tsimcfg, "U2", MARKERS, same_names(), TURNED)


@pytest.mark.parametrize("change, message", [
    (lambda m, t: m.update(format=2), "format 2"),
    (lambda m, t: t.update(application="setupEM"), "not a setupThermal file"),
])
def test_other_files_are_refused(change, message):
    thermal_map, tsimcfg = die_map(), die_tsimcfg()
    change(thermal_map, tsimcfg)
    with pytest.raises(ValueError, match=message):
        place_export(thermal_map, tsimcfg, "U2", MARKERS, same_names(), TURNED)


def test_a_layer_the_combined_stackup_lacks_is_refused():
    names = same_names()
    del names["HEAT_TRANSISTOR"]
    with pytest.raises(ValueError, match="HEAT_TRANSISTOR"):
        place_export(die_map(), die_tsimcfg(), "U2", MARKERS, names, TURNED)


def test_a_marker_beyond_the_gds_limit_is_refused():
    with pytest.raises(ValueError, match="GDS limit"):
        place_export(die_map(), die_tsimcfg(), "U2", 32700, same_names(), TURNED)


def test_the_users_own_heat_source_is_carried():
    tsimcfg = die_tsimcfg()
    tsimcfg["thermal"].append({"source_layernum": 230, "target_layername": "Metal5", "type": "source",
                               "power": 1e-3})
    placed = place_export(die_map(), tsimcfg, "U2", MARKERS, renamed()[0], TURNED)
    assert placed.markers == [{"export_layer": 230, "layer": MARKERS + 230, "power_from_export_W": 1e-3}]
    assert {"source_layernum": MARKERS + 230, "target_layername": "Metal5_2", "type": "source",
            "power": 1e-3} in placed.rows
    merged, rows, _ = merge_exports([placed], "a.gds", "ASSEMBLY")
    assert merged["user_markers"] == [MARKERS + 230]


# --- merging, and the powers across saves ---------------------------------------------------------------------


def two_dies(power_u2=POWER, power_u3=POWER):
    u2 = place_export(die_map(), die_tsimcfg(power_u2), "U2", MARKERS, same_names(), Placement((0, 0)))
    u3 = place_export(die_map(), die_tsimcfg(power_u3), "U3", MARKERS + 1000, renamed()[0], TURNED,
                      table_names=renamed()[1])
    return [u2, u3]


def test_merge_two_instances_of_one_die():
    merged, rows, report = merge_exports(two_dies(), "assembly.gds", "ASSEMBLY")
    assert merged["format"] == util_thermal_map.MAP_FORMAT == 2
    assert [s["layer"] for s in merged["sources"]] == [MARKERS + 202, MARKERS + 1202]
    assert [s["part"] for s in merged["sources"]] == ["U2", "U3"]
    assert [r["target_layername"] for r in rows] == ["HEAT_TRANSISTOR", "HEAT_TRANSISTOR_2"]
    assert merged["parts"]["U3"]["layer_names"]["Cont"] == "Cont_2"
    assert merged["parts"]["U3"]["table_names"]["Si_vs_T_IHP"] == "Si_vs_T_IHP_2"
    assert merged["technology"] == "ihp_sg13"
    assert len(report["new"]) == 2 and report["changed"] == report["kept"] == report["gone"] == []


def test_overlapping_marker_layers_are_refused():
    u2 = place_export(die_map(), die_tsimcfg(), "U2", MARKERS, same_names(), Placement((0, 0)))
    u3 = place_export(die_map(), die_tsimcfg(), "U3", MARKERS, same_names(), TURNED)
    with pytest.raises(ValueError, match="U2 and U3"):
        merge_exports([u2, u3], "a.gds", "ASSEMBLY")


def test_powers_three_way():
    """First save: the exports' powers. Then U2's power is set for the assembly, and U3's export changes: at the next
    save, U2 keeps the assembly's power (its export did not change), U3 gets its export's new one."""
    first, rows, _ = merge_exports(two_dies(), "a.gds", "ASSEMBLY")
    previous_tsimcfg = assembly_tsimcfg(None, "a.gds", "a.xml", "ASSEMBLY", [0], rows)
    previous_tsimcfg["thermal"][0]["power"] = 7e-3                          # U2, set in setupThermal

    merged, rows, report = merge_exports(two_dies(power_u3=2e-4), "a.gds", "ASSEMBLY", first, previous_tsimcfg)
    power = {r["source_layernum"]: r["power"] for r in rows}
    assert power[MARKERS + 202] == 7e-3                                     # kept
    assert power[MARKERS + 1202] == 2e-4                                    # the export changed
    assert report["kept"] == ["U2." + die_map()["sources"][0]["device"]]
    assert report["changed"] == ["U3." + die_map()["sources"][0]["device"]]
    # the record follows the export, so the assembly's 7 mW stays at the save after this one too
    assert [s["power_from_export_W"] for s in merged["sources"]] == [POWER, 2e-4]
    third_tsimcfg = assembly_tsimcfg(previous_tsimcfg, "a.gds", "a.xml", "ASSEMBLY", [0], rows)
    _, rows, report = merge_exports(two_dies(power_u3=2e-4), "a.gds", "ASSEMBLY", merged, third_tsimcfg)
    assert {r["source_layernum"]: r["power"] for r in rows}[MARKERS + 202] == 7e-3
    assert len(report["kept"]) == 2


def test_a_device_that_left_the_assembly_is_reported():
    first, rows, _ = merge_exports(two_dies(), "a.gds", "ASSEMBLY")
    _, _, report = merge_exports(two_dies()[:1], "a.gds", "ASSEMBLY", first, None)
    assert report["gone"] == ["U3." + die_map()["sources"][0]["device"]]


def test_assembly_tsimcfg_keeps_settings_and_boundaries():
    _, rows, _ = merge_exports(two_dies(), "a.gds", "ASSEMBLY")
    first = assembly_tsimcfg(None, "C:\\x\\a.gds", "C:\\x\\a.xml", "ASSEMBLY", [0, 20, 0], rows, outline_layer=9000)
    assert first["saved_values"]["GdsFile"] == "C:/x/a.gds" and first["saved_values"]["purpose"] == [0, 20]
    assert first["thermal"][-1] == {"source_layernum": 9000, "target_layername": "", "type": "constanttemp",
                                    "temp": 300.0}
    first["saved_values"]["refined_cellsize"] = 1.5
    first["thermal"][-1]["target_layername"] = "BACKSIDEGND"
    again = assembly_tsimcfg(copy.deepcopy(first), "C:/x/a.gds", "C:/x/a.xml", "ASSEMBLY", [0], rows,
                             outline_layer=9000)
    assert again["saved_values"]["refined_cellsize"] == 1.5
    assert again["thermal"][-1]["target_layername"] == "BACKSIDEGND"
    assert len(again["thermal"]) == len(rows) + 1


def test_powers_file_of_a_die_with_the_part(tmp_path):
    merged, rows, _ = merge_exports(two_dies(), "a.gds", "ASSEMBLY")
    device = die_map()["sources"][0]["device"]
    path = tmp_path / "powers.csv"
    path.write_text(f"{device} 3m\n", encoding="utf-8")
    powers, _ = util_thermal_map.read_powers(str(path))
    layer_power, report = util_thermal_map.apply_powers(merged, util_thermal_map.with_part(powers, "U3"))
    assert layer_power == {MARKERS + 1202: pytest.approx(3e-3)}
    _, report = util_thermal_map.apply_powers(merged, powers)               # without the part: no match
    assert report["unknown"] == [device]


def test_a_merged_map_is_read_and_an_older_format_still_is(tmp_path):
    merged, _, _ = merge_exports(two_dies(), "a.gds", "ASSEMBLY")
    path = tmp_path / "a_thermalmap.json"
    path.write_text(json.dumps(merged), encoding="utf-8")
    assert util_thermal_map.read_thermal_map(str(path))["parts"]["U3"]["marker_offset"] == MARKERS + 1000
    assert util_thermal_map.read_thermal_map(MAP)["format"] == 1
    merged["format"] = 3
    path.write_text(json.dumps(merged), encoding="utf-8")
    with pytest.raises(ValueError, match="reads up to 2"):
        util_thermal_map.read_thermal_map(str(path))


# --- coarse device models of a renamed die ------------------------------------------------------------------------


def renamed_stackup(folder):
    """SG13G2_FEM_200um.xml with every layer and table renamed with "_2" and every layer number + SHIFT: the second
    die of a technology in a combined stackup."""
    tree = ET.parse(STACKUP)
    root = tree.getroot()
    layer_names, table_names = renamed()
    for e in list(root.iter("Layer")) + list(root.iter("DerivedLayer")):
        e.set("Name", layer_names[e.get("Name")])
        e.set("Layer", str(int(e.get("Layer")) + SHIFT))
        if e.get("Reference") in layer_names:
            e.set("Reference", layer_names[e.get("Reference")])
    for e in root.iter("Operand"):
        e.set("Layer", str(int(e.get("Layer")) + SHIFT))
    for e in root.iter("Table"):
        e.set("Name", table_names[e.get("Name")])
    for e in root.iter("Material"):
        for key, value in list(e.attrib.items()):
            if key.startswith("ThermalConductivityTable") and value in table_names:
                e.set(key, table_names[value])
    for e in root.iter("Dielectric"):
        if e.get("Boundary"):
            e.set("Boundary", str(int(e.get("Boundary")) + SHIFT))
    path = os.path.join(folder, "renamed.xml")
    tree.write(path, encoding="utf-8", xml_declaration=True)
    return path


def placed_gds(folder, placement, layer_shift, marker_shift):
    """The die's export as the composer writes it into an assembly: placed, stackup layers + layer_shift, marker
    layers + marker_shift, flat."""
    import gdstk
    library = gdstk.read_gds(GDS)
    cell = next(c for c in library.cells if c.name == CELL)
    top = gdstk.Cell("ASSEMBLY")
    top.add(gdstk.Reference(cell, placement.origin, rotation=placement.rotation * 3.141592653589793 / 180,
                            x_reflection=placement.x_reflection))
    top.flatten()
    for p in top.polygons:
        p.layer += marker_shift if 201 <= p.layer <= 299 else layer_shift
    out = gdstk.Library(unit=1e-6, precision=1e-9)
    out.add(top)
    path = os.path.join(folder, "assembly.gds")
    out.write_gds(path)
    return path


def coarse_plan(xml, gds, thermal_map, layer, folder):
    materials_list, dielectrics_list, metals_list = stackup_reader.read_substrate(
        xml, variable_overrides={"total_thickness": 750})
    from gds2palace import simulation_setup
    objects = simulation_setup.all_thermal_objects()
    objects.add_heatsource(simulation_setup.heatsource(power=POWER, source_layernum=layer,
                                                       target_layername=thermal_map["sources"][0]["target_layer"]))
    allpolygons = gds_reader.read_gds(gds, metals_list.getlayernumbers() + objects.layers, cellname="",
                                      purposelist=[0, 20], metals_list=metals_list, merge_polygon_size=0,
                                      gds_boundary_layers=dielectrics_list.get_boundary_layers())
    path = os.path.join(str(folder), "map.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(thermal_map, f)
    plan = util_thermal_devices.plan_sources({"thermal_map": path, "device_heat_sources": "coarse"}, allpolygons,
                                             objects, metals_list, mesh_size=lambda layer: 2.0)
    blocked, messages = util_thermal_devices.device_blocks(plan, allpolygons, metals_list)
    return plan, blocked, metals_list, materials_list


def blocks(blocked, metals_list, name):
    layer = metals_list.getbylayername(name)
    return [p for p in blocked.polygons if getattr(p, "device_block", False)
            and metals_list.getbylayernumber(p.layernum) is layer]


def test_coarse_blocks_land_on_the_renamed_dies_layers(tmp_path):
    """The die alone, and the die as the second of its technology in an assembly (turned, moved, renamed): the same
    blocks, on Cont_2 and Metal1_2, at the placed position; the substrate table by its name in the combined stackup."""
    alone_plan, alone, alone_metals, _ = coarse_plan(STACKUP, GDS, die_map(), 202, tmp_path)

    layer_names, table_names = renamed()
    placed = place_export(die_map(), die_tsimcfg(), "U3", MARKERS, layer_names, TURNED, table_names=table_names)
    merged, _, _ = merge_exports([placed], "assembly.gds", "ASSEMBLY")
    xml = renamed_stackup(str(tmp_path))
    gds = placed_gds(str(tmp_path), TURNED, SHIFT, MARKERS)
    plan, blocked, metals, materials = coarse_plan(xml, gds, merged, MARKERS + 202, tmp_path)

    assert list(plan["footprints"]) == [MARKERS + 202]                     # coarse: shapes inside the placed footprint
    assert plan["sources"][0]["technology"] == "ihp_sg13" and plan["sources"][0]["part"] == "U3"
    for own in ("Cont", "Metal1"):
        (a,) = blocks(alone, alone_metals, own)
        (b,) = blocks(blocked, metals, own + "_2")
        assert b.fill_factor == pytest.approx(a.fill_factor, rel=1e-6)
        assert [b.xmin, b.ymin, b.xmax, b.ymax] == pytest.approx(TURNED.rect([a.xmin, a.ymin, a.xmax, a.ymax]),
                                                                 abs=1e-3)
    assert set(plan["sources"][0]["blocks"]) == {"Cont_2", "Metal1_2"}

    record_path = util_thermal_devices.write_sources_record(str(tmp_path), plan, util_thermal_devices_objects(),
                                                            materials_list=materials)
    with open(record_path, encoding="utf-8") as f:
        record = json.load(f)
    assert record["sources"][0]["substrate_table"] == "Si_vs_T_IHP_2"
    assert record["substrate_tables"]["Si_vs_T_IHP_2"]                     # its points, from the renamed table


def util_thermal_devices_objects():
    from gds2palace import simulation_setup
    objects = simulation_setup.all_thermal_objects()
    objects.add_consttemp(simulation_setup.constanttemp(temp=298.0, source_layernum=201,
                                                        target_layername="BACKSIDEGND"))
    return objects


def test_a_layer_the_die_lacks_is_never_another_dies():
    """A die whose stackup has no Cont: its blocks don't use the Cont of another die (the name without _2)."""
    thermal_map = {"parts": {"U3": {"layer_names": {"Metal1": "Metal1_2"}}}}
    assert util_thermal_devices.source_layer_name(thermal_map, {"part": "U3"}, "Cont") is None
    assert util_thermal_devices.source_layer_name(thermal_map, {"part": "U3"}, "Metal1") == "Metal1_2"
    assert util_thermal_devices.source_layer_name({}, {}, "Cont") == "Cont"          # a single layout
    assert util_thermal_devices.source_table_name({"parts": {"U3": {}}}, {"part": "U3"}, "Si") == "Si"


# --- with Elmer: the renamed die gives the same device temperature ------------------------------------------------


def build_coarse(xml, gds, thermal_map, marker_shift, layer_names, sim_root, name):
    """The coarse model of test_coarse_thermal.build, on the given stackup and layout."""
    from gds2palace import simulation_setup
    materials_list, dielectrics_list, metals_list = stackup_reader.read_substrate(
        xml, variable_overrides={"total_thickness": 750})
    objects = simulation_setup.all_thermal_objects()
    objects.add_heatsource(simulation_setup.heatsource(power=POWER, source_layernum=marker_shift + 202,
                                                       target_layername=layer_names["HEAT_TRANSISTOR"]))
    objects.add_consttemp(simulation_setup.constanttemp(temp=298.0, source_layernum=marker_shift + 201,
                                                        target_layername=layer_names["BACKSIDEGND"]))
    layernumbers = metals_list.getlayernumbers() + objects.layers
    allpolygons = gds_reader.read_gds(gds, layernumbers, cellname="", purposelist=[0, 20], metals_list=metals_list,
                                      merge_polygon_size=2.0,
                                      gds_boundary_layers=dielectrics_list.get_boundary_layers())
    map_path = os.path.join(str(sim_root), name + "_thermalmap.json")
    with open(map_path, "w", encoding="utf-8") as f:
        json.dump(thermal_map, f)
    sim_path = os.path.join(str(sim_root), name + "_data")
    os.makedirs(sim_path, exist_ok=True)
    settings = {"unit": 1e-6, "margin": 0.0, "meshsize_max": 100.0, "refined_cellsize": 2.0, "iterative": True,
                "no_gui": True, "device_heat_sources": "coarse", "thermal_map": map_path,
                "fill_factor_correction": True, "thermal_objects": objects, "materials_list": materials_list,
                "dielectrics_list": dielectrics_list, "metals_list": metals_list, "layernumbers": layernumbers,
                "allpolygons": allpolygons, "sim_path": sim_path, "model_basename": name}
    simulation_setup.create_elmer_thermal(settings)
    return sim_path


@pytest.mark.elmer
def test_renamed_die_gives_the_same_device_temperature(tmp_path):
    """One npn13G2, coarse: on its own stackup, and as the second die of its technology (every layer, material
    table and number renamed, marker layers moved), not moved, so the mesh is the same. Same device temperature."""
    import subprocess
    import sys
    sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
    import check_elmer
    elmer = check_elmer.find_elmer_program("ElmerSolver")
    if elmer is None:
        pytest.skip("no Elmer (ELMER_HOME or PATH)")

    own = build_coarse(STACKUP, GDS, die_map(), 0, same_names(), tmp_path, "own")

    layer_names, table_names = renamed()
    placed = place_export(die_map(), die_tsimcfg(), "U3", MARKERS, layer_names, Placement((0.0, 0.0)),
                          table_names=table_names)
    merged, _, _ = merge_exports([placed], "assembly.gds", "ASSEMBLY")
    folder = tmp_path / "assembly"
    folder.mkdir()
    xml = renamed_stackup(str(folder))
    gds = placed_gds(str(folder), Placement((0.0, 0.0)), SHIFT, MARKERS)
    other = build_coarse(xml, gds, merged, MARKERS, layer_names, folder, "renamed")

    for sim_path in (own, other):
        subprocess.run([elmer], cwd=sim_path, check=True, capture_output=True)
    rows_own, _, _ = util_thermal_devices.device_temperatures(own)
    rows_other, _, _ = util_thermal_devices.device_temperatures(other)
    assert rows_other[0]["device"] == "U3." + die_map()["sources"][0]["device"]
    assert rows_other[0]["R_corr_mean_K_per_W"] == rows_own[0]["R_corr_mean_K_per_W"]   # the same table points
    for key in ("dT_mean_K", "dT_device_mean_K", "dT_device_max_K"):
        assert rows_other[0][key] == pytest.approx(rows_own[0][key], rel=1e-3), key   # the iterative solve: 1e-4 run to run
