########################################################################
#
# Copyright 2025-2026 Volker Muehlhaus and IHP PDK Authors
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

# -*- coding: utf-8 -*-
"""settings['conductor_model'] = 'hybrid' (Palace EM models).

Thick conductors are hollow, as with 'surface', but their faces get an impedance that depends on the local width of the
metal. It includes what a flat metal formula misses: the side walls, and the current crowding at the edges.

Three kinds of layers are meshed inside instead, because the impedance of a single trace is wrong for them:
  - layers that are thin against the skin depth, where the two faces of the metal act together (thin_layers())
  - thick layers with a plane, or a wide trace, close to other metal: its current is on one face (plane_layers())
  - layers thicker than the table covers, MAX_SKIN_DEPTHS skin depths at the highest frequency (thick_layers())

The impedance comes from a table over width / thickness, in units that make it valid for every non-magnetic metal and
thickness: surface_data/surface_impedance.json, made by more_examples/conductor_models/lines/make_impedance_table.py.
Palace needs version 0.18 or newer for it (boundary RationalImpedance).
"""

__version__ = "0.3.0"

import json
import math
import os

import numpy as np
import shapely
from shapely.geometry import MultiPolygon, Polygon
from shapely.ops import unary_union

from .util_stackup_reader import PEC_MATERIAL_NAME

MU0 = 4e-7 * math.pi
THIN_SKIN_DEPTHS = 2.5      # layers up to this many skin depths thick (at the highest frequency) are meshed inside
MAX_SKIN_DEPTHS = 100       # the table ends here: thicker layers are meshed inside with skin layers
WIDTH_STEP = 1.15           # widths within this factor share one impedance
MIN_SQUARES = 0.5           # a width class needs this much metal, in squares (length / width); less goes to the next class

PLANE_RATIO = 3.0           # metal this many times wider than its distance to other metal above or below: a plane
ALONG = 5.0                 # ... if they run along each other for this many widths (less: only a crossing)
NEAR_PLANE_RATIO = 2.0      # from this ratio up to PLANE_RATIO the metal stays hollow, with a note: its loss is less accurate
BESIDE_RATIO = 3.0          # a trace with metal this many times wider beside it on the same layer, closer than its own
                            # width and along ALONG widths, gets a note: its current is pulled to that side

_table = None


def skin_depth (sigma, f):
    """skin depth in m"""
    return 1 / math.sqrt(math.pi * f * MU0 * sigma)


def thin_layers (metals_list, materials_list, fmax, unit):
    """names of the conductor layers that are meshed inside: thin against the skin depth at fmax"""
    names = set()
    for metal in metals_list.metals:
        if not metal.is_metal or metal.thickness <= 0:
            continue
        material = materials_list.get_by_name(metal.material)
        if material is None or not 0 < material.sigma <= 1e8:       # ideal conductor, or a stand-in for one
            continue
        if metal.thickness * unit < THIN_SKIN_DEPTHS * skin_depth(material.sigma, fmax):
            names.add(metal.name)
    return names


def thick_layers (metals_list, materials_list, fmax, unit):
    """{layer name: thickness in skin depths at fmax} of the conductor layers that are thicker than the table covers.
    Above MAX_SKIN_DEPTHS the impedance leaves the values of thick metal (more than 10 % from 160 skin depths)."""
    found = {}
    for metal in metals_list.metals:
        if not metal.is_metal or metal.thickness <= 0:
            continue
        material = materials_list.get_by_name(metal.material)
        if material is None or not 0 < material.sigma <= 1e8:       # ideal conductor, or a stand-in for one
            continue
        depths = metal.thickness * unit / skin_depth(material.sigma, fmax)
        if depths > MAX_SKIN_DEPTHS:
            found[metal.name] = depths
    return found


