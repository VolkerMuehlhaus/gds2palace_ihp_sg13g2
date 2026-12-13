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

"""Device temperatures from a coarse thermal model.

A thermal model of a whole chip can't resolve each transistor's small heat source. In a coarse model each
transistor's heat source is therefore replaced by its footprint, a larger rectangle. After the solve, the device's
temperature rise is the footprint's mean rise plus a correction for the device's own spreading resistance:

    R_corr = Rth_device - R_halfspace(W, L) * (a - b * h / sqrt(W * L))

Rth_device is the device alone in a fine model. R_halfspace is the exact spreading resistance of a uniformly heated
W x L rectangle on a half-space; the factor in brackets is the mesh factor, fitted to the mesher. h is the mesh size
at the footprint. R_corr holds at small power and at the reference temperature. At real power and on a warm chip,
power * R_corr is scaled by a Kirchhoff transform from the footprint's temperature, with k(T)^share of the
substrate (kirchhoff_rise, device_rise).

The code is generic. All values of a technology come from its device data file, thermal_data/<technology>.json in
this package (read_device_data); a technology or device without data has no coarse model. The method and the data
come from the study thermal_simulation_IHP; the file format is described in
doc/file_formats/thermal_model_files.md, section 5.
"""

import copy
import json
import math
import os

import numpy as np

from . import util_thermal_map

DATA_FORMAT = 1
MODELS = ("halfspace_footprint",)


# --- the method ------------------------------------------------------------------------------------------------


def _rect_pair_integral(a, b):
    """Integral over rectangle a and over rectangle b (x1, y1, x2, y2 in um) of 1 / |r - r'|, in um^3 (exact)."""

    def g(x, y):         # d^4 g / dx^2 dy^2 = 1 / sqrt(x^2 + y^2)
        x, y = abs(x), abs(y)
        r = math.hypot(x, y)
        if r == 0.0:
            return 0.0
        return (0.5 * x * x * y * math.asinh(y / x) if x else 0.0) + \
               (0.5 * x * y * y * math.asinh(x / y) if y else 0.0) - r ** 3 / 6

    xs = ((a[2] - b[0], 1), (a[0] - b[2], 1), (a[0] - b[0], -1), (a[2] - b[2], -1))
    ys = ((a[3] - b[1], 1), (a[1] - b[3], 1), (a[1] - b[1], -1), (a[3] - b[3], -1))
    return sum(sx * sy * g(dx, dy) for dx, sx in xs for dy, sy in ys)


def halfspace_rth(rects, k):
    """Rth in K/W from the mean temperature of rectangles (x1, y1, x2, y2) in um, heated with one uniform heat flux,
    on the surface of a half-space of conductivity k in W/(m K) with an adiabatic top: <1/|r - r'|> / (2 pi k),
    exact. One rectangle W x L gives psi(L/W) / (k sqrt(W L)), psi = 0.4732 for a square (Yovanovich's spreading
    resistance of a rectangle with uniform flux)."""
    area = sum((r[2] - r[0]) * (r[3] - r[1]) for r in rects)
    total = sum(_rect_pair_integral(a, b) for a in rects for b in rects)
    return total / area ** 2 / (2 * math.pi * k * 1e-6)


def footprint_rth(w, l, h, k, mesh_factor):
    """Rth in K/W of a W x L um footprint alone in a coarse model with mesh size h um at the footprint (its mean
    temperature), at the reference temperature and small power: the half-space value times the mesh factor
    (a, b): a - b * h / sqrt(W L)."""
    a, b = mesh_factor
    return halfspace_rth([(0.0, 0.0, w, l)], k) * (a - b * h / (w * l) ** 0.5)


def r_corr(rth_device, w, l, h, k, mesh_factor):
    """R_corr in K/W at the reference temperature and small power: rth_device (the device's own Rth, fine model)
    minus footprint_rth. Add power * R_corr to the footprint's mean rise; at real power or on a warm chip, use
    device_rise."""
    return rth_device - footprint_rth(w, l, h, k, mesh_factor)


def stackup_table(stackup, name):
    """(temperatures in K, values) of the table name in the <Tables> of a stackup XML, e.g. Si_vs_T_IHP."""
    import xml.etree.ElementTree as ET
    for table in ET.parse(stackup).getroot().iter("Table"):
        if table.get("Name") == name:
            points = sorted((float(p.get("Temperature")), float(p.get("Value"))) for p in table.iter("Point"))
            return [p[0] for p in points], [p[1] for p in points]
    raise ValueError(f"{stackup}: no table {name}")


def table_value(table, t):
    """The table (temperatures, values) at t, linear between its points and constant outside them."""
    return float(np.interp(t, table[0], table[1]))


def kirchhoff_rise(rise_ref, t_base, table, t_ref, share=1.0):
    """Temperature rise in K above t_base of a heat source in a material whose conductivity follows table
    (temperatures, values; stackup_table), from the rise rise_ref that the same power gives at small power with
    the surroundings at t_ref (Kirchhoff transform): the rise d with
        integral of k(T) from t_base to t_base + d  =  k(t_ref) * rise_ref.
    Exact if all the heat flows through that material from a surface at t_base. share < 1 uses k(T)^share instead
    of k(T): for a device whose heat also flows through materials of constant conductivity (contacts, metal,
    oxide), so that its Rth follows the substrate less than in full."""
    target = table_value(table, t_ref) ** share * rise_ref

    def integral(d):
        t = np.linspace(t_base, t_base + d, 400)
        k = np.interp(t, table[0], table[1]) ** share
        return float(np.sum((k[1:] + k[:-1]) * np.diff(t)) / 2)

    lo, hi = 0.0, max(rise_ref, 1e-12)
    while integral(hi) < target:
        hi *= 2
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if integral(mid) < target else (lo, mid)
    return (lo + hi) / 2


