# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The mesh a VRayProxy shows: its .vrmesh found, read, flipped and scaled (docs/FORMAT.md "Proxies"). No bpy.

    found = Lookup(scene, files, assets)    # files a convert.textures.TextureIndex, assets a reader.assets.AssetTable
    found.is_proxy(base)                    # whether base object index base is a VRayProxy
    found.stand(base)                       # the base object whose mesh it has: the first proxy of the same file, flip
                                            #   and scale (every proxy shows its first frame); base itself for the rest
    data, lines = found.mesh(stand, check)  # reader.geometry MeshData in file units, None for a placeholder, and the
                                            #   lines the report gets
    found.missing                           # the file name of each "not found" line
    found.room(stand, data, spend)          # whether the scene's MAX_PROXY_CORNERS allow a mesh of data for stand;
                                            #   spend: it is made, count it

The file is looked up as a texture is (TextureIndex.find: the scene's folder first, never a UNC path) and read once per
import, whatever the number of proxies that show it; nothing is kept from one import to the next. Call stand() for
every proxy before the first mesh(): a file's data goes with the last stand-in that needs it.

Of V-Ray's parameters fileName, proxy_scale and flip_axis are followed. The playback of an animated file (anim_type,
anim_offset, anim_speed) is not: its first frame is taken, a line says so. An Alembic file (.abc) is not read.
"""
import collections

from .. import pathnames
from ..reader import classids, geometry, pblock, vrmesh
from ..reader.errors import MaxFileError
from . import params, textures

# face corners (vrmesh.weight) of a scene's proxy meshes, each distinct one once: measured at 1.22 GB in Blender 5.2
# (docs/FORMAT.md "Proxies")
MAX_PROXY_CORNERS = 1 << 24

SLOT_BLOCK = 0  # the proxy's only reference, its ParamBlock2
P_FILE, P_SCALE, P_FLIP = 0, 2, 20
ALEMBIC = ".abc"
PAST_CAP = "proxy: not built: the scene's proxies have more than %d face corners with it"


class _Proxy(collections.namedtuple("_Proxy", "name path refusal unfound flip scale lines")):
    """What a proxy object says: name, its file's base name; path, the file found, or None and refusal, the line that
    says why it has none (unfound: that it was not found); flip, scale; lines, what its parameters are reported for (a
    stand-in's: those of the proxies it stands for too)."""
    __slots__ = ()


class Lookup:
    """The proxy files of one scene description (module docstring)."""

    def __init__(self, scene, index, assets):
        self.scene, self.index, self.assets = scene, index, assets
        self.missing = []
        self._left = MAX_PROXY_CORNERS
        self._paid = set()  # stand-ins whose first mesh is counted (when its file's data came) and not made yet
        self._stand_of = {}  # base object index of a proxy -> its stand-in
        self._stands = {}  # what makes two proxies one mesh -> their stand-in
        self._proxies = {}  # stand-in -> _Proxy
        self._waiting = collections.Counter()  # path -> stand-ins that have not asked for their mesh
        self._read = {}  # path -> its vrmesh.Proxy or the refusal, while a stand-in waits

    def is_proxy(self, base):
        return self.scene.is_a(base, classids.SC_GEOMOBJECT, classids.VRAY_PROXY)

    def stand(self, base):
        if not self.is_proxy(base):
            return base
        if base not in self._stand_of:
            proxy = self._proxy(base)
            stand = self._stand_of[base] = self._stands.setdefault(
                (proxy.path, proxy.refusal, proxy.flip, proxy.scale), base)
            if stand != base:
                self._proxies[stand].lines.extend(proxy.lines)
            else:
                self._proxies[base] = proxy
                self._waiting[proxy.path] += 1
        return self._stand_of[base]

    def mesh(self, stand, check=None):
        proxy = self._proxies[stand]
        if proxy.path is None:
            if proxy.unfound:
                self.missing.append(proxy.name)
            return None, proxy.lines + [proxy.refusal]
        found = self._file(proxy.path, check)
        if isinstance(found, str):
            return None, proxy.lines + ["proxy: %r not read: %s" % (proxy.name, found)]
        if vrmesh.weight(found.data) > self._left:
            return None, proxy.lines + [past_cap()]
        self._left -= vrmesh.weight(found.data)  # here, not when it is made: the data itself is held until then
        self._paid.add(stand)
        lines = proxy.lines + ["proxy: %r: %s" % (proxy.name, note) for note in found.notes]
        if found.frames > 1:
            lines.append("proxy: %r is animated (%d frames): its first frame is built, its playback is not followed"
                         % (proxy.name, found.frames))
        return _placed(found.data, proxy.flip, proxy.scale), lines

    def room(self, stand, data, spend=False):
        weight = 0 if stand in self._paid else vrmesh.weight(data)
        if weight > self._left:
            return False
        if spend:
            self._left -= weight
            self._paid.discard(stand)
        return True

    def _file(self, path, check):
        """The vrmesh.Proxy of the file at path or the reader's refusal, read for its first stand-in."""
        if path not in self._read:
            try:
                self._read[path] = vrmesh.read(path, self._left, check=check)
            except vrmesh.VrmeshError as exc:
                self._read[path] = str(exc)
        self._waiting[path] -= 1
        return self._read[path] if self._waiting[path] else self._read.pop(path)

    def _proxy(self, base):
        lines = []
        try:
            block = self._block(base)
        except MaxFileError as exc:
            return _Proxy("", None, "proxy: its parameters cannot be read: %s" % exc, False, False, 1.0, lines)
        heard = params.hearing(lambda _index, line: lines.append("proxy: " + line), base, "VRayProxy")
        scale, flip = (params.frame_zero(self.scene, block, pid, block.get(pid), heard) for pid in (P_SCALE, P_FLIP))
        scale = float(scale) if params.finite(scale) else 1.0
        flip = bool(flip) if params.finite(flip) else False
        entry = self.assets.entry(block.get(P_FILE))
        name = pathnames.base_name(entry.path) or pathnames.base_name(entry.resolved) if entry is not None else ""
        path, unfound = None, False
        if not name:
            refusal = "proxy: no file named"
        elif name.casefold().endswith(ALEMBIC):
            refusal = "proxy: %r not read: an Alembic file" % name
        else:
            path, refusal = self._find(name, entry)
            unfound = path is None
        return _Proxy(name, path, refusal, unfound, flip, scale, lines)

    def _find(self, name, entry):
        found = self.index.find(entry.path, entry.resolved)
        if found is not None:
            return found.path, None
        stopped = self.index.stopped_for(entry.path, entry.resolved)
        return None, "proxy: %r not found%s" % (name, ": " + "; ".join(stopped) if stopped else "")

    def _block(self, base):
        scene, entry, refs = self.scene, self.scene.entry(base), self.scene.refs(base)
        target = refs.get(SLOT_BLOCK)
        te = scene.entry(target) if target is not None and 0 <= target < len(scene) else None
        if te is None or te.superclass != classids.SC_PARAMETER_BLOCK2:
            raise MaxFileError("no parameter block (reference slot 0)")
        return pblock.ParamBlock2.from_chunk(scene.chunk(target), scene.refs(target), refs, len(scene),
                                             (entry.superclass, entry.class_id))


def past_cap():
    """The line of a proxy mesh past MAX_PROXY_CORNERS."""
    return PAST_CAP % MAX_PROXY_CORNERS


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
