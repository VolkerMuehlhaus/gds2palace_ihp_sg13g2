########################################################################
#
# Copyright 2025 Volker Muehlhaus and IHP PDK Authors
#
# Licensed under the GNU General Public License, Version 3.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    https://www.gnu.org/licenses/gpl-3.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
########################################################################

"""Powers from a circuit simulation onto the heat sources of a thermal export.

The KLayout EM Export plug-in's thermal export puts each device on a heat source layer of its own and writes
<name>_thermalmap.json: per heat source its layer, the layout device and, from LVS, the schematic instance name. A
circuit simulation gives the power per instance. This module brings the two together:

    thermal_map = read_thermal_map("amp_thermal_thermalmap.json")
    powers, problems = read_powers("powers.csv")
    layer_power, report = apply_powers(thermal_map, powers)

The powers file has one line per device: name and power in W, separated by a comma, semicolon, tab or spaces.
The name is the schematic instance name as in the LVS netlist (Q1, Xcore.Q1), the name in the LVS database (1,
CORE.1) or the layout device id of the map; case does not matter. The power is a number, SPICE suffixes and a
trailing W allowed (1.5m, 1.5mW, 1.5e-3). Lines starting with # * or ; are comments, a first line without a number
is a header.

Nothing is set silently: heat sources without a power, names that match no heat source or more than one, and
names given twice are all reported, and only the matched heat sources get a power.

Command line, writes the powers into a setupThermal file (.tsimcfg):
    python -m gds2palace.util_thermal_map <name>_thermalmap.json powers.csv <name>.tsimcfg [--part U2]

Assemblies of dies (format 2): chiplet_xml_composer builds the thermal model of an assembly from the thermal export
of each die. place_export() moves one export into the assembly: new marker layers, the die's layer names in the
combined stackup, its placement, and its part id in front of the device names. merge_exports() joins the placed
exports into one map and the heat source rows of one .tsimcfg, assembly_tsimcfg() writes that file. Every key of the
map, of a source and of a .tsimcfg row has a kind (KEY_KINDS), which says what a move does to it. A key that is not
listed is refused: a newer export would otherwise be copied with values that belong to the die, not the assembly.
"""

import json
import math
import re
import sys

MAP_FORMAT = 2              # highest format this reads; the plug-in writes 1, a merged map is 2
EXPORT_FORMAT = 1           # the format of a die's own export, the input of place_export
GDS_LAYER_MAX = 32767       # GDS stores the layer number as a signed 16 bit number
SUFFIXES = {"t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3, "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15}
_LINE = re.compile(r"^(.*?)[\s,;]+([^\s,;]+)\s*$")
_VALUE = re.compile(r"^([-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?)(meg|[tgkmunpf])?w?$")