def device_rise(rise_footprint, t_footprint, power, r_corr_ref, table, t_ref, share):
    """Temperature rise in K of a device, from a coarse model solved at the real power and backside temperature
    with the substrate's k(T): rise_footprint, the mean rise of its footprint in K, plus kirchhoff_rise of
    power (W) * r_corr_ref (K/W, r_corr) from the footprint's temperature t_footprint (K)."""
    return rise_footprint + kirchhoff_rise(power * r_corr_ref, t_footprint, table, t_ref, share)


# --- the device data -------------------------------------------------------------------------------------------


def data_dir():
    """The folder of the device data files in this package."""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "thermal_data")


def read_device_data(technology, folder=None):
    """The device data of a technology (the thermal map's 'technology'), or None if there is none. Raises
    ValueError if the file exists but can't be used."""
    if not technology or os.path.basename(technology) != technology:
        return None
    path = os.path.join(folder or data_dir(), technology + ".json")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise ValueError(f"{path} is not readable device data: {e}")
    if not isinstance(data, dict) or not isinstance(data.get("devices"), dict):
        raise ValueError(f"{path} is not device data (no 'devices')")
    if data.get("format", DATA_FORMAT) > DATA_FORMAT:
        raise ValueError(f"{path} has format {data.get('format')}; this gds2palace reads up to {DATA_FORMAT}")
    return data


def parse_length_um(text):
    """A length from a pcell parameter ('0.9u', '0.9e-6', or a number in m) in um, or None."""
    value = util_thermal_map.parse_number(str(text))
    return None if value is None else value * 1e6


def _inside(value, bounds):
    return bounds[0] - 1e-9 <= value <= bounds[1] + 1e-9


def _power_law(rth, params, kind):
    """(Rth in K/W, None) of a power_law rule for the device parameters params, or (None, reason)."""
    name = rth["variable"]
    text = params.get(name)
    value = util_thermal_map.parse_number(str(text)) if text is not None else None
    if value is None:
        return None, f"no parameter {name}"
    if not _inside(value, rth["range"]):
        return None, f"{name} = {value:g} outside the data's range {rth['range'][0]:g} to {rth['range'][1]:g}"
    if "by" not in rth:
        law = rth[kind]
        return law["a"] * value ** law["p"], None

    length = parse_length_um(params[rth["by"]]) if params.get(rth["by"]) is not None else None
    if length is None:
        return None, f"no parameter {rth['by']}"
    low, high = rth["by_range_um"]
    if not _inside(length, (low, high)):
        return None, f"{rth['by']} = {length:g} um outside the data's range {low:g} to {high:g} um"
    laws = sorted(rth["laws"], key=lambda law: law["le_um"])
    lengths = [law["le_um"] for law in laws]
    i = int(np.searchsorted(lengths, length))
    if i < len(laws) and abs(lengths[i] - length) < 1e-9:
        law = laws[i][kind]
        return law["a"] * value ** law["p"], None
    i = min(max(i, 1), len(laws) - 1)
    first, second = laws[i - 1], laws[i]
    x = (math.log(length) - math.log(first["le_um"])) / (math.log(second["le_um"]) - math.log(first["le_um"]))
    log_a = (1 - x) * math.log(first[kind]["a"]) + x * math.log(second[kind]["a"])
    p = (1 - x) * first[kind]["p"] + x * second[kind]["p"]
    return math.exp(log_a) * value ** p, None


def device_rth(data, pcell, params, kind="mean"):
    """(Rth_device in K/W, None) of a device from the device data, kind 'mean' or 'peak', or (None, reason) when
    the data has no value for it. params: the device's parameters from the thermal map (strings with units)."""
    entry = data["devices"].get(pcell)
    if entry is None:
        return None, f"no device data for {pcell}"
    if entry.get("model") not in MODELS:
        return None, f"{pcell}: correction model {entry.get('model')} is not known to this gds2palace"
    rth = entry["rth"]
    if rth.get("rule") != "power_law":
        return None, f"{pcell}: rule {rth.get('rule')} is not known to this gds2palace"
    return _power_law(rth, params or {}, kind)


def device_temperature_rise(data, pcell, params, footprint_um, h_um, power, rise_footprint, t_footprint, table):
    """The temperature rise in K of a device over the reference of its footprint's rise, from a coarse model:
    {'mean': ..., 'peak': ..., 'R_corr_mean': ..., 'R_corr_peak': ...} (R_corr in K/W at the reference), or
    (None, reason) when it can't be corrected.
    footprint_um: (x1, y1, x2, y2); h_um: the mesh size at the footprint; power in W; rise_footprint: the
    footprint's mean rise in K; t_footprint: its mean temperature in K; table: the substrate's k(T) of the model's
    stackup (stackup_table), the table that data['fitted_with']['substrate_table'] names."""
    mesh = data["mesh_factor"]
    if h_um > mesh["max_h_um"] + 1e-9:
        return None, f"mesh size {h_um:g} um at the footprint is above the data's limit of {mesh['max_h_um']:g} um"
    w = footprint_um[2] - footprint_um[0]
    l = footprint_um[3] - footprint_um[1]
    if w <= 0 or l <= 0:
        return None, "empty footprint"
    k = data["fitted_with"]["k_substrate_W_per_mK"]
    t_ref = data["reference"]["temperature_K"]
    share = data["devices"][pcell]["substrate_share"] if pcell in data["devices"] else None
    result = {}
    for kind in ("mean", "peak"):
        rth, reason = device_rth(data, pcell, params, kind)
        if rth is None:
            return None, reason
        corr = r_corr(rth, w, l, h_um, k, (mesh["a"], mesh["b"]))
        result[kind] = device_rise(rise_footprint, t_footprint, power, corr, table, t_ref, share)
        result["R_corr_" + kind] = corr
    return result, None


