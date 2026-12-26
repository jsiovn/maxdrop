# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""_Displacement: a material's displacement as a Displacement node on its Material Output, and the method it is drawn
with."""
import traceback

import bpy

from ...convert import texmaps as tx
from ...convert.materials import OBJECT
from ...convert.report import BUMPED, MOVED, SKIPPED
from .. import displace
from .sockets import FLOAT

OUTPUT = "Displacement"  # the Material Output's input, the Displacement node's output
EVEN_SCALE = 0.1  # how far from 1 a user's scale may be for BOTH: Cycles multiplies the relief's shading by it

ISSUE = "displacement: %s"
NOT_LOADED = "its image file does not load (%s): not converted"
NO_HEIGHT = "its map gives no height: not converted"
NO_SOCKET = "this Blender has no socket for it: not converted"
NOT_MADE = "not converted (%s: %s)"
COARSE = ("shown as shading only (bump): the mesh is too coarse for it, it moves the surface by up to %.4g m and the mean "
          "edge is %.4g m")
SCALED = ("shown as shading only (bump): its objects are scaled by %.4g to %.4g, which Cycles would multiply the relief's "
          "shading by")
NO_UVS = ("shown as shading only (bump): an object that has it has no UV map for its map channel %s, so the map would move "
          "it by one arbitrary length")
NO_MESH = "shown as shading only (bump): no object with a mesh to measure it by"


def _bumps(d):
    """Why a convert.materials.Displacement is drawn as shading only, None when it moves the surface: a uniform one
    always does; a relief on meshes that have its UV maps and edges as long as its move, on objects at their own size
    (docs/FORMAT.md, "Blender's displacement, measured")."""
    if d.uniform:
        return None
    if d.users is None:
        return NO_MESH
    if d.users.unmapped:
        return NO_UVS % ", ".join(map(str, d.users.unmapped))
    if not d.users.largest <= d.users.edge:
        return COARSE % (d.users.largest, d.users.edge)
    low, high = d.users.scales
    if not 1.0 - EVEN_SCALE <= low <= high <= 1.0 + EVEN_SCALE:
        return SCALED % (low, high)
    return None


class _Displacement:
    """The Displacement output: part of _Tree."""

    def displacement(self, d, out):
        """Displacement d of the IR on Material Output out, counted in the builder; a line where it is bump only or
        left out. A failure in here costs the displacement, never the material."""
        if d.low == d.high == 0.0:
            return
        bumps, before = _bumps(d), {n.name for n in self.nodes}
        try:
            left_out = self.displaced(d, out, 'BUMP' if bumps else 'BOTH')
        except Exception as e:
            print("MaxDrop: displacement of %s not built:\n%s" % (self.label, traceback.format_exc()), end="")
            left_out = NOT_MADE % (type(e).__name__, e)
        if left_out:
            for n in [n for n in self.nodes if n.name not in before]:
                self.nodes.remove(n)
        why = left_out or bumps
        if why:
            self.builder.issue(self.label, ISSUE % why)
        self.builder.displacements[SKIPPED if left_out else BUMPED if bumps else MOVED] += 1

    def displaced(self, d, out, method):
        """Link d to out through a Displacement node, which moves by (Height - Midlevel) x Scale, and set the method;
        why there is none, or None."""
        root = None if d.uniform else self.ir.textures["displacement"].root
        lost = sorted({x.name for x in tx.images(root) if not self.loads(x)}) if root is not None else ()
        if lost:
            return NOT_LOADED % ", ".join(lost)
        self.start_row()
        node = self.node("ShaderNodeDisplacement", -1)
        target, source = out.inputs.get(OUTPUT), node.outputs.get(OUTPUT)
        sockets = [node.inputs.get(name) for name in ("Height", "Midlevel", "Scale")]
        if None in (target, source, *sockets):
            return NO_SOCKET
        if root is None:
            values = d.low, 0.0, 1.0
        else:
            height = self.height(root, d.clamp)
            if height is None:
                return NO_HEIGHT
            scale = d.high - d.low
            values = height, 0.0 - d.low / scale, scale  # not -0.0
        for socket, value in zip(sockets, values):
            self.feed(socket, value)
        node.space = 'OBJECT' if d.space == OBJECT else 'WORLD'
        displace.set_method(self.material, method)
        self.links.new(source, target)
        return None

    def height(self, root, clamp):
        """The node output that gives a map's value, cut to 0..1 with clamp; None when no node does."""
        value = self.graph(root, FLOAT, 1 if clamp else 0)
        if not isinstance(value, bpy.types.NodeSocket):
            return None
        if not clamp:
            return value
        node = self.node("ShaderNodeClamp", 0)
        self.links.new(value, node.inputs["Value"])
        return node.outputs["Result"]

    def loads(self, img):
        """Whether the file of a texmaps.Image holds pixels. It is decoded for that: Blender draws one it cannot read in
        magenta, which would move the surface by two thirds of the height."""
        image = self.builder.image(img, self.label)
        return image is not None and image.size[0] > 0
