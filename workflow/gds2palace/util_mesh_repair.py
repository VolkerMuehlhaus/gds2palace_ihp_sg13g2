# Repairs of a gmsh 3D mesh, for gds2palace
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

# Why this module exists (issue 136). Layout geometry is exactly degenerate: metal edges of several layers lie on one
# vertical plane, corners on one vertical line. gmsh's 3D Delaunay mesher deals with that in one of two ways.
#
# 1. By default it moves every surface node by a random amount before the 3D step (Mesh.RandomFactor3D, 1e-12 of the
#    model size). Exactly coplanar nodes become almost coplanar: the boundary recovery then leaves hair-thin
#    tetrahedra, which have zero volume once gmsh has put the nodes back, or it fails ("Could not recover boundary
#    mesh: error 2"). Which one happens depends on the random numbers: on Mesh.RandomSeed, on the order of the
#    polygons, and on the operating system (rand() differs). gds2palace switches this off for the first attempt
#    (util_simulation_setup.py).
# 2. Without the random move, the boundary recovery more often leaves one of its extra nodes (Steiner points) on a
#    surface ("Steiner points exist on surface N" in gmsh's log). Two defects can come with such a node, and the
#    functions below repair them:
#    - gmsh 4.15.1 and 4.15.2 keep the node in no entity: it is stored with the volume, and the removal of unused
#      nodes that came with 4.15.1 drops it as not belonging to the volume (4.15.0 and older keep it in the volume's
#      list; gmsh 5 stores it with its surface). The API gives node tag 0 for it, the mesh file refers to node 0, and
#      ElmerGrid crashes. register_lost_nodes() adds it to its surface.
#    - the node can lie exactly on an edge of the triangle it was put into. That triangle is then split into two
#      triangles and a flat one, with a flat tetrahedron on each side (also in gmsh 5).
#      move_nodes_off_triangle_edges() moves the node into the triangle.

import gmsh
import numpy as np

__version__ = "1.0.0"

# minSICN below this is a zero-volume element. Flat tetrahedra come out at 1e-15 and below, the thinnest valid ones
# of a chip model (0.04 um layers, 10 um triangles) at about 1e-6: nothing was found in between.
ZERO_VOLUME_QUALITY = 1e-10

TETRAHEDRON = 4     # gmsh element type


def generate_3d_without_random_factor ():
    """gmsh.model.mesh.generate(3) with Mesh.RandomFactor3D = 0, on an existing 1D and 2D mesh.

    Without the random move, gmsh's Delaunay kernel reports every set of nodes on one sphere that it meets
    ("Symbolic perturbation needed"): 560,000 lines for a whole chip. So gmsh's messages are collected during this
    step and printed after it without those lines.
    """
    random_factor = gmsh.option.getNumber("Mesh.RandomFactor3D")
    terminal = gmsh.option.getNumber("General.Terminal")
    gmsh.option.setNumber("Mesh.RandomFactor3D", 0)
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.logger.start()
    print("Meshing 3D, gmsh's messages follow when it is done ...", flush=True)
    try:
        gmsh.model.mesh.generate(3)
    finally:
        try:
            for line in gmsh.logger.get():
                level, _, text = line.partition(': ')
                if level != 'Progress' and 'Symbolic perturbation needed' not in text:
                    print(f'{level:<8}: {text}')     # as gmsh prints it
            gmsh.logger.stop()
        finally:
            gmsh.option.setNumber("General.Terminal", terminal)
            gmsh.option.setNumber("Mesh.RandomFactor3D", random_factor)


def save_surface_mesh ():
    """The 1D and 2D mesh of the current model: nodes and elements of all points, curves and surfaces.

    A failed 3D attempt can leave them changed (nodes moved by gmsh's random factor, surface triangles replaced
    around a Steiner point), so a second attempt has to start from this copy, see restore_surface_mesh().
    """
    saved = []
    for dim in (0, 1, 2):
        for _, tag in gmsh.model.getEntities(dim):
            node_tags, coordinates, parametric = gmsh.model.mesh.getNodes(dim, tag, False, True)
            element_types, element_tags, element_nodes = gmsh.model.mesh.getElements(dim, tag)
            saved.append((dim, tag, node_tags, coordinates, parametric, element_types, element_tags, element_nodes))
    return saved


def restore_surface_mesh (saved):
    """Replaces the whole mesh by the 1D and 2D mesh of save_surface_mesh(): the state before the first 3D attempt."""
    gmsh.model.mesh.clear()
    for dim, tag, node_tags, coordinates, parametric, _, _, _ in saved:
        if len(node_tags):
            gmsh.model.mesh.addNodes(dim, tag, node_tags, coordinates, parametric)
    for dim, tag, _, _, _, element_types, element_tags, element_nodes in saved:
        if len(element_types):
            gmsh.model.mesh.addElements(dim, tag, element_types, element_tags, element_nodes)