# --- detailed sources in a coarse model: their mesh size ------------------------------------------------------

def heat_shape_widths(gds_path, layers, cellname=None):
    """{layer: the narrowest side of the heat shapes on that GDS layer (datatype 0), in um} of a thermal export's
    GDS file: the shorter side of each shape's bounding box, the smallest over the layer's shapes. Layers without
    shapes are left out. cellname: the cell to read, else the largest top-level cell."""
    import gdstk
    lib = gdstk.read_gds(gds_path, unit=1e-6)
    cells = [c for c in lib.cells if c.name == cellname] if cellname else []
    if not cells:
        def size(c):
            box = c.bounding_box()
            return 0 if box is None else (box[1][0] - box[0][0]) * (box[1][1] - box[0][1])
        cells = sorted(lib.top_level(), key=size, reverse=True)
    if not cells:
        return {}
    widths = {}
    for layer in layers:
        for polygon in cells[0].get_polygons(layer=layer, datatype=0):
            (x1, y1), (x2, y2) = polygon.bounding_box()
            side = min(x2 - x1, y2 - y1)
            if side > 0:
                widths[layer] = min(widths.get(layer, side), side)
    return widths


def detailed_mesh_sizes(data, tmap, widths):
    """{layer: mesh size in um} for the heat sources of the thermal map that stay detailed in a coarse model and
    have a mesh rule in the device data ('detailed_mesh', e.g. resistors): the narrowest side of the heat shape
    (widths, from heat_shape_widths) times the rule's width_fraction, to 3 significant digits. A detailed source
    needs a mesh finer than its own width; the rule's source names the study that measured how much finer."""
    rule = (data or {}).get("detailed_mesh")
    if not isinstance(rule, dict):
        return {}
    sizes = {}
    for source in tmap.get("sources", []):
        if isinstance(source.get("footprint"), dict) or source.get("pcell") not in rule.get("pcells", ()):
            continue
        width = widths.get(source.get("layer"))
        if width:
            sizes[source["layer"]] = float(f"{width * rule['width_fraction']:.3g}")
    return sizes


# --- the model: which heat sources are coarse ------------------------------------------------------------------

SOURCES_FORMAT = 1
SOURCES_FILE = "thermal_sources.json"
SOURCES_DAT = "thermal_sources.dat"
MODES = ("detailed", "coarse")

# decision 12 of the plan: printed with every coarse result, without figures
WIRING_NOTE = ("Metal connected to a transistor (contacts, wiring above it) is not part of the correction: where it "
               "carries heat away, the device temperature is on the hot side. See 'Coarse device models' in the "
               "thermal guide.")
DETAILED_IN_COARSE_NOTE = ("Heat sources that stay detailed in a coarse model: their temperature depends on the mesh "
                           "size at the source.")


OLD_EMITTER_CONTACT_LAYER = "EMITTER_CONTACT"


class ThermalDeviceError(ValueError):
    """A coarse model can't be built as asked: the message says why."""


# --- assemblies of dies: a source's part (thermal map format 2, util_thermal_map.merge_exports) -------------------

def _part(thermal_map, source):
    """The entry in the merged map's 'parts' of the die a source belongs to; {} for a map of a single layout."""
    return ((thermal_map or {}).get("parts") or {}).get((source or {}).get("part")) or {}


def source_technology(thermal_map, source):
    """The technology of a source: its die's, in a merged map, else the map's."""
    return _part(thermal_map, source).get("technology") or (thermal_map or {}).get("technology")


def source_layer_name(thermal_map, source, name):
    """The name in the model's stackup of the stackup layer that the device data call name, for this source: in a
    merged map the die's own layer (Cont_2 for the second die), or None if the die's stackup has no such layer (never
    another die's layer of that name); else name."""
    part = _part(thermal_map, source)
    if not part:
        return name
    return (part.get("layer_names") or {}).get(name)


def source_table_name(thermal_map, source, name):
    """The name in the model's stackup of the thermal table that the device data call name, for this source, or
    None if the die's stackup has no such table. A die without 'table_names' kept the names of its tables."""
    part = _part(thermal_map, source)
    if "table_names" not in part:
        return name
    return part["table_names"].get(name)


def map_path(settings, allpolygons):
    """The thermal map of a model: settings['thermal_map'], or <gds stem>_thermalmap.json next to the GDS file that
    read_gds read (None if read_gds didn't record it)."""
    if settings.get("thermal_map"):
        return settings["thermal_map"]
    source = getattr(allpolygons, "gds_source", None)
    if not source or not source.get("filename"):
        return None
    return os.path.splitext(str(source["filename"]))[0] + "_thermalmap.json"


def _transform_problem(allpolygons):
    source = getattr(allpolygons, "gds_source", None) or {}
    moved = [name for name in ("offset_x", "offset_y", "layernumber_offset") if source.get(name)]
    if source.get("mirror"):
        moved.insert(0, "mirror")
    if moved:
        return ("read_gds read the GDS with " + ", ".join(moved) + ": the thermal map's coordinates and layers hold "
                "only for the GDS as exported. Read it without these for a coarse model.")
    return None