def impedance (width, thickness, sigma, unit, fmax):
    """Surface impedance on all faces of a hollow trace as N(s)/D(s), s = j w, in SI units, highest power first.

    Args:
        width, thickness (float): in drawing units
        sigma (float): conductivity in S/m
        unit (float): drawing unit in m
        fmax (float): highest frequency in Hz
    """
    global _table
    if _table is None:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'surface_data', 'surface_impedance.json')) as f:
            _table = json.load(f)
    ratios = np.log(_table['width_to_thickness'])
    coefficients = np.array(_table['coefficients'])
    if width < _table['width_to_thickness'][0] * thickness:
        # narrower than the table goes: a trace on its own, turned by 90 degrees, is the same trace, and all its faces
        # have the same impedance. So width and thickness can change places, which is inside the table
        width, thickness = thickness, width
    x = np.clip(math.log(width / thickness), ratios[0], ratios[-1])
    k = min(max(int(np.searchsorted(ratios, x)) - 1, 0), len(ratios) - 2)
    share = (x - ratios[k]) / (ratios[k + 1] - ratios[k])
    c = (1 - share) * coefficients[k] + share * coefficients[k + 1]     # all >= 0: passive
    t = thickness * unit
    scale, tau = 1 / (sigma * t), MU0 * sigma * t ** 2                   # p = s tau
    poles = np.array(_table['poles'])
    n = len(poles)
    # Zs = scale (R0 + L0 p + sum (Rk p + Gk pk) / (p + pk)). Poles far above the highest frequency are a constant
    # and an inductance there: they would only raise the degree of the polynomials
    terms = list(zip(poles, c[2:2 + n], c[2 + n:]))
    high = 300 * 2 * math.pi * fmax * tau
    r0 = c[0] + sum(g for pole, r, g in terms if pole > high)
    l0 = c[1] + sum(r / pole for pole, r, g in terms if pole > high)
    N, D = np.array([l0 * tau, r0]), np.array([1.0])
    for pole, r, g in terms:
        if pole > high or r + g < 1e-9 * c.max():
            continue
        d = np.array([tau / pole, 1.0])
        N = np.polyadd(np.polymul(N, d), np.polymul(np.array([r * tau / pole, g]), D))
        D = np.polymul(D, d)
    return scale * np.trim_zeros(N, 'f'), D


def _opening (shape, width):
    """the part of the shape in which a square of this width still fits"""
    r = width / 2
    with np.errstate(divide='ignore', invalid='ignore'):        # shapely warns for some shapes; the result is valid
        return shape.buffer(-r, join_style='mitre', mitre_limit=2).buffer(r, join_style='mitre', mitre_limit=2).intersection(shape)


def width_regions (polygon):
    """Split a polygon by its local width: list of (width, shape), together the whole polygon but small rests.

    What makes a width a class of its own is the length of the metal in widths (its squares), not its share of the
    polygon: a long narrow trace keeps its width next to a large pad or ground plane that it is connected to."""
    # largest width that can fit: no more than the short side of the smallest rectangle around it
    corners = np.array(polygon.minimum_rotated_rectangle.exterior.coords)
    longest = min(np.linalg.norm(np.diff(corners[:3], axis=0), axis=1))

    def gone (shape, width):
        """area of the parts in which a square of this width doesn't fit"""
        return shape.area - _opening(shape, width).area

    # start below the narrowest place: where nothing is gone yet, however small. A trace can be very narrow against
    # the size of the metal it is connected to
    low = 0.02 * longest
    while low > 1e-6 * longest and gone(polygon, low) > 1e-9 * polygon.area:
        low /= 4
    regions, rest = [], polygon
    while low < longest and rest.area > 0:
        # Go up in coarse steps to the next width with enough metal for a class. Less stays in the rest and adds up
        # (along a taper, every step has little). A part that is gone as a whole always has enough: a circle of this
        # width has 0.79 squares
        enough = MIN_SQUARES * low ** 2
        high = min(low * 1.5, longest * 1.001)
        full = rest.area
        if gone(rest, high) < enough:
            low = high
            continue
        a, b = low, high                                # the narrowest such width: bisection
        while b / a > 1.01:
            m = math.sqrt(a * b)
            if gone(rest, m) < enough:
                a = m
            else:
                b = m
        limit = a * WIDTH_STEP
        wider = _opening(rest, limit)
        region = rest.difference(wider)
        # the width of this class: where half of it is gone
        c, d = a, limit
        while d / c > 1.005:
            m = (c + d) / 2
            if full - _opening(rest, m).area < region.area / 2:
                c = m
            else:
                d = m
        regions.append(((c + d) / 2, region))
        rest, low = wider, limit
    if not regions:
        regions.append((longest, polygon))
    return regions