class _Nodes:
    """Coordinates of the nodes that belong to an entity, by node tag."""

    def __init__(self):
        tags, coordinates, _ = gmsh.model.mesh.getNodes()
        tags = np.asarray(tags, dtype=np.int64)
        size = (int(tags.max()) if len(tags) else 0) + 2
        self.known = np.zeros(size, dtype=bool)
        self.known[tags] = True
        self.xyz = np.zeros((size, 3))
        self.xyz[tags] = np.asarray(coordinates).reshape(-1, 3)
        if len(tags):
            points = self.xyz[tags]
            self.model_size = float(np.max(points.max(axis=0) - points.min(axis=0)))
        else:
            self.model_size = 0.0

    def is_lost(self, nodes):
        """True for the node tags that belong to no entity"""
        nodes = np.asarray(nodes, dtype=np.int64)
        return ~self.known[np.clip(nodes, 0, len(self.known) - 1)] | (nodes >= len(self.known))


def _elements_on_lost_nodes (nodes, dimensions=(2, 3)):
    """[(dim, entity tag, element type, element tags, nodes per element as rows, barycenters)] of the elements with a
    node that belongs to no entity"""
    found = []
    for dim in dimensions:
        for _, tag in gmsh.model.getEntities(dim):
            for element_type, element_tags, element_nodes in zip(*gmsh.model.mesh.getElements(dim, tag)):
                if len(element_tags) == 0:
                    continue
                rows = np.asarray(element_nodes, dtype=np.int64).reshape(len(element_tags), -1)
                bad = nodes.is_lost(rows).any(axis=1)
                if not bad.any():
                    continue
                centers = gmsh.model.mesh.getBarycenters(element_type, tag, False, False).reshape(-1, 3)
                found.append((dim, tag, int(element_type), np.asarray(element_tags)[bad], rows[bad], centers[bad]))
    return found


def volumes_with_lost_nodes ():
    """Tags of the volumes with elements on nodes that belong to no entity"""
    nodes = _Nodes()
    return sorted({tag for _, tag, _, _, _, _ in _elements_on_lost_nodes(nodes, dimensions=(3,))})


def register_lost_nodes ():
    """Adds the nodes that gmsh left in no entity (see the top of this file) to the surface they lie on.

    The API gives tag 0 for each of them, so they are told apart by position, which follows from the barycenter of
    an element and its other nodes. Only the case seen so far is repaired: a node used by triangles of one surface.
    Returns:
        (int, int): nodes registered, nodes left as they are (the mesh is then not usable)
    """
    nodes = _Nodes()
    found = _elements_on_lost_nodes(nodes)
    if not found:
        return 0, 0
    tolerance = 1e-7 * nodes.model_size
    lost = []           # per lost node: position and its elements (dim, entity, type, element tag, nodes)
    unresolved = 0      # elements with two lost nodes: their positions cannot be told apart
    for dim, tag, element_type, element_tags, rows, centers in found:
        for element_tag, row, center in zip(element_tags, rows, centers):
            is_lost = nodes.is_lost(row)
            if is_lost.sum() != 1:
                unresolved += 1
                continue
            position = len(row) * center - nodes.xyz[row[~is_lost]].sum(axis=0)
            for item in lost:
                if np.abs(item["position"] - position).max() <= tolerance:
                    break
            else:
                item = {"position": position, "elements": []}
                lost.append(item)
            item["elements"].append((dim, tag, element_type, int(element_tag), row))
    if unresolved:
        return 0, len(lost) + 1

    registered = 0
    next_tag = int(gmsh.model.mesh.getMaxNodeTag()) + 1
    for item in lost:
        surfaces = {tag for dim, tag, _, _, _ in item["elements"] if dim == 2}
        if len(surfaces) != 1:
            continue
        gmsh.model.mesh.addNodes(2, surfaces.pop(), [next_tag], item["position"].tolist())
        by_entity = {}
        for dim, tag, element_type, element_tag, row in item["elements"]:
            row = np.where(nodes.is_lost(row), next_tag, row)
            by_entity.setdefault((dim, tag, element_type), []).append((element_tag, row))
        for (dim, tag, element_type), elements in by_entity.items():
            element_tags = [element_tag for element_tag, _ in elements]
            gmsh.model.mesh.removeElements(dim, tag, element_tags)
            gmsh.model.mesh.addElementsByType(tag, element_type, element_tags,
                                              np.concatenate([row for _, row in elements]).tolist())
        registered += 1
        next_tag += 1
    return registered, len(lost) - registered