def read_thermal_map(path):
    """The thermal map written by the thermal export. Raises ValueError if it is not one."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise ValueError(f"{path} is not a readable thermal map: {e}")
    if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
        raise ValueError(f"{path} is not a thermal map (no 'sources')")
    if data.get("format", MAP_FORMAT) > MAP_FORMAT:
        raise ValueError(f"{path} has format {data.get('format')}; this gds2palace reads up to {MAP_FORMAT}")
    return data


def parse_number(text):
    """A number with an optional SI suffix, as in pcell parameters: '0.9u', '4', '1.5e-6', or None."""
    m = _VALUE.match(text.strip().lower())
    if m is None or text.strip().lower().endswith("w"):
        return None
    return float(m.group(1)) * SUFFIXES.get(m.group(2), 1.0)


def parse_power(text):
    """Power in W from '1.5m', '1.5mW', '0.0015', or None."""
    m = _VALUE.match(text.strip().lower())
    if m is None:
        return None
    return float(m.group(1)) * SUFFIXES.get(m.group(2), 1.0)


def read_powers(path):
    """([(name, power in W, line number)], [problem]) from a powers file (see the module docstring)."""
    powers, problems = [], []
    with open(path, encoding="utf-8-sig") as f:
        lines = f.read().splitlines()
    first = True
    for number, line in enumerate(lines, 1):
        text = line.strip()
        if not text or text[0] in "#*;":
            continue
        m = _LINE.match(text)
        power = parse_power(m.group(2)) if m else None
        if power is None:
            if not first:
                problems.append(f"line {number}: no name and power in W: {text}")
            first = False
            continue
        first = False
        powers.append((m.group(1).strip().strip('"'), power, number))
    return powers, problems


def _keys(source):
    return {str(source[k]).upper() for k in ("instance", "lvs_name", "device") if source.get(k)}


def apply_powers(thermal_map, powers):
    """{heat source layer: power in W} for the powers [(name, W, line)] that match one heat source of thermal_map,
    and a report: assigned [(layer, name, W)], missing (heat sources without a power: instance or device id),
    unknown (names matching no heat source), ambiguous (names matching several), duplicate (heat sources given
    more than one power; none is used), negative (names with a power below 0, used as given)."""
    sources = thermal_map["sources"]
    keys = [_keys(s) for s in sources]
    given = {}
    report = {"assigned": [], "missing": [], "unknown": [], "ambiguous": [], "duplicate": [], "negative": []}
    for name, power, _ in powers:
        matches = [i for i, k in enumerate(keys) if name.upper() in k]
        if not matches:
            report["unknown"].append(name)
        elif len(matches) > 1:
            report["ambiguous"].append(name)
        else:
            given.setdefault(matches[0], []).append((name, power))
        if power < 0:
            report["negative"].append(name)
    layer_power = {}
    for i, source in enumerate(sources):
        label = source.get("instance") or source.get("device")
        if i not in given:
            report["missing"].append(label)
        elif len(given[i]) > 1:
            report["duplicate"].append(label + ": " + ", ".join(n for n, _ in given[i]))
        else:
            name, power = given[i][0]
            layer_power[source["layer"]] = power
            report["assigned"].append((source["layer"], name, power))
    return layer_power, report


def describe_report(report, total):
    """The report of apply_powers as text lines."""
    lines = [f"{len(report['assigned'])} of {total} heat source(s) got a power."]
    for key, text in (("missing", "Heat sources without a power (unchanged)"),
                      ("unknown", "Names that match no heat source"),
                      ("ambiguous", "Names that match several heat sources (give the instance name)"),
                      ("duplicate", "Heat sources with several powers (none used)"),
                      ("negative", "Negative powers (used as given)")):
        if report[key]:
            lines.append(f"{text}: " + ", ".join(report[key]))
    return lines


def apply_to_tsimcfg(path, layer_power):
    """Write the powers into the heat sources of a setupThermal file. Returns the number of sources set."""
    with open(path) as f:
        data = json.load(f)
    count = 0
    for t in data.get("thermal", []):
        if "SOURCE" in str(t.get("type", "")).upper() and t.get("source_layernum") in layer_power:
            t["power"] = layer_power[t["source_layernum"]]
            count += 1
    with open(path, "w") as f:
        json.dump(data, f, indent=4)
    return count


# --- assemblies of dies (format 2) ------------------------------------------------------------------------------

# What a move into an assembly does to a key:
MARKER = "marker"           # a marker layer number: renumbered
NAME = "name"               # a stackup layer name: the part's name in the combined stackup
COORDINATES = "coordinates"  # [x1, y1, x2, y2] in um: placed
DEVICE = "device"           # a device name: the part id in front
PLAIN = "plain"             # copied as it is
NESTED = "nested"           # a dict with keys of its own (footprint)
PART = "part"               # top-level key of the die's map: kept in the part's entry of the merged map
FRAME = "frame"             # top-level key that the merged map sets for the assembly (gds, cellname, format)
DROPPED = "dropped"         # top-level key that has no meaning in the assembly (the die's region outline)

# Top-level keys of a die's export (format 1), written by klayout_em_export's thermal export
MAP_KEYS = {"format": FRAME, "gds": FRAME, "cellname": FRAME, "technology": PART, "target_layer": NAME,
            "outline_layer": DROPPED, "lvsdb": PART, "user_markers": MARKER, "note": DROPPED, "resistors": PART,
            "source": PART, "sources": NESTED}
SOURCE_KEYS = {"layer": MARKER, "device": DEVICE, "instance": DEVICE, "lvs_name": DEVICE, "pcell": PLAIN,
               "params": PLAIN, "bbox_um": COORDINATES, "area_um2": PLAIN, "polygons": PLAIN,
               "heat_area_from": PLAIN, "target_layer": NAME, "unheated_poly_um2": PLAIN, "emitter_contact_um2": PLAIN,
               "emitter_contact_layer": NAME, "from_pdk": PLAIN, "cut_by_region": PLAIN, "footprint": NESTED}
FOOTPRINT_KEYS = {"rect_um": COORDINATES, "target_layer": NAME, "from": PLAIN, "cut_by_region": PLAIN}
ROW_KEYS = {"type": PLAIN, "source_layernum": MARKER, "target_layername": NAME, "power": PLAIN, "temp": PLAIN}
KEY_KINDS = {"map": MAP_KEYS, "source": SOURCE_KEYS, "footprint": FOOTPRINT_KEYS, "tsimcfg row": ROW_KEYS}
# keys that only a merged map has: a source's part and the power it last had in the die's export
MERGED_SOURCE_KEYS = ("part", "power_from_export_W")


class Placement:
    """Where a die's export lies in the assembly, as gdstk places a cell: mirrored top to bottom (y -> -y) if
    x_reflection, then turned by rotation (degrees, counterclockwise), then moved to origin (um)."""

    def __init__(self, origin=(0.0, 0.0), rotation=0.0, x_reflection=False):
        self.origin = (float(origin[0]), float(origin[1]))
        self.rotation = float(rotation)
        self.x_reflection = bool(x_reflection)

    def point(self, x, y):
        if self.x_reflection:
            y = -y
        a = math.radians(self.rotation)
        c, s = math.cos(a), math.sin(a)
        return x * c - y * s + self.origin[0], x * s + y * c + self.origin[1]

    def quarter_turns(self):
        """True if the rotation is a multiple of 90 degrees: a rectangle stays an axis-parallel rectangle."""
        return abs(self.rotation / 90.0 - round(self.rotation / 90.0)) < 1e-9

    def rect(self, rect):
        """The bounding box [x1, y1, x2, y2] of the placed rectangle, rounded to 0.1 nm."""
        x1, y1, x2, y2 = rect
        points = [self.point(x, y) for x, y in ((x1, y1), (x2, y1), (x2, y2), (x1, y2))]
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        return [round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4)]


class PlacedExport:
    """One die's export in the assembly's frame (place_export)."""

    def __init__(self, part):
        self.part = part
        self.sources = []           # the map's sources, moved
        self.rows = []              # the .tsimcfg's heat source rows, moved; 'power' = the export's power
        self.layers = {}            # marker layer in the export -> marker layer in the assembly
        self.markers = []           # [{'export_layer', 'layer', 'power_from_export_W'}]: the user's own heat sources
        self.info = {}              # the part's entry in the merged map
        self.notes = []             # what was not carried, for the user

    def drop(self, layers, reason):
        """Leave out the heat sources on these marker layers (assembly numbers), e.g. none of their shapes is in the
        saved area."""
        layers = set(layers)
        if not layers:
            return
        gone = [s for s in self.sources if s["layer"] in layers]
        self.sources = [s for s in self.sources if s["layer"] not in layers]
        self.rows = [r for r in self.rows if r["source_layernum"] not in layers]
        self.markers = [m for m in self.markers if m["layer"] not in layers]
        self.layers = {old: new for old, new in self.layers.items() if new not in layers}
        self.notes.append(f"{self.part}: {len(layers)} heat source(s) left out, {reason}"
                          + (": " + ", ".join(s["device"] for s in gone[:5]) + (" ..." if len(gone) > 5 else "")
                             if gone else ""))


def _check_keys(data, kinds, what, where):
    unknown = sorted(set(data) - set(kinds))
    if unknown:
        raise ValueError(f"{where}: {what} has the key(s) {', '.join(unknown)}, which this gds2palace does not know. "
                         "A newer KLayout plug-in wrote it: update gds2palace, so that nothing of the die is copied "
                         "into the assembly unchanged.")


def _name(layer_names, name, part, where):
    if name is None or name == "":
        return name
    if name not in layer_names:
        raise ValueError(f"{where}: {part}'s export uses the stackup layer {name}, which {part}'s stackup in the "
                         "assembly doesn't have. Export the die with the stackup it has in the assembly.")
    return layer_names[name]


def _device(part, name):
    return None if name is None or name == "" else f"{part}.{name}"


def _inside(rect, area):
    return rect[0] >= area[0] - 1e-6 and rect[1] >= area[1] - 1e-6 and rect[2] <= area[2] + 1e-6 and \
        rect[3] <= area[3] + 1e-6


def _apart(rect, area):
    return rect[2] <= area[0] or rect[0] >= area[2] or rect[3] <= area[1] or rect[1] >= area[3]


def place_export(thermal_map, tsimcfg, part, marker_offset, layer_names, placement, area=None, table_names=None,
                 technology=None, where="the thermal export"):
    """One die's thermal export, moved into the assembly.

    thermal_map, tsimcfg: the die's map and setupThermal file (dicts, as read from the files). part: the part id
    (U2). marker_offset: added to each marker layer (U2's 202 is the assembly's marker_offset + 202). layer_names:
    {name in the die's own stackup: name in the combined stackup}, for every layer the export names. placement:
    a Placement. area: [x1, y1, x2, y2] in the assembly, or None: sources outside it are left out, those it cuts are
    marked cut_by_region (their power is not scaled). table_names: {table name in the die's own stackup: name in the
    combined stackup}, for the substrate table of the coarse device models. technology: overrides the map's.

    Returns a PlacedExport. Raises ValueError for a map of another format, a key that this gds2palace doesn't know,
    a layer name that the combined stackup doesn't have, or a layer number beyond the GDS limit."""
    if not isinstance(thermal_map, dict) or not isinstance(thermal_map.get("sources"), list):
        raise ValueError(f"{where} is not a thermal map")
    if thermal_map.get("format", EXPORT_FORMAT) != EXPORT_FORMAT:
        raise ValueError(f"{where} has format {thermal_map.get('format')}: only the export of a single layout "
                         f"(format {EXPORT_FORMAT}) can be placed in an assembly")
    if not isinstance(tsimcfg, dict) or tsimcfg.get("application") != "setupThermal":
        raise ValueError(f"{where}: its .tsimcfg is not a setupThermal file")
    _check_keys(thermal_map, MAP_KEYS, "the map", where)
    placed = PlacedExport(part)

    def layer(old):
        new = int(old) + int(marker_offset)
        if new > GDS_LAYER_MAX:
            raise ValueError(f"{where}: {part}'s marker layer {old} becomes {new}, beyond the GDS limit of "
                             f"{GDS_LAYER_MAX}")
        placed.layers[int(old)] = new
        return new

    rows = tsimcfg.get("thermal") or []
    for row in rows:
        _check_keys(row, ROW_KEYS, f"the row of layer {row.get('source_layernum')}", where)
    powers = {int(r["source_layernum"]): float(r.get("power") or 0.0) for r in rows
              if "SOURCE" in str(r.get("type", "")).upper() and r.get("source_layernum") is not None}

    quarter = placement.quarter_turns()
    dropped_footprints, outside, cut = 0, [], 0
    for source in thermal_map["sources"]:
        _check_keys(source, SOURCE_KEYS, f"the source on layer {source.get('layer')}", where)
        new = {}
        for key, value in source.items():
            kind = SOURCE_KEYS[key]
            if kind == MARKER:
                new[key] = layer(value)
            elif kind == NAME:
                new[key] = _name(layer_names, value, part, where)
            elif kind == COORDINATES:
                new[key] = placement.rect(value) if value is not None else None
            elif kind == DEVICE:
                new[key] = _device(part, value)
            elif kind == NESTED:
                if value is None:
                    new[key] = None
                    continue
                _check_keys(value, FOOTPRINT_KEYS, f"the footprint of the source on layer {source.get('layer')}",
                            where)
                if not quarter:
                    dropped_footprints += 1
                    continue        # a turned rectangle is no footprint: the device stays detailed
                footprint = {}
                for k, v in value.items():
                    kind = FOOTPRINT_KEYS[k]
                    footprint[k] = (placement.rect(v) if kind == COORDINATES else
                                    _name(layer_names, v, part, where) if kind == NAME else v)
                new[key] = footprint
            else:
                new[key] = value
        if area is not None and new.get("bbox_um") is not None:
            if _apart(new["bbox_um"], area):
                outside.append(new["layer"])
            elif not _inside(new["bbox_um"], area):
                new["cut_by_region"] = True
                cut += 1
            footprint = new.get("footprint")
            if footprint is not None and not _inside(footprint["rect_um"], area):
                footprint["cut_by_region"] = True
        old = int(source["layer"])
        if old not in powers:
            placed.notes.append(f"{part}: the source on layer {old} has no row in the .tsimcfg: power 0 W")
        new["part"] = part
        new["power_from_export_W"] = powers.get(old, 0.0)
        placed.sources.append(new)
        placed.rows.append({"source_layernum": new["layer"], "target_layername": new.get("target_layer"),
                            "type": "source", "power": powers.get(old, 0.0)})

    # the user's own heat sources (markers drawn in the die's layout, or rows added in setupThermal): their rows
    mapped = {int(s["layer"]) for s in thermal_map["sources"]}
    boundaries = 0
    for row in rows:
        old = row.get("source_layernum")
        if "SOURCE" not in str(row.get("type", "")).upper():
            boundaries += 1
            continue
        if old is None or int(old) in mapped:
            continue
        new_layer = layer(old)
        placed.markers.append({"export_layer": int(old), "layer": new_layer,
                               "power_from_export_W": powers.get(int(old), 0.0)})
        placed.rows.append({"source_layernum": new_layer,
                            "target_layername": _name(layer_names, row.get("target_layername"), part, where),
                            "type": "source", "power": powers.get(int(old), 0.0)})

    if outside:
        placed.drop(outside, "outside the saved area")
    if cut:
        placed.notes.append(f"{part}: {cut} heat source(s) cut by the saved area; their power is not scaled")
    if dropped_footprints:
        placed.notes.append(f"{part}: placed at {placement.rotation:g} degrees, so {dropped_footprints} device(s) "
                            "have no footprint and stay detailed in a coarse model")
    if boundaries:
        placed.notes.append(f"{part}: {boundaries} boundary row(s) of the die's .tsimcfg not carried: the assembly "
                            "has boundaries of its own")
    info = {"technology": technology or thermal_map.get("technology"), "marker_offset": int(marker_offset),
            "layer_names": dict(layer_names), "export_gds": thermal_map.get("gds"),
            "export_cellname": thermal_map.get("cellname")}
    if table_names:
        info["table_names"] = dict(table_names)
    for key, kind in MAP_KEYS.items():
        if kind == PART and key in thermal_map and key != "technology":
            info[key] = thermal_map[key]
    if placed.markers:
        info["markers"] = placed.markers
    placed.info = info
    return placed


def _same_power(a, b):
    return a is not None and b is not None and math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-15)