def _pieces (shape):
    return [p for p in getattr(shape, 'geoms', [shape]) if p.geom_type == 'Polygon' and p.area > 0]


def _layer_shape (allpolygons, layernum):
    """all metal on one layer as one shape"""
    shapes = []
    for poly in allpolygons.polygons:
        if str(poly.layernum) == str(layernum):
            p = Polygon(list(zip(poly.pts_x, poly.pts_y)))
            shapes.append(p if p.is_valid else p.buffer(0))
    return unary_union(shapes)


def _without_small_holes (shape, width):
    """the shape with all holes narrower than this filled, but not the gaps between traces, e.g. the turns of a coil"""
    return unary_union([Polygon(p.exterior, [h for h in p.interiors
                                             if not Polygon(h).buffer(-width / 2, join_style='mitre').is_empty])
                        for p in _pieces(shape)])


def plane_layers (allpolygons, metals_list, names, ratio=PLANE_RATIO):
    """Layers with metal that is wide against its distance to other metal above or below: a plane, or a wide trace close
    to one. There the current is on one face, and the impedance of a single trace is wrong.

    Args:
        names: conductor layers to look at
        ratio: width to distance from which metal counts

    Returns: {layer name: reason}
    """
    found = {}
    shapes = {m.name: _layer_shape(allpolygons, m.layernum) for m in metals_list.metals
              if m.is_metal or (m.is_sheet and m.material == PEC_MATERIAL_NAME)}
    for metal in metals_list.metals:
        if metal.name not in names or shapes[metal.name].is_empty:
            continue
        worst = ratio
        for other in metals_list.metals:
            if other.name == metal.name or shapes.get(other.name, Polygon()).is_empty:
                continue
            gap = max(other.zmin - metal.zmax, metal.zmin - other.zmax)
            if gap <= 0:
                continue
            # holes narrower than about twice the distance don't matter for the field
            own, facing = (_without_small_holes(shapes[n], 2 * gap) for n in (metal.name, other.name))
            # the wide part of this metal, and where the other metal runs along it
            wide = _opening(own, worst * gap)
            for patch in _pieces(wide.intersection(facing)):
                patch_width = max(w for w, _ in width_regions(patch))
                if patch.area < ALONG * patch_width ** 2:
                    continue
                low, high = worst * gap, worst * gap * 1000         # width of the metal at this patch: bisection
                while high / low > 1.02:
                    middle = math.sqrt(low * high)
                    if _opening(own, middle).intersection(patch).area > 0.5 * patch.area:
                        low = middle
                    else:
                        high = middle
                if low / gap > worst:
                    worst = low / gap
                    found[metal.name] = f'{low:.3g} wide, {gap:.3g} from {other.name}'
    return found


def inside_layers (allpolygons, metals_list, materials_list, names, fmax, unit):
    """Thick layers that are meshed inside with skin layers, because the impedance of a single trace doesn't fit them:
    layers with a plane (plane_layers()), and layers thicker than the table covers (thick_layers()).

    Args:
        names: conductor layers to look at

    Returns: {layer name: reason, to follow 'because'}
    """
    found = {name: f'it has a plane ({reason})' for name, reason in plane_layers(allpolygons, metals_list, names).items()}
    drawn = {str(poly.layernum) for poly in allpolygons.polygons}
    thick = thick_layers(metals_list, materials_list, fmax, unit)
    for metal in metals_list.metals:
        if metal.name in names and metal.name in thick and metal.name not in found and str(metal.layernum) in drawn:
            found[metal.name] = (f'it is {thick[metal.name]:.0f} skin depths thick at {fmax / 1e9:g} GHz '
                                 f'(the impedance table ends at {MAX_SKIN_DEPTHS:g})')
    return found