def _overlap_or_touch(a, b, tol=1e-6):
    return a[0] <= b[2] + tol and b[0] <= a[2] + tol and a[1] <= b[3] + tol and b[1] <= a[3] + tol


def plan_sources(settings, allpolygons, thermal_objects, metals_list, mesh_size=None, unit=1e-6):
    """Which heat sources of a thermal model are coarse, and the record of every source for thermal_sources.json.

    settings: the model's settings (device_heat_sources, thermal_map). allpolygons: from read_gds. thermal_objects:
    the model's heat sources and constant temperatures. metals_list: the stackup's layers. mesh_size(layer): the
    mesh size at that source in drawing units (unit in m), None for unknown.

    Returns a dict: mode, map_path, map (or None), footprints {layer: ((x1, y1, x2, y2), target layer)} for the
    coarse sources, sources (the records), messages (lines to print). Raises ThermalDeviceError if a coarse model
    can't be built: no map, a transformed GDS, a map of another cell, heat shapes outside their footprint,
    footprints that overlap or touch."""
    mode = settings.get("device_heat_sources", "detailed")
    if mode not in MODES:
        raise ThermalDeviceError(f"settings['device_heat_sources'] = {mode!r}: use 'detailed' or 'coarse'.")
    coarse = mode == "coarse"
    messages = []

    path = map_path(settings, allpolygons)
    thermal_map = None
    if path and os.path.isfile(path):
        try:
            thermal_map = util_thermal_map.read_thermal_map(path)
        except ValueError as e:
            if coarse:
                raise ThermalDeviceError(str(e))
            messages.append(f"Thermal map not used: {e}")
    elif coarse:
        if path is None:
            raise ThermalDeviceError("A coarse model needs the thermal map of the layout: set settings['thermal_map'] "
                                     "to the <name>_thermalmap.json of the thermal export.")
        raise ThermalDeviceError(f"A coarse model needs the thermal map of the layout, {path} doesn't exist. "
                                 "Export the layout with the KLayout EM Export plug-in's thermal export, or set "
                                 "settings['thermal_map'] to its map.")
    if thermal_map is None:
        path = None

    if coarse:
        problem = _transform_problem(allpolygons)
        if problem:
            raise ThermalDeviceError(problem)
        cell = (getattr(allpolygons, "gds_source", None) or {}).get("cellname")
        if cell and thermal_map.get("cellname") and cell != thermal_map["cellname"]:
            raise ThermalDeviceError(f"The thermal map {path} belongs to cell {thermal_map['cellname']}, the model "
                                     f"reads cell {cell}.")

    by_layer = {}
    for entry in (thermal_map or {}).get("sources", []):
        if isinstance(entry, dict) and entry.get("layer") is not None:
            by_layer[int(entry["layer"])] = entry
    shapes = {}
    for poly in allpolygons.polygons:
        shapes.setdefault(poly.layernum, []).append((poly.xmin, poly.ymin, poly.xmax, poly.ymax))

    # the layer the export drew the emitter windows on (a map without the key: EMITTER_CONTACT, a copy of Cont that
    # the SG13G2 stackups of gds2palace 0.13.2 and 0.13.3 had) must be in the stackup, else they are not read
    emitter_layers = {entry.get("emitter_contact_layer") or OLD_EMITTER_CONTACT_LAYER for entry in by_layer.values()
                      if float(entry.get("emitter_contact_um2") or 0) > 0}
    for name in sorted(emitter_layers):
        if metals_list.getbylayername(name) is None:
            messages.append(
                f"Warning: the thermal export drew the transistors' emitter windows on {name}, which this stackup "
                "doesn't have. They are not in the model, so the heat path from the emitters into the wiring is "
                "missing and these transistors come out too warm. Export the layout again with the current KLayout "
                "EM Export plug-in, or use the stackup that the export was made with.")

    footprints = {}
    records = []
    stays_detailed = []
    for obj in thermal_objects.objects:
        if obj.type != "source":
            continue
        layer = obj.source_layernum
        entry = by_layer.get(layer, {})
        method, note, rect, target = "detailed", "", None, obj.target_layername
        footprint = entry.get("footprint") if coarse else None
        if coarse:
            if not entry:
                note = "not in the thermal map"
            elif not isinstance(footprint, dict) or footprint.get("rect_um") is None:
                note = "no footprint"
            elif footprint.get("cut_by_region"):
                note = "footprint cut by the region"
            elif metals_list.getbylayername(footprint.get("target_layer")) is None:
                note = f"footprint layer {footprint.get('target_layer')} not in the stackup"
            elif layer not in shapes:
                note = "no shapes"
            else:
                rect = tuple(float(v) for v in footprint["rect_um"])
                outside = [s for s in shapes[layer] if s[0] < rect[0] - 1e-3 or s[1] < rect[1] - 1e-3
                           or s[2] > rect[2] + 1e-3 or s[3] > rect[3] + 1e-3]
                if outside:
                    raise ThermalDeviceError(
                        f"Heat source on layer {layer} ({entry.get('device')}): {len(outside)} shape(s) outside its "
                        f"footprint in the thermal map {path}. The map doesn't belong to this GDS: export again.")
                method, target = "coarse", footprint["target_layer"]
                footprints[layer] = (rect, target)
            if method == "detailed":
                stays_detailed.append(f"   layer {layer} {entry.get('device') or ''}: {note}".rstrip())
        size = mesh_size(layer) if mesh_size else None
        record = {"body": f"source_{layer}", "layer": layer, "target_layer": target, "power_W": obj.power,
                  "method": method}
        if method == "coarse":
            record["footprint_um"] = [round(rect[2] - rect[0], 6), round(rect[3] - rect[1], 6)]
            record["footprint_rect_um"] = list(rect)
            record["footprint_from"] = footprint.get("from")
        record["mesh_size_um"] = None if size is None else size * unit / 1e-6
        for key in ("device", "instance", "pcell", "params"):
            record[key] = entry.get(key)
        if entry.get("part") is not None:       # a merged map of an assembly: the die and its technology
            record["part"] = entry["part"]
            record["technology"] = source_technology(thermal_map, entry)
        if note:
            record["note"] = note
        records.append(record)

    layers = sorted(footprints)
    for i, first in enumerate(layers):
        for second in layers[i + 1:]:
            if _overlap_or_touch(footprints[first][0], footprints[second][0]):
                raise ThermalDeviceError(
                    f"The footprints of the heat sources on layers {first} ({by_layer[first].get('device')}) and "
                    f"{second} ({by_layer[second].get('device')}) overlap or touch. Use detailed heat sources for "
                    "devices this close.")

    if coarse:
        messages.append(f"Coarse device heat sources: {len(footprints)} of {len(records)} from the thermal map {path}")
        if stays_detailed:
            messages.append("Staying detailed:")
            messages.extend(stays_detailed)
    return {"mode": mode, "map_path": path, "map": thermal_map, "footprints": footprints, "sources": records,
            "messages": messages}