def merge_exports(placed, gds, cellname, previous_map=None, previous_tsimcfg=None):
    """One map and the heat source rows of one .tsimcfg from the placed exports (place_export).

    Powers, with the map and .tsimcfg of the previous save (or None): a device new in the assembly gets the power of
    its die's export. A device whose export power is the one recorded at the previous save keeps its power in the
    previous .tsimcfg, which may have been set for the assembly since. A device whose export power changed gets the
    new one. Devices are matched by part and device name, the user's own heat sources by part and layer in the export.

    Returns (map, rows, report): report = {'new': [names], 'kept': [names], 'changed': [names], 'gone': [names],
    'notes': [lines]}. Raises ValueError if two parts got the same marker layer."""
    seen = {}
    for p in placed:
        for layer in list(p.layers.values()):
            if layer in seen:
                raise ValueError(f"marker layer {layer} is used by {seen[layer]} and {p.part}: give the parts "
                                 "marker offsets that don't overlap")
            seen[layer] = p.part

    previous_power = {}
    for row in (previous_tsimcfg or {}).get("thermal") or []:
        if "SOURCE" in str(row.get("type", "")).upper() and row.get("source_layernum") is not None:
            previous_power[int(row["source_layernum"])] = row.get("power")
    before = {}                 # (part, device or marker) -> (power from export, power in the assembly file)
    if previous_map and previous_map.get("format") == MAP_FORMAT:
        for s in previous_map.get("sources") or []:
            if s.get("part") is not None:
                before[(s["part"], s.get("device"))] = (s.get("power_from_export_W"),
                                                         previous_power.get(int(s["layer"])))
        for part, info in (previous_map.get("parts") or {}).items():
            for m in info.get("markers") or []:
                before[(part, f"marker {m['export_layer']}")] = (m.get("power_from_export_W"),
                                                                 previous_power.get(int(m["layer"])))

    report = {"new": [], "kept": [], "changed": [], "gone": [], "notes": []}

    def power(key, label, from_export):
        if key not in before:
            report["new"].append(label)
            return from_export
        recorded, current = before.pop(key)
        if _same_power(recorded, from_export):
            report["kept"].append(label)
            return from_export if current is None else current
        report["changed"].append(label)
        return from_export

    sources, rows, parts, markers = [], [], {}, []
    for p in placed:
        row_of = {r["source_layernum"]: dict(r) for r in p.rows}
        for s in p.sources:
            row = row_of.pop(s["layer"])
            row["power"] = power((p.part, s.get("device")), s.get("instance") or s.get("device"),
                                 s["power_from_export_W"])
            sources.append(s)
            rows.append(row)
        for m in p.markers:
            row = row_of.pop(m["layer"])
            row["power"] = power((p.part, f"marker {m['export_layer']}"), f"{p.part} marker {m['export_layer']}",
                                 m["power_from_export_W"])
            rows.append(row)
            markers.append(m["layer"])
        parts[p.part] = p.info
        report["notes"] += p.notes
    report["gone"] = sorted(str(key[1]) for key in before)
    technologies = {info.get("technology") for info in parts.values()} - {None}
    merged = {"note": "A thermal map of an assembly of dies, merged by gds2palace.util_thermal_map.merge_exports from "
                      "the thermal export of each die. part = the die; its entry in 'parts' gives its layer names in "
                      "the combined stackup and where it came from. power_from_export_W = the power the die's export "
                      "had at the last save: an assembly power stays as long as that one doesn't change.",
              "format": MAP_FORMAT, "gds": gds, "cellname": cellname,
              "technology": technologies.pop() if len(technologies) == 1 else None,
              "user_markers": sorted(markers), "parts": parts, "sources": sources}
    return merged, rows, report