def beside_wide_metal (allpolygons, metals_list, names):
    """Traces with much wider metal close beside them on the same layer, e.g. a coplanar line with a narrow gap. Their
    current is pulled to the edge that faces this metal, which the impedance of a trace on its own doesn't know.
    The turns of a coil are not found: their neighbours are as wide as they are.

    Args:
        names: hollow conductor layers

    Returns: {layer name: (width of the trace, its distance to the wider metal)}, the closest one of each layer
    """
    found = {}
    for metal in metals_list.metals:
        if metal.name not in names:
            continue
        shape = _layer_shape(allpolygons, metal.layernum).buffer(1e-3, join_style='mitre').buffer(-1e-3, join_style='mitre')
        if shape.is_empty:
            continue
        widths, regions = layer_regions(allpolygons, metal.layernum)
        closest = 1.0
        for width in np.unique(widths):
            wide = _opening(shape, BESIDE_RATIO * width)
            if wide.is_empty:
                break                                       # no metal that wide: none for the wider traces either
            reach = wide.buffer(2 * width)
            for k in np.where(widths == width)[0]:
                beside = regions[k].intersection(reach)
                # where a trace ends in wide metal, it is also close to it: that part doesn't count
                joint = regions[k].buffer(1e-3 * width).intersection(wide)
                if not joint.is_empty:
                    beside = beside.difference(joint.buffer(2.5 * width))
                if beside.area < ALONG * width ** 2:
                    continue
                gap = min((p.distance(wide) for p in _pieces(beside) if p.area >= width ** 2), default=width)
                if gap / width < closest:
                    closest = gap / width
                    found[metal.name] = (float(width), float(gap))
    return found


def notes (allpolygons, metals_list, names):
    """What the model does not cover, for the hollow layers.

    Args:
        names: conductor layers that stay hollow (not thin, no plane)

    Returns: [(layer name, one line of text)]
    """
    result = []
    for name, reason in plane_layers(allpolygons, metals_list, names, NEAR_PLANE_RATIO).items():
        result.append((name, f'{name} has metal that is close to a plane ({reason}), but below the limit of {PLANE_RATIO:g} '
                      f"times the distance: it stays hollow, and its loss is less accurate. Compare with "
                      f"'solve_inside_skin' if this loss matters."))
    for name, (width, gap) in beside_wide_metal(allpolygons, metals_list, names).items():
        result.append((name, f'{name} has a trace {width:.3g} wide with much wider metal {gap:.3g} beside it, as in a coplanar '
                      f"line. The current is pulled to that side, and the loss of this trace comes out too low. Use "
                      f"'solve_inside_skin' if this loss matters."))
    return result


def layer_regions (allpolygons, layernum):
    """(widths, shapes) of all metal on one layer; touching polygons count as one piece of metal"""
    merged = _layer_shape(allpolygons, layernum).buffer(1e-3, join_style='mitre').buffer(-1e-3, join_style='mitre')
    widths, regions = [], []
    for piece in _pieces(merged):
        for width, region in width_regions(piece):
            widths.append(width)
            regions.append(region)
    return np.array(widths), regions


def _classes (widths):
    """common class width for each width: widths within WIDTH_STEP of the smallest one of a class share it. It is the
    mean of the narrowest and the widest one, so no member is more than half a step off, however little metal it has"""
    result, order = np.zeros(len(widths)), np.argsort(widths)
    start = 0
    while start < len(order):
        members = [k for k in order[start:] if widths[k] <= widths[order[start]] * WIDTH_STEP]
        result[members] = math.sqrt(widths[members[0]] * widths[members[-1]])
        start += len(members)
    return result


