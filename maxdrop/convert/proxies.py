# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The mesh a proxy shows: a VRayProxy's .vrmesh or a Corona proxy's .cgeo found, read, flipped and scaled
(docs/FORMAT.md "Proxies"). No bpy.

    found = Lookup(scene, files, assets, meters)    # files a convert.textures.TextureIndex, assets a
                                            #   reader.assets.AssetTable, meters the length of the scene's stored unit;
                                            #   a fifth one, the mode: BUDGET (the default), PREVIEWS or ALL (below)
    found.is_proxy(base)                    # whether base object index base is a VRayProxy or a CProxy
    found.stand(base)                       # the base object whose mesh it has: the first proxy of the same file, flip
                                            #   and scale (every proxy shows its first frame); base itself for the rest
    data, normals, lines = found.mesh(stand, check)     # reader.geometry MeshData in the scene's units, None for a
                                            #   placeholder; a .cgeo's normals and their index per face corner, None
                                            #   for a .vrmesh (it has smoothing groups); the lines the report gets
    found.missing                           # the file name of each "not found" line
    found.room(stand, data)                 # whether the scene's budget allows one more mesh, of data, for stand; it
                                            #   is counted then
    data, lines = found.stand_in(stand, check)  # where it does not: the preview of stand's file, as mesh() gives it, or
                                            #   None and the placeholder's line
    found.room(stand, data, stand_in=True)  # room() for a mesh made of that
    found.past_both(stand)                  # the placeholder's line where that has no room either
    found.drop(stand)                       # no node needs stand any more
    found.scene_lines()                     # after the last mesh: the lines the report gets for the scene

