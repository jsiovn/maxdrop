# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The mesh a proxy shows: a VRayProxy's .vrmesh or a Corona proxy's .cgeo found, read, flipped and scaled
(docs/FORMAT.md "Proxies"). No bpy.

    found = Lookup(scene, files, assets, meters)    # files a convert.textures.TextureIndex, assets a
                                            #   reader.assets.AssetTable, meters the length of the scene's stored unit
    found.is_proxy(base)                    # whether base object index base is a VRayProxy or a CProxy
    found.stand(base)                       # the base object whose mesh it has: the first proxy of the same file, flip
                                            #   and scale (every proxy shows its first frame); base itself for the rest
    data, normals, lines = found.mesh(stand, check)     # reader.geometry MeshData in the scene's units, None for a
                                            #   placeholder; a .cgeo's normals and their index per face corner, None
                                            #   for a .vrmesh (it has smoothing groups); the lines the report gets
    found.missing                           # the file name of each "not found" line
    found.room(stand, data)                 # whether the scene's MAX_PROXY_CORNERS allow one more mesh, of data, for
                                            #   stand; it is counted then
    found.past_cap(stand)                   # the line of a mesh of stand they do not allow
    found.drop(stand)                       # no node needs stand any more

The file is looked up as a texture is (TextureIndex.find: the scene's folder first, never a UNC path) and read once per
import, whatever the number of proxies that show it; nothing is kept from one import to the next. Call stand() for
every proxy before the first mesh(): a file's data goes with the last stand-in that needs it.

Of V-Ray's parameters fileName, proxy_scale and flip_axis are followed, of Corona's filename and forceFileUnits. A
.vrmesh states no unit, its numbers are the scene's; a .cgeo states its own, unless forceFileUnits names another. The
playback of an animated file is not followed: its first frame is taken, a line says so. An Alembic file (.abc) is not
read. The class says which reader a file gets, never its name.
"""
import collections

from .. import pathnames
from ..reader import cgeo, classids, geometry, pblock, units, vrmesh
from ..reader.errors import MaxFileError
from . import params, textures

# face corners (vrmesh.weight) of a scene's proxy meshes, each distinct one once: the heaviest they
# allow, one mesh with three mapping channels and no shared vertex, peaks at 1.91 GB in Blender 5.2 (docs/FORMAT.md
# "Proxies")
MAX_PROXY_CORNERS = 10 << 20

SLOT_BLOCK = 0  # the proxy's only reference, its ParamBlock2
P_FILE = 0  # of both classes
P_SCALE, P_FLIP = 2, 20  # VRayProxy
P_FORCED_UNIT = 11  # CProxy: forceFileUnits, a unit of reader.units.UNITS; any other value is the file's own unit
ALEMBIC = ".abc"
PAST_CAP = "proxy: %r not built: the scene's proxies have more than %d face corners with it"


class _Proxy(collections.namedtuple("_Proxy", "reader name path refusal unfound flip scale unit lines")):
    """What a proxy object says: reader, the module that reads its file; name, its file's base name; path, the file
    found, or None and refusal, the line that says why it has none (unfound: that it was not found); flip, scale; unit,
    the meters it takes the file's unit for (None: what the file says); lines, what its parameters are reported for (a
    stand-in's: those of the proxies it stands for too)."""
    __slots__ = ()


class Lookup:
    """The proxy files of one scene description (module docstring)."""

    def __init__(self, scene, index, assets, meters):
        self.scene, self.index, self.assets, self.meters = scene, index, assets, meters
        self.missing = []
        self._left = MAX_PROXY_CORNERS
        self._paid = {}  # stand-in -> what was counted when its file's data came, until its first mesh is made
        self._stand_of = {}  # base object index of a proxy -> its stand-in
        self._stands = {}  # what makes two proxies one mesh -> their stand-in
        self._proxies = {}  # stand-in -> _Proxy
        self._waiting = collections.Counter()  # (reader, path) -> stand-ins that have not asked for their mesh
        self._read = {}  # (reader, path) -> its reader's Proxy or error, while a stand-in waits
        self._told = set()  # (reader, path) whose own lines a mesh made of it gave

    def is_proxy(self, base):
        return any(self.scene.is_a(base, classids.SC_GEOMOBJECT, cid) for cid in (classids.VRAY_PROXY,
                                                                                  classids.CORONA_PROXY))

    def stand(self, base):
        if not self.is_proxy(base):
            return base
        if base not in self._stand_of:
            proxy = self._proxy(base)
            stand = self._stand_of[base] = self._stands.setdefault(
                (proxy.reader, proxy.path, proxy.refusal, proxy.flip, proxy.scale, proxy.unit), base)
            if stand != base:
                self._proxies[stand].lines.extend(proxy.lines)
            else:
                self._proxies[base] = proxy
                self._waiting[proxy.reader, proxy.path] += 1
        return self._stand_of[base]

    def mesh(self, stand, check=None):
        proxy = self._proxies[stand]
        if proxy.path is None:
            if proxy.unfound:
                self.missing.append(proxy.name)
            return None, None, proxy.lines + [proxy.refusal]
        found = self._file(proxy.reader, proxy.path, check)
        if isinstance(found, proxy.reader.TooLarge):
            return None, None, proxy.lines + [self.past_cap(stand)]
        if isinstance(found, MaxFileError):
            return None, None, proxy.lines + ["proxy: %r not read: %s" % (proxy.name, found)]
        weight = vrmesh.weight(found.data, _normals(proxy.reader, found))
        if weight > self._left:
            return None, None, proxy.lines + [self.past_cap(stand)]
        self._left -= weight  # here, not when it is made: the data itself is held until then
        self._paid[stand] = weight
        lines = list(proxy.lines)
        if (proxy.reader, proxy.path) not in self._told:
            self._told.add((proxy.reader, proxy.path))
            lines += ["proxy: %r: %s" % (proxy.name, note) for note in found.notes]
            if found.frames > 1:
                lines.append("proxy: %r is animated (%d frames): its first frame is built, its playback is not followed"
                             % (proxy.name, found.frames))
        if proxy.reader is vrmesh:
            return _placed(found.data, proxy.flip, proxy.scale), None, lines
        scale = (found.unit if proxy.unit is None else proxy.unit) / self.meters
        return _placed(found.data, False, scale), (found.normals, found.corners), lines

    def room(self, stand, data):
        proxy = self._proxies[stand]
        held = self._read.get((proxy.reader, proxy.path))  # a .cgeo's normals stay while another stand-in waits for it
        weight = vrmesh.weight(data, _normals(proxy.reader, held)) - self._paid.get(stand, 0)
        if weight > self._left:
            return False
        self._left -= weight
        self._paid.pop(stand, None)
        return True

    def past_cap(self, stand):
        return PAST_CAP % (self._proxies[stand].name, MAX_PROXY_CORNERS)

    def drop(self, stand):
        self._left += self._paid.pop(stand, 0)

    def _file(self, reader, path, check):
        """The Proxy of the file at path or its reader's error, read for its first stand-in."""
        key = reader, path
        if key not in self._read:
            try:
                self._read[key] = reader.read(path, self._left, check=check)
            except MaxFileError as exc:
                self._read[key] = type(exc)(str(exc))  # its own traceback and context would hold the file's arrays
        self._waiting[key] -= 1
        return self._read[key] if self._waiting[key] else self._read.pop(key)

    def _proxy(self, base):
        lines = []
        corona = self.scene.is_a(base, classids.SC_GEOMOBJECT, classids.CORONA_PROXY)
        reader, flip, scale, unit = cgeo if corona else vrmesh, False, 1.0, None
        try:
            block = self._block(base)
        except MaxFileError as exc:
            return _Proxy(reader, "", None, "proxy: its parameters cannot be read: %s" % exc, False, flip, scale, unit,
                          lines)
        heard = params.hearing(lambda _index, line: lines.append("proxy: " + line), base,
                               "CProxy" if corona else "VRayProxy")

        def value(pid):
            return params.frame_zero(self.scene, block, pid, block.get(pid), heard)
        if corona:
            forced = value(P_FORCED_UNIT)
            unit = units.UNITS[forced][1] if params.finite(forced) and forced in units.UNITS else None
        else:
            scale, flip = value(P_SCALE), value(P_FLIP)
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
        return _Proxy(reader, name, path, refusal, unfound, flip, scale, unit, lines)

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


def _normals(reader, found):
    """How many normals found, what reader gave of a file (or None, or its error), holds beside its mesh."""
    return len(found.normals) if reader is cgeo and isinstance(found, cgeo.Proxy) else 0


def names(missing):
    """The file names of missing, each file once, in the order they were met."""
    found = {}
    for name in missing:
        found.setdefault(textures.name_key(name), name)
    return list(found.values())


def _placed(data, flip, scale):
    """data with V-Ray's flip_axis ((x, y, z) to (x, -z, y)), then scaled."""
    import numpy
    if not flip and scale == 1.0:
        return data
    p = data.positions
    if flip:
        p = numpy.stack((p[:, 0], -p[:, 2], p[:, 1]), axis=1)
    with numpy.errstate(over="ignore", invalid="ignore"):  # past single precision: refused where any mesh's is
        p = numpy.multiply(p, scale, out=numpy.empty(p.shape, numpy.float32), dtype=numpy.float64, casting="same_kind")
    return geometry.MeshData(p, data.loop_vertices, data.loop_starts, data.smoothing_groups, data.material_ids,
                             data.maps, hidden=data.hidden)