def apply (msh_file, config_file, layer_of_group, metals_list, materials_list, allpolygons, unit, fmax):
    """Give the faces of the hollow conductors their impedance: moves the triangles of the mesh to one group per layer
    and width, and replaces the Conductivity boundaries in config.json by these groups.

    Args:
        msh_file: mesh, format 2.2, ASCII
        layer_of_group (dict): {physical group of a hollow conductor: layer name}
    """
    with open(msh_file) as f:
        lines = f.read().split('\n')
    at = {name: lines.index(name) for name in ('$PhysicalNames', '$Nodes', '$Elements')}
    nodes = np.array([l.split() for l in lines[at['$Nodes'] + 2:at['$Nodes'] + 2 + int(lines[at['$Nodes'] + 1])]], dtype=float)
    xy = np.zeros((int(nodes[:, 0].max()) + 1, 2))
    xy[nodes[:, 0].astype(int)] = nodes[:, 1:3]

    with open(config_file, encoding='utf-8') as f:
        config = json.load(f)
    conductors = config['Boundaries'].get('Conductivity', [])
    # one main face on the simulation boundary: a one-sided conductor, for which Palace's own formula is right
    # (above 1e8 S/m: a stand-in for a perfect conductor)
    groups = {g for c in conductors for g in c['Attributes']
              if g in layer_of_group and not c.get('External') and c['Conductivity'] <= 1e8}

    rows, tags, centers = [], [], []                    # triangles of these groups
    first = at['$Elements'] + 2
    for k in range(first, first + int(lines[first - 1])):
        e = lines[k].split()
        if e[1] in ('2', '9') and int(e[3]) in groups:
            corner = [int(n) for n in e[3 + int(e[2]):][:3]]
            rows.append(k)
            tags.append(int(e[3]))
            centers.append(xy[corner].mean(axis=0))
    tags, centers = np.array(tags), np.array(centers)

    names = lines[at['$PhysicalNames'] + 2:at['$PhysicalNames'] + 2 + int(lines[at['$PhysicalNames'] + 1])]
    next_tag = max(int(n.split()[1]) for n in names) + 1
    new_names, boundaries = [], []
    for layer in sorted({layer_of_group[g] for g in groups}):
        metal = metals_list.getbylayername(layer)
        material = materials_list.get_by_name(metal.material)
        widths, regions = layer_regions(allpolygons, metal.layernum)
        width_class = _classes(widths)
        own = np.where(np.isin(tags, [g for g in groups if layer_of_group[g] == layer]))[0]
        points = shapely.points(centers[own])
        # triangles on a side wall lie on the outline: they belong to the nearest region
        point, region = shapely.STRtree(regions).query_nearest(points, all_matches=False)
        nearest = np.zeros(len(own), int)
        nearest[point] = region
        for width in np.unique(width_class[nearest]):
            members = own[width_class[nearest] == width]
            for m in members:
                e = lines[rows[m]].split()
                e[3] = str(next_tag)
                lines[rows[m]] = ' '.join(e)
            N, D = impedance(width, metal.thickness, material.sigma, unit, fmax)
            boundaries.append({'Attributes': [next_tag], 'Numerator': [float(v) for v in N], 'Denominator': [float(v) for v in D]})
            new_names.append(f'2 {next_tag} "{layer}_width_{width:.3g}"')
            print(f'  {layer}: width {width:.3g}, {len(members)} triangles')
            next_tag += 1

    names = [n for n in names if not (n.split()[0] == '2' and int(n.split()[1]) in groups)] + new_names
    start = at['$PhysicalNames']
    lines[start + 1:start + 2 + int(lines[start + 1])] = [str(len(names))] + names
    with open(msh_file, 'w', newline='\n') as f:
        f.write('\n'.join(lines))

    rest = [c for c in conductors if not set(c['Attributes']) <= groups]
    config['Boundaries'].pop('Conductivity', None)
    if rest:
        config['Boundaries']['Conductivity'] = rest
    if boundaries:
        config['Boundaries']['RationalImpedance'] = boundaries
    with open(config_file, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=4)