PLACEHOLDER_TEMP = 300.0    # K, the boundary that the KLayout plug-in also writes when there is none yet


def assembly_tsimcfg(previous, gds_file, stackup_file, cellname, purposes, rows, outline_layer=None):
    """The setupThermal file of an assembly (a dict to write as JSON): previous (the earlier file, or None) keeps
    its settings and its boundaries; the input files, the cell, the purposes and the heat source rows are new.
    Without any boundary, a placeholder on outline_layer: constant temperature with no target layer, which the user
    chooses in setupThermal."""
    data = previous if isinstance(previous, dict) and previous.get("application") == "setupThermal" else None
    if data is None:
        data = {"application": "setupThermal", "data_format": "1.0", "saved_values": {"unit": 1e-06}}
    data.setdefault("saved_values", {}).update({
        "GdsFile": gds_file.replace("\\", "/"), "SubstrateFile": stackup_file.replace("\\", "/"),
        "cellname": cellname, "purpose": sorted(set(purposes))})
    sources = {r["source_layernum"] for r in rows}
    boundaries = [r for r in data.get("thermal") or [] if "SOURCE" not in str(r.get("type", "")).upper()
                  and r.get("source_layernum") not in sources]
    if not boundaries and outline_layer is not None:
        boundaries = [{"source_layernum": outline_layer, "target_layername": "", "type": "constanttemp",
                       "temp": PLACEHOLDER_TEMP}]
    data["thermal"] = list(rows) + boundaries
    return data