def polygon_layernum(layer, polygons, metals_list):
    """The layer number of a stackup layer as the polygons carry it (the stackup has it as text)."""
    for p in polygons:
        if metals_list.getbylayernumber(p.layernum) is layer:
            return p.layernum
    try:
        return int(layer.layernum)
    except (TypeError, ValueError):
        return layer.layernum


def _block_layers(names, metals_list, pcell, rename=None):
    """The stackup layers of one block of the device data, the ones present in this stackup. They must be of one
    kind (via or conductor), with the same z range and material: the block lies on the first of them. rename(name):
    the name in this stackup (a die of an assembly, source_layer_name), None for a layer it doesn't have."""
    if rename is not None:
        names = [rename(name) for name in names]
    layers = [metals_list.getbylayername(name) for name in names if name is not None]
    layers = [layer for layer in layers if layer is not None]
    if not layers:
        return []
    first = layers[0]
    for layer in layers[1:]:
        if (layer.is_via != first.is_via or layer.is_sheet or first.is_sheet or layer.material != first.material
                or abs(layer.zmin - first.zmin) > 1e-6 or abs(layer.zmax - first.zmax) > 1e-6):
            raise ThermalDeviceError(
                f"Device data of {pcell}: the block {names} joins layers of different kind, z range or material "
                f"({first.name} and {layer.name} in this stackup). A block lies on one layer: its layers must "
                "agree.")
    return layers


def device_blocks(plan, allpolygons, metals_list, data_folder=None):
    """Replace the small shapes of each coarse device by one block per layer group, as its device data say (key
    'blocks' of the device type: a list of layer groups, e.g. [["Cont", "EMITTER_CONTACT"], ["Metal1"]]). A coarse
    model then has no features much smaller than its mesh at the devices; the device data were fitted with the same
    blocks. Device types without 'blocks' and technologies without device data are left as they are.

    Per footprint and layer group, on the group's first layer:
    - via layers: the shapes that lie inside the footprint become their bounding box; its fill factor is their
      area (times their own fill factor) over the box area.
    - conductor layers: the shapes that reach into the footprint are joined; their part inside the footprint
      becomes its bounding box, with the covered fraction as fill factor; the parts outside stay, solid.
    The fill factor always applies (plan['fill_factor_layers']), also without settings['fill_factor_correction'].

    Returns (allpolygons, messages): a copy of allpolygons with the blocks (the original stays unchanged, for other
    models of the same script), and lines to print. Adds 'blocks' to the plan's source records."""
    footprints = plan.get("footprints") or {}
    if not footprints:
        return allpolygons, []
    thermal_map = plan.get("map") or {}
    records = {r["layer"]: r for r in plan.get("sources", [])}
    datas = {}          # technology -> device data or None: each die of an assembly has its own

    def data_of(record):
        technology = record.get("technology") or thermal_map.get("technology")
        if technology not in datas:
            try:
                datas[technology] = read_device_data(technology, data_folder)
            except ValueError as e:
                raise ThermalDeviceError(str(e))
        return datas[technology]

    if not any(data_of(records.get(layer, {})) for layer in footprints):
        return allpolygons, []
    from shapely.geometry import box
    from shapely.ops import unary_union
    from .util_gds_reader import gds_polygon, polygon_shape, polygons_from_shape

    def rectangle(layernum, x1, y1, x2, y2, fill_factor):
        block = gds_polygon(layernum)
        for x, y in ((x1, y1), (x2, y1), (x2, y2), (x1, y2)):
            block.add_vertex(x, y)
        block.process_pts()
        block.fill_factor = fill_factor
        block.device_block = True
        return block

    polygons = list(allpolygons.polygons)
    count = {}
    eps = 1e-6
    for layer, (rect, _target) in sorted(footprints.items()):
        record = records.get(layer, {})
        pcell = record.get("pcell")
        data = data_of(record)
        if not data:
            continue
        source = {"part": record.get("part")}
        for names in (data["devices"].get(pcell) or {}).get("blocks") or []:
            layers = _block_layers(names, metals_list, pcell,
                                   lambda name: source_layer_name(thermal_map, source, name))
            if not layers:
                continue
            ids = {id(layer_) for layer_ in layers}
            on_group = [p for p in polygons if id(metals_list.getbylayernumber(p.layernum)) in ids]
            footprint = box(*rect)
            if layers[0].is_via:
                shapes = [p for p in on_group if p.xmin >= rect[0] - eps and p.ymin >= rect[1] - eps
                          and p.xmax <= rect[2] + eps and p.ymax <= rect[3] + eps]
                if not shapes:
                    continue
                x1, y1 = min(p.xmin for p in shapes), min(p.ymin for p in shapes)
                x2, y2 = max(p.xmax for p in shapes), max(p.ymax for p in shapes)
                area = sum(polygon_shape(p).area * p.fill_factor for p in shapes)
                fill_factor = min(1.0, area / ((x2 - x1) * (y2 - y1)))
                new = [rectangle(polygon_layernum(layers[0], polygons, metals_list), x1, y1, x2, y2, fill_factor)]
            else:
                shapes = [p for p in on_group if p.xmax > rect[0] + eps and p.xmin < rect[2] - eps
                          and p.ymax > rect[1] + eps and p.ymin < rect[3] - eps]
                joined = unary_union([polygon_shape(p) for p in shapes]) if shapes else None
                inner = joined.intersection(footprint) if joined is not None else None
                if inner is None or inner.area <= eps:
                    continue
                x1, y1, x2, y2 = inner.bounds
                fill_factor = min(1.0, inner.area / ((x2 - x1) * (y2 - y1)))
                layernum = polygon_layernum(layers[0], polygons, metals_list)
                new = [rectangle(layernum, x1, y1, x2, y2, fill_factor)]
                new += polygons_from_shape(joined.difference(box(x1, y1, x2, y2)), layernum)
            drop = {id(p) for p in shapes}
            polygons = [p for p in polygons if id(p) not in drop] + new
            record.setdefault("blocks", {})[layers[0].name] = {
                "layers": [layer_.name for layer_ in layers], "shapes": len(shapes),
                "rect_um": [round(v, 4) for v in (x1, y1, x2, y2)], "fill_factor": round(fill_factor, 4)}
            count[layers[0].name] = count.get(layers[0].name, 0) + 1
    if not count:
        return allpolygons, []
    plan["fill_factor_layers"] = sorted(set(plan.get("fill_factor_layers", ())) | set(count))
    result = copy.copy(allpolygons)
    result.polygons = polygons
    lines = ", ".join(f"{name} of {n} device(s)" for name, n in sorted(count.items()))
    return result, [f"Coarse devices: their shapes as one block per layer: {lines}"]