The file is looked up as a texture is (TextureIndex.find: the scene's folder first, never a UNC path) and read once per
import, whatever the number of proxies that show it; nothing is kept from one import to the next. Call stand() for
every proxy before the first mesh(): a file's data goes with the last stand-in that needs it.

The distinct meshes of a scene's proxies may have MAX_PROXY_CORNERS face corners (vrmesh.weight). A mesh past them is
made of the preview its .vrmesh holds, V-Ray's own simplified mesh of the file, without mapping channels and smoothing
groups: mesh() gives it when the file's own mesh does not fit, stand_in() for a further mesh of a file that is there
(another object offset, a run of modifiers). The previews have a budget of their own, MAX_PREVIEW_CORNERS: they take
nothing from the whole meshes, and little may be left of those' when one is needed. A file without a readable preview, a
preview past that budget and every .cgeo (it has points for the viewport, no preview mesh) leave a placeholder.

That is the mode BUDGET. Under PREVIEWS every .vrmesh gives its preview, counted against MAX_PROXY_CORNERS, the only
budget then: one line for the scene says of how many files; a preview past it leaves a placeholder. What has no preview
is the file's own mesh within the same budget: a .cgeo, and a .vrmesh whose preview is missing or damaged, with a line.
Under ALL every mesh is the file's own and nothing is counted: what the readers refuse of one file is all that bounds
it.

Of V-Ray's parameters fileName, proxy_scale and flip_axis are followed, of Corona's filename and forceFileUnits. A
.vrmesh states no unit, its numbers are the scene's; a .cgeo states its own, unless forceFileUnits names another. The
playback of an animated file is not followed: its first frame is taken, a line says so. An Alembic file (.abc) is not
read. The class says which reader a file gets, never its name.
"""
import collections
import math

from .. import pathnames
from ..reader import cgeo, classids, geometry, pblock, units, vrmesh
from ..reader.errors import MaxFileError
from . import params, textures

# face corners (vrmesh.weight) of a scene's proxy meshes, each distinct one once: one mesh with three mapping channels
# and no shared vertex, the heaviest they allow, peaks at 1.91 GB in Blender 5.2, 1.99 GB with the previews, 2.01 GB
# with and without them where its file is at several object offsets (docs/FORMAT.md "Proxies")
MAX_PROXY_CORNERS = 10 << 20
MAX_PREVIEW_CORNERS = 2 << 20  # of the previews that stand in for the meshes past it, beside them

BUDGET, PREVIEWS, ALL = "budget", "previews", "all"  # what a scene's proxies are made of: Lookup's mode

SLOT_BLOCK = 0  # the proxy's only reference, its ParamBlock2
P_FILE = 0  # of both classes
P_SCALE, P_FLIP = 2, 20  # VRayProxy
P_FORCED_UNIT = 11  # CProxy: forceFileUnits, a unit of reader.units.UNITS; any other value is the file's own unit
ALEMBIC = ".abc"
PAST_CAP = "proxy: %r not built: the scene's proxies have more than %d face corners with it"
NO_PREVIEW = "; nor its preview: %s"  # after PAST_CAP
PAST_PREVIEWS = "the previews have more than %d face corners with it"
STAND_IN = "proxy: %r: its preview mesh is built: the scene's proxies have more than %d face corners with it"
NOT_PREVIEWED = "proxy: %r: its own mesh is built, it has no preview to take: %s"
AS_PREVIEWS = "proxies: the preview mesh is built for %d file%s (the import option Proxies: Preview Meshes)"


class _Proxy(collections.namedtuple("_Proxy", "reader name path refusal unfound flip scale unit lines")):
    """What a proxy object says: reader, the module that reads its file; name, its file's base name; path, the file
    found, or None and refusal, the line that says why it has none (unfound: that it was not found); flip, scale; unit,
    the meters it takes the file's unit for (None: what the file says); lines, what its parameters are reported for (a
    stand-in's: those of the proxies it stands for too)."""
    __slots__ = ()


class _Budget:
    """Face corners (vrmesh.weight): corners in all, left of them, and paid, {stand-in: what was counted when its file's
    data came, until its first mesh is made}."""

    def __init__(self, corners):
        self.corners = self.left = corners
        self.paid = {}

    def pay(self, stand, weight):
        """Whether the data of stand's file fits; it is counted here, not when a mesh is made: it is held until then."""
        if weight > self.left:
            return False
        self.left -= weight
        self.paid[stand] = weight
        return True

    def room(self, stand, weight):
        """Whether one more mesh of stand fits, what stand paid counting for it."""
        weight -= self.paid.get(stand, 0)
        if weight > self.left:
            return False
        self.left -= weight
        self.paid.pop(stand, None)
        return True

    def drop(self, stand):
        """Gives back what stand paid when no mesh was made; whether it did."""
        paid = self.paid.pop(stand, 0)
        self.left += paid
        return paid > 0


class Lookup:
    """The proxy files of one scene description (module docstring)."""

    def __init__(self, scene, index, assets, meters, mode=BUDGET):
        self.scene, self.index, self.assets, self.meters = scene, index, assets, meters
        self.missing = []
        self._mode = mode
        self._whole = _Budget(math.inf if mode == ALL else MAX_PROXY_CORNERS)
        self._previews = self._whole if mode == PREVIEWS else _Budget(MAX_PREVIEW_CORNERS)
        self._stand_of = {}  # base object index of a proxy -> its stand-in
        self._stands = {}  # what makes two proxies one mesh -> their stand-in
        self._proxies = {}  # stand-in -> _Proxy
        self._waiting = collections.Counter()  # (reader, path) -> stand-ins that have not asked for their mesh
        self._read = {}  # (reader, path) -> its reader's Proxy or error, while a stand-in waits
        self._told = set()  # (reader, path, what) of the lines of a file that were given: once each
        self._users = collections.Counter()  # path -> stand-ins not dropped yet
        self._read_previews = {}  # path -> the Proxy of its preview or the reader's error, while it has users
        self._shown = {}  # stand-in -> (MeshData, refusal) of _preview, until it is dropped
        self._previewed = set()  # stand-ins whose mesh() is the preview
        self._by_mode = set()  # paths of the files a mesh was made of the preview of because the mode is PREVIEWS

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
                self._users[proxy.path] += 1
        return self._stand_of[base]

    def mesh(self, stand, check=None):
        proxy = self._proxies[stand]
        if proxy.path is None:
            if proxy.unfound:
                self.missing.append(proxy.name)
            return None, None, proxy.lines + [proxy.refusal]
        refusal = None
        if self._mode == PREVIEWS and proxy.reader is vrmesh:
            data, lines, refusal = self._preview(stand, self._previews, check)
            if data is not None:
                self._previewed.add(stand)
                return data, None, proxy.lines + lines
            if isinstance(refusal, vrmesh.TooLarge):
                return None, None, proxy.lines + [self._past_cap(proxy)]
        found = self._file(proxy.reader, proxy.path, check)
        past = isinstance(found, proxy.reader.TooLarge)
        if isinstance(found, MaxFileError) and not past:
            return None, None, proxy.lines + ["proxy: %r not read: %s" % (proxy.name, found)]
        if past or not self._whole.pay(stand, vrmesh.weight(found.data, _normals(proxy.reader, found))):
            data, lines = self.stand_in(stand, check)
            if data is not None:
                self._previewed.add(stand)
            return data, None, proxy.lines + lines
        lines = proxy.lines + self._file_lines(proxy, found)
        if refusal is not None:
            lines += self._once(proxy, NOT_PREVIEWED, [NOT_PREVIEWED % (proxy.name, refusal)])
        if proxy.reader is vrmesh:
            return _placed(found.data, proxy.flip, proxy.scale), None, lines
        scale = (found.unit if proxy.unit is None else proxy.unit) / self.meters
        return _placed(found.data, False, scale), (found.normals, found.corners), lines

    def room(self, stand, data, stand_in=False):
        if stand_in or stand in self._previewed:
            fits = self._previews.room(stand, vrmesh.weight(data))
            if fits and self._mode == PREVIEWS:
                self._by_mode.add(self._proxies[stand].path)
            return fits
        proxy = self._proxies[stand]
        held = self._read.get((proxy.reader, proxy.path))  # a .cgeo's normals stay while another stand-in waits for it
        return self._whole.room(stand, vrmesh.weight(data, _normals(proxy.reader, held)))

    def stand_in(self, stand, check=None):
        proxy = self._proxies[stand]
        if proxy.reader is not vrmesh:
            return None, [self._past_cap(proxy)]
        if stand in self._previewed:  # what has no room is a mesh of the preview
            return None, [self.past_both(stand)]
        data, lines, refusal = self._preview(stand, self._previews, check)
        if data is None:
            return None, [self._past_cap(proxy) + NO_PREVIEW % refusal]
        return data, self._once(proxy, STAND_IN, [STAND_IN % (proxy.name, self._whole.corners)]) + lines

    def past_both(self, stand):
        line = self._past_cap(self._proxies[stand])
        return line if self._mode == PREVIEWS else line + NO_PREVIEW % (PAST_PREVIEWS % self._previews.corners)

    def scene_lines(self):
        files = len(self._by_mode)
        return [AS_PREVIEWS % (files, "" if files == 1 else "s")] if files else []

    def drop(self, stand):
        proxy = self._proxies.get(stand)
        if proxy is None:  # no proxy
            return
        self._shown.pop(stand, None)
        self._users[proxy.path] -= 1
        # what is held of a file is counted: a stand-in that gives its share back lets it go, the next one reads again
        whole, previews = self._whole.drop(stand), self._previews.drop(stand)
        if whole:
            self._read.pop((proxy.reader, proxy.path), None)
        if whole or previews or not self._users[proxy.path]:  # whole: a preview may be charged to it (_preview)
            self._read_previews.pop(proxy.path, None)

    def _past_cap(self, proxy):
        return PAST_CAP % (proxy.name, self._whole.corners)

    def _preview(self, stand, budget, check=None):
        """(data, lines, refusal): the MeshData of the preview of stand's file, a .vrmesh, flipped and scaled as mesh()
        gives a whole one, and the file's own lines; read once per file and charged to the _Budget budget, as mesh()
        charges a whole one (room() and drop() for the next). Asked again for stand: the same data, not charged again,
        without lines. data None: refusal, a vrmesh.VrmeshError whose str() is the reason, says why there is none:
        vrmesh.TooLarge when only budget does not allow it, else the file has no preview or it cannot be read."""
        if stand in self._shown:
            data, refusal = self._shown[stand]
            return data, [], refusal
        proxy, lines = self._proxies[stand], []
        found = self._read_previews.get(proxy.path)
        if found is None:
            try:
                found = vrmesh.read(proxy.path, budget.left, check=check, preview=True)
            except vrmesh.VrmeshError as exc:
                found = type(exc)(str(exc))  # as _file
            self._read_previews[proxy.path] = found
        data = refusal = None
        past = isinstance(found, vrmesh.TooLarge)
        if isinstance(found, vrmesh.VrmeshError) and not past:
            refusal = found
        elif past or not budget.pay(stand, vrmesh.weight(found.data)):
            refusal = vrmesh.TooLarge(PAST_PREVIEWS % budget.corners)
        else:
            data, lines = _placed(found.data, proxy.flip, proxy.scale), self._file_lines(proxy, found, "its preview: ")
        self._shown[stand] = data, refusal
        return data, lines, refusal

    def _once(self, proxy, what, lines):
        """lines, about what of proxy's file, the first time; [] after that."""
        key = proxy.reader, proxy.path, what
        if key in self._told:
            return []
        self._told.add(key)
        return lines

    def _file_lines(self, proxy, found, what=""):
        """The lines of proxy's file about found, what its reader gave of it: each once, whichever stand-in is first."""
        lines = self._once(proxy, what, ["proxy: %r: %s%s" % (proxy.name, what, note) for note in found.notes])
        if found.frames > 1:
            lines += self._once(proxy, "frames", [
                "proxy: %r is animated (%d frames): its first frame is built, its playback is not followed"
                % (proxy.name, found.frames)])
        return lines

    def _file(self, reader, path, check):
        """The Proxy of the file at path or its reader's error, read for its first stand-in."""
        key = reader, path
        if key not in self._read:
            try:
                self._read[key] = reader.read(path, self._whole.left, check=check)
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
