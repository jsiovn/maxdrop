# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""What test_proxies.py and test_proxies_corona.py share: a small file of each kind, the proxies of a description and
their report lines, and one_file()."""
import contextlib
import importlib
import io
from unittest import mock

from .cgeo_support import block, cgeo, MESH, mesh
from .convert_scene_support import _PKG
from .vrmesh_support import GEOMETRY, mesh_channels, voxel, vrmesh

proxies = importlib.import_module(_PKG + ".convert.proxies")
classids = importlib.import_module(_PKG + ".reader.classids")
SQUARE = ([(0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 5)], [(0, 1, 2), (0, 2, 3)])
FOLD = [(0.0, 0.0, 1.0), (0.0, -0.4472136, 0.8944272)], [(0, 0, 0), (1, 1, 1)]  # a normal per face: 0 to 2 is sharp


def nodes_of(desc, class_name="VRayProxy"):
    return {n.name: n for n in desc.nodes if n.class_name == class_name}


def lines_of(desc, class_name="VRayProxy"):
    """(node name, line) of the proxy lines on nodes of class_name."""
    names = {n.index: n.name for n in desc.nodes if n.class_name == class_name}
    return [(names[i], reason) for i, reason in desc.issues if reason.startswith("proxy: ") and i in names]


def square(**options):
    """The voxels of a frame of a .vrmesh that shows SQUARE."""
    return [(GEOMETRY, voxel(mesh_channels(*SQUARE, **options)))]


def folded(**options):
    """The bytes of a .cgeo that shows SQUARE, its two faces apart in their normals."""
    return cgeo([block(MESH, mesh(*SQUARE, *FOLD))], **options)


@contextlib.contextmanager
def one_file(reader=proxies.vrmesh):
    """Every Editable Mesh and Editable Poly is taken for a proxy of one file of reader, a square, meanwhile; yields
    what the reader gives. No fixture has a proxy under modifiers."""
    data = vrmesh([square()]) if reader is proxies.vrmesh else folded()
    file = reader.read_stream(io.BytesIO(data), len(data))
    name = "a.vrmesh" if reader is proxies.vrmesh else "a.cgeo"
    meshes = (classids.EDITABLE_MESH, classids.EDITABLE_POLY)

    def is_proxy(lookup, base):
        return any(lookup.scene.is_a(base, classids.SC_GEOMOBJECT, cid) for cid in meshes)

    def proxy(lookup, base):
        return proxies._Proxy(reader, name, name, None, False, False, 1.0, None, [])
    with mock.patch.object(proxies.Lookup, "is_proxy", is_proxy), mock.patch.object(proxies.Lookup, "_proxy", proxy), \
            mock.patch.object(reader, "read", lambda *args, **options: file):
        yield file