def fitted_with_notes(plan, via_rectangles, data_folder=None):
    """A warning if a coarse model's via rectangles (settings['via_rectangles']) differ from those of the device data's
    fit (fitted_with.via_rectangles): the correction holds for the geometry it was fitted with."""
    if not plan.get("footprints"):
        return []
    thermal_map = plan.get("map") or {}
    records = {r.get("layer"): r for r in plan.get("sources", [])}
    technologies = sorted({records.get(layer, {}).get("technology") or thermal_map.get("technology")
                           for layer in plan["footprints"]} - {None})
    notes = []
    for technology in technologies:
        try:
            data = read_device_data(technology, data_folder)
        except ValueError:
            continue
        fitted = ((data or {}).get("fitted_with") or {}).get("via_rectangles")
        if fitted is None or bool(fitted) == bool(via_rectangles):
            continue
        notes.append(f"Warning: the device data of {technology} were fitted {'with' if fitted else 'without'} via "
                     f"rectangles, this model is {'with' if via_rectangles else 'without'} (settings['via_rectangles']). "
                     "The device temperatures' correction holds for the geometry it was fitted with.")
    return notes


def _relative(path, folder):
    if not path:
        return None
    try:
        return os.path.relpath(os.path.abspath(path), os.path.abspath(folder)).replace(os.sep, "/")
    except ValueError:      # another drive (Windows)
        return os.path.abspath(path)


def _table_points(name, materials_list):
    for material in getattr(materials_list, "materials", materials_list) or []:
        table = getattr(material, "thermaltable", None)
        if table is not None and table.name == name:
            return [list(p) for p in table.points]
    return None


def _substrate_table(plan, materials_list, source=None):
    """{'name', 'points'} of the substrate table that the device data names, from the model's stackup, or None.
    source: a source record of a merged map, for its die's technology and its die's name of that table (points None
    if the die's stackup has no such table)."""
    thermal_map = plan["map"] or {}
    technology = (source or {}).get("technology") or thermal_map.get("technology")
    try:
        data = read_device_data(technology)
    except ValueError:
        return None
    name = ((data or {}).get("fitted_with") or {}).get("substrate_table")
    if not name:
        return None
    own = source_table_name(thermal_map, source, name) if source else name
    if own is None:
        return {"name": name, "points": None}
    return {"name": own, "points": _table_points(own, materials_list)}