def with_part(powers, part):
    """The powers [(name, W, line)] of a die's powers file with the part id in front of each name, for the map of an
    assembly (U2.Q1)."""
    return [(f"{part}.{name}", power, line) for name, power, line in powers]


def main(argv):
    part = None
    if "--part" in argv:
        i = argv.index("--part")
        if i + 1 >= len(argv):
            print("--part needs the part id, e.g. --part U2")
            return 2
        part = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    if len(argv) != 3:
        print("Writes the powers of a circuit simulation into the heat sources of a setupThermal file:\n"
              "    python -m gds2palace.util_thermal_map <name>_thermalmap.json powers.csv <name>.tsimcfg [--part U2]\n"
              "--part: the powers file is a die's, the map an assembly's: the names get the part id in front")
        return 2
    map_path, powers_path, tsimcfg_path = argv
    try:
        thermal_map = read_thermal_map(map_path)
    except ValueError as e:
        print(e)
        return 1
    powers, problems = read_powers(powers_path)
    if part:
        powers = with_part(powers, part)
    for problem in problems:
        print(problem)
    layer_power, report = apply_powers(thermal_map, powers)
    for line in describe_report(report, len(thermal_map["sources"])):
        print(line)
    print(f"{apply_to_tsimcfg(tsimcfg_path, layer_power)} heat source(s) set in {tsimcfg_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
