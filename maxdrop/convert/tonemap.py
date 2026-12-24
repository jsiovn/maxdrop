# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The exposure of Corona's tone mapping, for the scene's view exposure, and what else its operators do.

    exposure, issues = read(scene, env, camera, unbuilt, own)   # Exposure, None without one; issues: the report's lines
    exposure.stops, exposure.source     # 1.5, "Corona's Simple Exposure"

With Corona the current renderer, block 0 of the renderer (docs/FORMAT.md, "Corona lights") says whether tone mapping is
on (331) and holds the last of a chain of operators (390), each of which links to the one applied before it (10001) and
has a switch (20001). One that is off counts as absent.

Two of them are an exposure (measured in Corona 12, maxdrop-zuw.4.6), and one after the other their stops add up:

- Simple Exposure: its value, in stops.
- Photographic Exposure: log2(PHOTOGRAPHIC ISO t / N^2). It has no values of its own: they are the renderer's, but under
  a Physical camera f-number and exposure time are the camera's. A CoronaCam's are its own, and how a file stores them
  is not known: seen through a camera that is not built, there is no exposure and an issue. That a VRayPhysicalCamera
  without an exposure of its own leaves them to the renderer was not measured, an issue too.

A CoronaCam can also override the tone mapping, which is not read: Simple Exposure under one has an issue.

One that cannot be computed, or a chain that cannot be read to its start, leaves the file without an exposure from
Corona (an issue): a part of it would be a wrong one. The stops are Corona's own, met by its lights at Light Strength 1.

The other operators have no counterpart here: one issue names those whose values are not a new scene's, and any that is
not in a new scene's chain.

The file comes from anywhere: the walk is bounded and ends at an operator met twice or one that cannot be read. No bpy.
"""
import collections
import math

from ..reader import classids, controllers, pblock
from ..reader.chunks import ChunkError
from . import cameras, environment
from .params import finite

ENABLED, ISO, F_STOP, SHUTTER, PIPELINE = 331, 341, 342, 343, 390  # of the renderer's block
PREVIOUS, SWITCH = 10001, 20001  # of every operator's
FLOAT, BOOL, TARGET = 0, 4, 18  # their parameter types
MAX_OPERATORS = 64  # Corona offers some twenty
PHOTOGRAPHIC = 12.5 * 683.0 / 1500.0  # Corona 12's factor at ISO 1, 1 s, f/1: 5.6917

Exposure = collections.namedtuple("Exposure", "stops source")
Exposure.__doc__ = """What Corona's exposure operators do together: stops, for the scene's view exposure, and source,
the operators' names for the report."""

_Class = collections.namedtuple("_Class", "name block values text")
_Class.__doc__ = """A class of operators: its name in Corona, the id of its block, values {parameter id: a new scene's
value, None in a class that is not in a new scene's chain} and how the report shows them."""
_CLASSES = {
    classids.CORONA_SIMPLE_EXPOSURE: _Class("Simple Exposure", 1002, {340: 0.0}, ""),
    classids.CORONA_PHOTOGRAPHIC_EXPOSURE: _Class("Photographic Exposure", 1014, {}, ""),
    classids.CORONA_WHITE_BALANCE: _Class("White Balance", 1010, {333: 6500.0}, " %g K"),
    classids.CORONA_GREEN_MAGENTA_TINT: _Class("Green-Magenta Tint", 1004, {891: 0.0}, " %g"),
    classids.CORONA_CONTRAST: _Class("Contrast", 1000, {339: 1.0}, " %g"),
    classids.CORONA_SATURATION: _Class("Saturation", 1007, {348: 0.0}, " %g"),
    classids.CORONA_ACES_OT: _Class("ACES OT", 1019, {20002: 1.0}, " (opacity %g)"),
    classids.CORONA_REINHARD: _Class("Reinhard", 1006, {332: None}, " (highlight compression %g)"),
    classids.CORONA_FILMIC: _Class("Filmic", 1003, {346: None, 347: None},
                                   " (highlight compression %g, rich shadows %g)"),
}
_EXPOSURES = (classids.CORONA_SIMPLE_EXPOSURE, classids.CORONA_PHOTOGRAPHIC_EXPOSURE)
_Operator = collections.namedtuple("_Operator", "class_id name block")