def write_sources_record(sim_path, plan, thermal_objects, stackup=None, gds=None, materials_list=None):
    """Write thermal_sources.json into the run folder sim_path: what the results command needs."""
    temps = [obj.temp for obj in thermal_objects.objects if obj.type == "constanttemp"]
    thermal_map = plan["map"] or {}
    from . import __version__
    record = {
        "format": SOURCES_FORMAT,
        "gds2palace": __version__,
        "stackup": _relative(stackup, sim_path),
        "gds": _relative(gds, sim_path),
        "thermal_map": _relative(plan["map_path"], sim_path),
        "technology": thermal_map.get("technology"),
        "device_heat_sources": plan["mode"],
        "via_rectangles": plan.get("via_rectangles", False),
        "reference_temperature_K": min(temps) if temps else None,
        "substrate_table": _substrate_table(plan, materials_list) if plan["footprints"] else None,
        "sources": plan["sources"],
    }
    if any(s.get("part") is not None for s in plan["sources"]):
        # an assembly of dies: each coarse source with the substrate table of its own die
        tables = {}
        for source in plan["sources"]:
            if source.get("method") == "coarse":
                table = _substrate_table(plan, materials_list, source)
                if table is not None:
                    source["substrate_table"] = table["name"]
                    tables[table["name"]] = table["points"]
        record["substrate_tables"] = tables
    path = os.path.join(sim_path, SOURCES_FILE)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, indent=1)
    return path


# --- the results -----------------------------------------------------------------------------------------------


def read_sources_record(run_path):
    """thermal_sources.json of a run folder. Raises ValueError if it is missing or newer than this gds2palace."""
    path = os.path.join(run_path, SOURCES_FILE)
    try:
        with open(path, encoding="utf-8") as f:
            record = json.load(f)
    except (OSError, ValueError) as e:
        raise ValueError(f"{path} is not readable: {e}. The model was built by an older gds2palace, or not built.")
    if record.get("format", SOURCES_FORMAT) > SOURCES_FORMAT:
        raise ValueError(f"{path} has format {record.get('format')}; this gds2palace reads up to {SOURCES_FORMAT}")
    return record


def read_source_temperatures(run_path):
    """{layer: (T_mean_K, T_max_K)} from thermal_sources.dat and its .names in the run folder (Elmer's SaveScalars:
    body int mean and body max per source body, over all MPI partitions). Raises ValueError if there is none."""
    dat = os.path.join(run_path, SOURCES_DAT)
    try:
        with open(dat + ".names", encoding="utf-8", errors="replace") as f:
            names = f.read().splitlines()
        with open(dat, encoding="utf-8", errors="replace") as f:
            rows = [line.split() for line in f if line.strip()]
    except OSError as e:
        raise ValueError(f"No temperatures per heat source in {run_path}: {e}. Was the model solved?")
    if not rows:
        raise ValueError(f"{dat} is empty")
    values = [float(v) for v in rows[-1]]
    result = {}
    import re
    column = re.compile(r"^\s*(\d+):\s*body (int mean|max):.*\bmask source_(\d+)\b")
    for line in names:
        m = column.match(line)
        if m is None:
            continue
        index, kind, layer = int(m.group(1)) - 1, m.group(2), int(m.group(3))
        if index < len(values):
            mean_max = result.setdefault(layer, [None, None])
            mean_max[0 if kind == "int mean" else 1] = values[index]
    return {layer: tuple(v) for layer, v in result.items()}


# setupEM's columns first, in their order (readers that count columns keep working), then the device columns
COLUMNS = ["instance", "device", "pcell", "layer", "power_W", "T_mean_K", "T_max_K", "dT_mean_K", "dT_max_K",
           "method", "T_device_mean_K", "T_device_max_K", "dT_device_mean_K", "dT_device_max_K",
           "R_corr_mean_K_per_W", "R_corr_max_K_per_W", "note"]


def _note_for(reason):
    if reason.startswith("no device data") or "not known to this gds2palace" in reason or reason.startswith("no parameter"):
        return "no device data"
    return "outside the data range"