def zero_volume_elements (with_nodes=False):
    """The 3D elements with (almost) zero or negative volume.
    Returns:
        list: (volume name, element center), with with_nodes (volume tag, node tags of the element) instead
    """
    found = []
    for _, tag in gmsh.model.getEntities(3):
        for element_type, element_tags, element_nodes in zip(*gmsh.model.mesh.getElements(3, tag)):
            if len(element_tags) == 0:
                continue
            qualities = np.asarray(gmsh.model.mesh.getElementQualities(element_tags, "minSICN"))
            bad = np.where(qualities < ZERO_VOLUME_QUALITY)[0]
            if len(bad) == 0:
                continue
            if with_nodes:
                rows = np.asarray(element_nodes, dtype=np.int64).reshape(len(element_tags), -1)
                found += [(tag, rows[n]) for n in bad if element_type == TETRAHEDRON]
            else:
                centers = gmsh.model.mesh.getBarycenters(element_type, tag, False, True).reshape(-1, 3)
                found += [(gmsh.model.getEntityName(3, tag), centers[n]) for n in bad]
    return found


def _node_on_edge (row, nodes):
    """(node, edge end, edge end) when one node of the tetrahedron lies on the line between two others, else None"""
    for middle in range(4):
        others = [n for n in range(4) if n != middle]
        for first in range(3):
            for second in range(first):
                a, b, s = nodes.xyz[row[others[first]]], nodes.xyz[row[others[second]]], nodes.xyz[row[middle]]
                length = np.linalg.norm(b - a)
                if length == 0:
                    continue
                distance = np.linalg.norm(np.cross(b - a, s - a)) / length
                along = np.dot(s - a, b - a) / length ** 2
                if distance < 1e-9 * length and 0 < along < 1:
                    return int(row[middle]), int(row[others[first]]), int(row[others[second]])
    return None


def move_nodes_off_triangle_edges ():
    """Moves surface nodes that lie exactly on an edge of their triangle (see the top of this file) into the triangle,
    toward its third corner, as far as gives the best shape of the tetrahedra at the node.

    Returns:
        int: nodes moved
    """
    flat = zero_volume_elements(with_nodes=True)
    if not flat:
        return 0
    nodes = _Nodes()
    moved = set()
    for _, row in flat:
        if nodes.is_lost(row).any():
            continue
        on_edge = _node_on_edge(row, nodes)
        if on_edge is None or on_edge[0] in moved:
            continue
        node, end1, end2 = on_edge
        _, _, dim, surface = gmsh.model.mesh.getNode(node)
        if dim != 2:
            continue
        triangles = [np.asarray(t, dtype=np.int64).reshape(-1, 3)
                     for et, t in zip(gmsh.model.mesh.getElements(2, surface)[0], gmsh.model.mesh.getElements(2, surface)[2])
                     if et == 2]
        if not triangles:
            continue
        triangles = np.concatenate(triangles)
        corners = set(triangles[(triangles == node).any(axis=1)].ravel().tolist()) - {node, end1, end2}
        # every tetrahedron at the node, in the volumes on both sides of the surface
        tetrahedra = []
        for volume in gmsh.model.getAdjacencies(2, surface)[0]:
            for element_type, element_tags, element_nodes in zip(*gmsh.model.mesh.getElements(3, int(volume))):
                if element_type == TETRAHEDRON:
                    rows = np.asarray(element_nodes, dtype=np.int64).reshape(-1, 4)
                    tetrahedra.append(rows[(rows == node).any(axis=1)])
        if not tetrahedra or not corners:
            continue
        tetrahedra = np.concatenate(tetrahedra)
        if nodes.is_lost(tetrahedra).any():
            continue

        def shapes (position):
            """signed volume / longest edge ** 3 of the tetrahedra, with the node at this position"""
            points = nodes.xyz[tetrahedra]
            points[tetrahedra == node] = position
            edges = points[:, [1, 2, 3, 2, 3, 3]] - points[:, [0, 0, 0, 1, 1, 2]]
            longest = np.linalg.norm(edges, axis=2).max(axis=1)
            volumes = np.einsum('ij,ij->i', np.cross(edges[:, 0], edges[:, 1]), edges[:, 2]) / 6.0
            return volumes / longest ** 3

        start = nodes.xyz[node].copy()
        orientation = 1.0 if np.median(shapes(start)) > 0 else -1.0
        best = (0.0, None)
        for corner in corners:
            for fraction in (0.5, 0.4, 0.3, 0.2, 0.1, 0.05, 0.02, 0.01):
                position = start + fraction * (nodes.xyz[corner] - start)
                worst = float((orientation * shapes(position)).min())
                if worst > best[0]:
                    best = (worst, position)
        if best[1] is None:
            continue
        gmsh.model.mesh.setNode(node, best[1].tolist(), [])
        nodes.xyz[node] = best[1]
        moved.add(node)
    return len(moved)
