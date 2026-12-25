# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The mesh a VRayProxy shows: its .vrmesh found, read, flipped and scaled (docs/FORMAT.md "Proxies"). No bpy.

    found = Lookup(scene, files, assets)    # files a convert.textures.TextureIndex, assets a reader.assets.AssetTable
    found.is_proxy(base)                    # whether base object index base is a VRayProxy
    data, lines = found.mesh(base, check)   # reader.geometry MeshData in file units, None for a placeholder, and the
                                            #   lines the report gets
    found.missing                           # the file name of each "not found" line

The file is looked up as a texture is (TextureIndex.find: the scene's folder first, never a UNC path) and read once per
import, whatever the number of proxies that show it; nothing is kept from one import to the next.

Of V-Ray's parameters fileName, proxy_scale and flip_axis are followed. The playback of an animated file (anim_type,
anim_offset, anim_speed) is not: its first frame is taken, a line says so. An Alembic file (.abc) is not read.
"""
import collections

from .. import pathnames
from ..reader import classids, geometry, pblock, vrmesh
from ..reader.errors import MaxFileError
from . import params, textures

SLOT_BLOCK = 0  # the proxy's only reference, its ParamBlock2
P_FILE, P_SCALE, P_FLIP = 0, 2, 20
ALEMBIC = ".abc"


class _Proxy(collections.namedtuple("_Proxy", "name path refusal flip scale lines")):
    """What a proxy object says: name, its file's base name; path, the file found, or None and refusal, the line that
    says why it has none; flip, scale; lines, what its parameters are reported for."""
    __slots__ = ()


class Lookup:
    """The proxy files of one scene description (module docstring)."""

    def __init__(self, scene, index, assets):
        self.scene, self.index, self.assets = scene, index, assets
        self.missing = []
        self._read = {}  # path -> its vrmesh.Proxy or the refusal

    def is_proxy(self, base):
        return self.scene.is_a(base, classids.SC_GEOMOBJECT, classids.VRAY_PROXY)

    def mesh(self, base, check=None):
        proxy = self._proxy(base)
        if proxy.path is None:
            return None, list(proxy.lines) + [proxy.refusal]
        found = self._file(proxy.path, check)
        if isinstance(found, str):
            return None, list(proxy.lines) + ["proxy: %r not read: %s" % (proxy.name, found)]
        lines = list(proxy.lines) + ["proxy: %r: %s" % (proxy.name, note) for note in found.notes]
        if found.frames > 1:
            lines.append("proxy: %r is animated (%d frames): its first frame is built, its playback is not followed"
                         % (proxy.name, found.frames))
        return _placed(found.data, proxy.flip, proxy.scale), lines

    def _file(self, path, check):
        """The vrmesh.Proxy of the file at path or the reader's refusal."""
        if path not in self._read:
            try:
                self._read[path] = vrmesh.read(path, check=check)
            except vrmesh.VrmeshError as exc:
                self._read[path] = str(exc)
        return self._read[path]

    def _proxy(self, base):
        lines = []
        try:
            block = self._block(base)
        except MaxFileError as exc:
            return _Proxy("", None, "proxy: its parameters cannot be read: %s" % exc, False, 1.0, lines)
        heard = params.hearing(lambda _index, line: lines.append("proxy: " + line), base, "VRayProxy")
        scale, flip = (params.frame_zero(self.scene, block, pid, block.get(pid), heard) for pid in (P_SCALE, P_FLIP))
        scale = float(scale) if params.finite(scale) else 1.0
        flip = bool(flip) if params.finite(flip) else False
        entry = self.assets.entry(block.get(P_FILE))
        name = pathnames.base_name(entry.path) or pathnames.base_name(entry.resolved) if entry is not None else ""
        path = None
        if not name:
            refusal = "proxy: no file named"
        elif name.casefold().endswith(ALEMBIC):
            refusal = "proxy: %r not read: an Alembic file" % name
        else:
            path, refusal = self._find(name, entry)
        return _Proxy(name, path, refusal, flip, scale, lines)

    def _find(self, name, entry):
        found = self.index.find(entry.path, entry.resolved)
        if found is not None:
            return found.path, None
        stopped = self.index.stopped_for(entry.path, entry.resolved)
        self.missing.append(name)
        return None, "proxy: %r not found%s" % (name, ": " + "; ".join(stopped) if stopped else "")

    def _block(self, base):
        scene, entry, refs = self.scene, self.scene.entry(base), self.scene.refs(base)
        target = refs.get(SLOT_BLOCK)
        te = scene.entry(target) if target is not None and 0 <= target < len(scene) else None
        if te is None or te.superclass != classids.SC_PARAMETER_BLOCK2:
            raise MaxFileError("no parameter block (reference slot 0)")
        return pblock.ParamBlock2.from_chunk(scene.chunk(target), scene.refs(target), refs, len(scene),
                                             (entry.superclass, entry.class_id))


def names(missing):
    """The file names of missing, each file once, in the order they were met."""
    found = {}
    for name in missing:
        found.setdefault(textures.name_key(name), name)
    return list(found.values())


def _placed(data, flip, scale):
    """data with V-Ray's flip_axis ((x, y, z) to (x, -z, y)), then its proxy_scale."""
    import numpy
    if not flip and scale == 1.0:
        return data
    p = data.positions
    if flip:
        p = numpy.stack((p[:, 0], -p[:, 2], p[:, 1]), axis=1)
    with numpy.errstate(over="ignore", invalid="ignore"):  # past single precision: refused where any mesh's is
        p = (p * numpy.float64(scale)).astype(numpy.float32)
    return geometry.MeshData(p, data.loop_vertices, data.loop_starts, data.smoothing_groups, data.material_ids,
                             data.maps, hidden=data.hidden)