def device_temperatures(run_path, data_folder=None):
    """(rows, messages) per heat source of the solved thermal model in run_path: a dict per row with the keys of
    COLUMNS (None where there is no value), and the lines that say what to keep in mind. Raises ValueError if the
    run folder has no thermal_sources.json or no thermal_sources.dat."""
    record = read_sources_record(run_path)
    temperatures = read_source_temperatures(run_path)
    t_ref = record.get("reference_temperature_K")
    sources = record.get("sources", [])
    coarse_model = record.get("device_heat_sources") == "coarse"
    has_coarse = any(s.get("method") == "coarse" for s in sources)

    messages = []
    datas, tables = {}, {}

    def data_and_table(source):
        """(device data, substrate k(T) table) of a coarse source, or (None, None) with a message, once per
        technology and table. In an assembly of dies, each die has its own technology and table."""
        technology = source.get("technology") or record.get("technology")
        if technology not in datas:
            data = None
            try:
                data = read_device_data(technology, data_folder)
            except ValueError as e:
                messages.append(str(e))
            if data is None:
                messages.append(f"No device data for technology {technology}: coarse devices get no device "
                                "temperature.")
            datas[technology] = data
        data = datas[technology]
        if data is None:
            return None, None
        if "substrate_table" in source:
            name, points = source["substrate_table"], (record.get("substrate_tables") or {}).get(source["substrate_table"])
        else:
            substrate = record.get("substrate_table") or {}
            name, points = substrate.get("name"), substrate.get("points")
        if name not in tables:
            if not points:
                messages.append(f"The model's stackup has no table {name}: coarse devices get no device "
                                "temperature.")
                tables[name] = None
            else:
                points = sorted(points)
                tables[name] = ([p[0] for p in points], [p[1] for p in points])
        if tables[name] is None:
            return None, None
        return data, tables[name]

    reasons = []
    rows = []
    for source in sorted(sources, key=lambda s: (str(s.get("instance") or ""), str(s.get("device") or ""),
                                                 s["layer"])):
        layer = source["layer"]
        t_mean, t_max = temperatures.get(layer, (None, None))
        power = source.get("power_W")
        row = {key: None for key in COLUMNS}
        row.update({"instance": source.get("instance") or "", "device": source.get("device") or "",
                    "pcell": source.get("pcell") or "", "layer": layer, "power_W": power,
                    "method": source.get("method", "detailed"), "T_mean_K": t_mean, "T_max_K": t_max, "note": ""})
        if t_ref is not None:
            row["dT_mean_K"] = None if t_mean is None else t_mean - t_ref
            row["dT_max_K"] = None if t_max is None else t_max - t_ref
        notes = []
        unheated = not power
        if unheated:
            notes.append("unheated")
            row["T_max_K"] = row["dT_max_K"] = None
        if row["method"] == "detailed":
            row["T_device_mean_K"] = t_mean
            row["T_device_max_K"] = None if unheated else t_max
            if coarse_model:
                notes.append("detailed source in a coarse model")
        elif t_mean is not None:
            if source.get("footprint_from") == "bbox":
                notes.append("footprint from bounding box")
            result, reason = (None, None)
            data, table = data_and_table(source)
            if data is None:
                reason = "no device data"
            elif t_ref is None:
                reason = "no constant temperature in the model"
            elif source.get("mesh_size_um") is None:
                reason = "mesh size at the footprint unknown"
            else:
                w, l = source["footprint_um"]
                result, reason = device_temperature_rise(
                    data, source.get("pcell"), source.get("params"), (0.0, 0.0, w, l), source["mesh_size_um"],
                    power or 0.0, t_mean - t_ref, t_mean, table)
            if result is None:
                notes.append(_note_for(reason))
                if reason not in ("no device data",):
                    reasons.append(f"   layer {layer} {row['instance'] or row['device']}: {reason}")
            else:
                row["T_device_mean_K"] = t_ref + result["mean"]
                row["R_corr_mean_K_per_W"] = result["R_corr_mean"]
                if not unheated:
                    row["T_device_max_K"] = t_ref + result["peak"]
                    row["R_corr_max_K_per_W"] = result["R_corr_peak"]
        if t_ref is not None:
            for kind in ("mean", "max"):
                value = row[f"T_device_{kind}_K"]
                row[f"dT_device_{kind}_K"] = None if value is None else value - t_ref
        row["note"] = "; ".join(dict.fromkeys(notes))
        rows.append(row)

    missing = [str(r["layer"]) for r in rows if r["T_mean_K"] is None]
    if missing:
        messages.append("No temperature in thermal_sources.dat for the heat source(s) on layer(s) " + ", ".join(missing))
    notes = {note for row in rows for note in row["note"].split("; ") if note}
    if "no device data" in notes and any(d is not None for d in datas.values()):
        messages.append("Coarse devices without device data (note 'no device data'): no device temperature; "
                        "their footprint temperature is too cool to stand for the device.")
    if reasons:
        messages.append("No device temperature for:")
        messages.extend(reasons)
    if "footprint from bounding box" in notes:
        messages.append("Footprints from a bounding box (note 'footprint from bounding box'): the device data were "
                        "fitted to footprints of the drawn device shape.")
    if "detailed source in a coarse model" in notes:
        messages.append(DETAILED_IN_COARSE_NOTE)
    if has_coarse:
        messages.append(WIRING_NOTE)
    return rows, messages, t_ref


def write_temperatures_csv(path, rows, messages, t_ref):
    """Write the rows of device_temperatures as CSV, after comment lines: what the columns mean, the messages."""
    import csv
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.write("# Temperature per heat source from the Elmer thermal result. T_mean: volume-weighted average over "
                "the heat source, T_max: its hottest mesh node.\n")
        if t_ref is not None:
            f.write(f"# dT: relative to {t_ref:g} K, the lowest constant temperature of the model (for a circuit "
                    "simulator's temperature rise per instance, e.g. trise / dtemp).\n")
        else:
            f.write("# dT: none, the model has no constant temperature.\n")
        f.write("# T_device: the device's temperature. method coarse: its footprint's plus the device correction "
                "R_corr (K/W at the reference conditions of the device data); detailed: the heat source's own.\n")
        for line in messages:
            f.write("# " + line + "\n")
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        for row in rows:
            writer.writerow(["" if row[k] is None else f"{row[k]:.6g}" if isinstance(row[k], float) else row[k]
                             for k in COLUMNS])


def _model_name(run_path):
    name = os.path.basename(os.path.normpath(os.path.abspath(run_path)))
    return name[:-5] if name.endswith("_data") else name


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(
        prog="python -m gds2palace.util_thermal_devices",
        description="Temperature per heat source and per device of a solved Elmer thermal model. Writes "
                    "<model>_temperatures.csv into the run folder.")
    parser.add_argument("run_folder", help="the model's run folder, elmer_model/<model>_data")
    parser.add_argument("--csv", help="write the CSV here instead")
    args = parser.parse_args(argv)
    try:
        rows, messages, t_ref = device_temperatures(args.run_folder)
    except ValueError as e:
        print(e)
        return 1
    for row in rows:
        name = row["instance"] or row["device"] or "-"

        def kelvin(value):
            return "n/a" if value is None else f"{value:.2f} K"
        print(f"{name:<24} layer {row['layer']:<4} {row['method']:<8} T mean {kelvin(row['T_mean_K'])}  "
              f"device mean {kelvin(row['T_device_mean_K'])}  max {kelvin(row['T_device_max_K'])}"
              + (f"  ({row['note']})" if row["note"] else ""))
    for line in messages:
        print(line)
    path = args.csv or os.path.join(args.run_folder, _model_name(args.run_folder) + "_temperatures.csv")
    write_temperatures_csv(path, rows, messages, t_ref)
    print(f"Written: {path}")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