UNREAD = "Corona's tone mapping cannot be read (%s): its exposure is not imported"
BROKEN = "Corona's tone-mapping operators cannot all be read (%s): its exposure is not imported"
OPERATOR = "Corona's %s cannot be read (%s): not imported"
NO_EXPOSURE = "Corona's exposure is not imported: %s"
CLAMPED = "Corona's exposure (%g stops) is out of Blender's range: %g is used"
UNBUILT = ("the view 3ds Max renders looks through a camera that is not imported, and Corona's Photographic Exposure "
           "may take its values from it (a CoronaCam has its own)")
OVERRIDE = ("the view 3ds Max renders looks through a camera that is not imported: a CoronaCam can override Corona's "
            "tone mapping, which is not read, so the exposure may be another")
NO_VALUES = "its Photographic Exposure (ISO %g, f-number %s, exposure time %s) cannot be computed"
VRAY_CAMERA = ("Corona's Photographic Exposure takes the render settings' ISO, f-stop and shutter speed: whether it "
               "does so under a VRayPhysicalCamera without an exposure of its own was not measured")
LEFT_OUT = "Corona's tone-mapping operators are not imported: %s"
ELSEWHERE = "this Corona does not hold its %s where Corona 12 does"
NO_LINK = "%s does not say which operator is before it"


def read(scene, env, camera=None, unbuilt=False, own=False):
    """(Exposure or None, issues) of a reader Scene and its convert.environment Environment (or None): None unless
    Corona is the current renderer and an exposure operator is on. camera: the values of the scene camera
    (convert.cameras.read_params), None without one; unbuilt: the view 3ds Max renders looks through a camera that is
    not built; own: the scene camera has an exposure of its own, so Corona's is not used and needs no issue."""
    if env is None or env.renderer != classids.CORONA_RENDERER:
        return None, []
    issues = []
    try:
        block = environment._renderer_block(scene, env.renderer_index, environment.CORONA_SLOT,
                                            environment.CORONA_BLOCK)
        if block is None:
            return None, [] if own else [UNREAD % ELSEWHERE % "settings"]
        if not _number(scene, block, ENABLED, "tone mapping switch", issues, BOOL):
            return None, issues
        operators, broken = _chain(scene, _link(block, PIPELINE, ELSEWHERE % "tone-mapping operators"))
    except ChunkError as exc:
        return None, [] if own else issues + [UNREAD % exc]
    if broken is not None and not own:
        issues.append(BROKEN % broken)
    stops, sources, failed, others = 0.0, [], [], []
    for op in operators:
        known = _CLASSES.get(op.class_id)
        name = known.name if known is not None else op.name
        met = []
        try:
            if not _number(scene, op.block, SWITCH, "switch", met, BOOL):
                continue
            if op.class_id == classids.CORONA_PHOTOGRAPHIC_EXPOSURE:
                value = _photographic(scene, block, camera, unbuilt, met)
            elif op.class_id == classids.CORONA_SIMPLE_EXPOSURE:
                value = _number(scene, op.block, 340, "simple exposure", met)
            else:
                values = {} if known is None else {pid: _number(scene, op.block, pid, name.lower(), met)
                                                   for pid in known.values}
                if known is None or any(not _is_default(v, known.values[pid]) for pid, v in values.items()):
                    others.append(name + (known.text % tuple(values.values()) if known is not None else ""))
                    issues.extend(met)
                continue
        except _NoExposure as exc:
            failed.append(NO_EXPOSURE % exc)
            continue
        except ChunkError as exc:
            (failed if op.class_id in _EXPOSURES else issues).append(OPERATOR % (name, exc))
            continue
        stops += value
        sources.append(name)
        if not own:
            issues.extend(met)
    if others:
        issues.append(LEFT_OUT % ", ".join(others))
    if failed or broken is not None:
        return None, issues + ([] if own else failed)
    if not sources:
        return None, issues
    if unbuilt and not own:
        issues.append(OVERRIDE)
    low, high = cameras.EXPOSURE_RANGE
    if not low <= stops <= high:
        clamped = min(high, max(low, stops))
        if not own:
            issues.append(CLAMPED % (stops, clamped))
        stops = clamped
    return Exposure(stops, "Corona's " + " and ".join(sources)), issues


class _NoExposure(Exception):
    """An exposure operator whose stops cannot be computed: why."""


def _is_default(value, default):
    return default is not None and math.isclose(value, default, rel_tol=1e-6, abs_tol=1e-6)


def _number(scene, block, pid, what, issues, kind=FLOAT):
    """The number block holds as parameter pid, at frame 0 (an issue when it is animated); ChunkError when it holds none
    of that type, a damaged one or one that is not finite."""
    p = block.param(pid)
    if p is None or not p.error and p.type != kind:
        raise ChunkError(ELSEWHERE % what)
    if p.error:
        raise ChunkError("the %s: %s" % (what, p.error))
    value = p.values[0]
    if isinstance(value, pblock.Animated):
        i = value.index
        if i is None:
            raise ChunkError("the %s: %s" % (what, environment.NO_CONTROLLER))
        value, met = controllers.parameter_value(scene, i)
        if value is None or isinstance(value, tuple):
            raise ChunkError("the %s: %s" % (what, met[0].reason if met else "a controller of another kind"))
        issues.extend("the %s: %s" % (what, x.reason) for x in met)
        if environment._keys(scene, i) > 1:
            issues.append(environment.ANIMATED % what)
    if not finite(value):
        raise ChunkError("the %s is not a number" % what)
    return value


def _link(block, pid, why):
    """The object index the reference parameter pid of block holds, None for an empty one; ChunkError(why) when it
    cannot be read. An empty one in a block with any issue counts as lost: a damaged entry before it, or an index
    outside the file, reads as empty."""
    p = block.param(pid)
    if p is None or p.error or p.type != TARGET:
        raise ChunkError(why)
    i = p.values[0].index
    if i is None and block.issues:
        raise ChunkError(why)
    return i


def _chain(scene, last):
    """([_Operator], why the walk ended early or None): the chain that ends at object last, the first applied first."""
    found, seen = [], set()

    def ended(why=None):
        return found[::-1], why

    while last is not None:
        if last in seen:
            return ended("%s comes twice" % (scene.entry(last).name or "an operator"))
        if len(found) == MAX_OPERATORS:
            return ended("more than %d operators" % MAX_OPERATORS)
        seen.add(last)
        try:
            entry = scene.entry(last)
            if entry is None or entry.superclass != classids.SC_REF_TARGET:
                raise ChunkError("object %d is no operator" % last)
            name, refs = entry.name or "an operator without a name", scene.refs(last)
            i = refs.get(0)
            if i is None or not scene.is_a(i, classids.SC_PARAMETER_BLOCK2, classids.PARAM_BLOCK2):
                raise ChunkError("%s has no parameter block" % name)
            block = pblock.ParamBlock2.from_chunk(scene.chunk(i), scene.refs(i), refs, len(scene),
                                                  (entry.superclass, entry.class_id))
            found.append(_Operator(entry.class_id, name, block))
            last = _link(block, PREVIOUS, NO_LINK % name)
        except ChunkError as exc:
            return ended(exc)
    return ended()


def _photographic(scene, block, camera, unbuilt, issues):
    """The stops of Photographic Exposure under the scene camera's values, the renderer's block its own."""
    if unbuilt:
        raise _NoExposure(UNBUILT)
    iso = _number(scene, block, ISO, "ISO", issues)
    if camera is not None and camera[cameras.CLASS] == cameras.PHYSICAL:
        n, time = camera["exposure_f_number"], camera["exposure_time"]
    else:
        n, shutter = (_number(scene, block, pid, what, issues) for pid, what in (
            (F_STOP, "f-stop"), (SHUTTER, "shutter speed")))
        time = 1.0 / shutter if shutter > 0 else None
        if camera is not None and camera[cameras.CLASS] == cameras.VRAY:
            issues.append(VRAY_CAMERA)
    if n is None or time is None or not all(finite(x) and x > 0 for x in (iso, n, time)):
        raise _NoExposure(NO_VALUES % (iso, "not known" if n is None else "%g" % n,
                                       "not known" if time is None else "%g s" % time))
    return math.log2(PHOTOGRAPHIC) + math.log2(iso) + math.log2(time) - 2.0 * math.log2(n)
