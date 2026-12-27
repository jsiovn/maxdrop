# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""What the parity tests share (test_materials.py: the material graph; test_scene_parity.py: lights, cameras, the
environment, the renderer): the reader loaded without Blender, a fixture's 3ds Max oracle (docs/ORACLE.md) and
Parity, which compares parameter blocks with it value by value."""
import importlib
import json
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOLERANCE = 1e-5  # relative above 1: the oracle prints 6 significant digits
REFERENCE_TARGET = 18  # the parameter type of a reference to any object
EXPOSURE_CONTROL_SLOT = 11  # RenderEnvironment's reference of the exposure control
CORONA_PIPELINE, NEXT_OPERATOR = 390, 10001  # the renderer's last tone operator (block 0); the one before an operator

_PKG = "maxdrop_convert_test"  # the package the convert tests make: maxdrop/__init__.py (bpy) never runs
if _PKG not in sys.modules:
    _pkg = types.ModuleType(_PKG)
    _pkg.__path__ = [os.path.join(ROOT, "maxdrop")]
    sys.modules[_PKG] = _pkg
cfb = importlib.import_module(_PKG + ".reader.cfb")
chunks = importlib.import_module(_PKG + ".reader.chunks")
classdir = importlib.import_module(_PKG + ".reader.classdir")
classids = importlib.import_module(_PKG + ".reader.classids")
scene = importlib.import_module(_PKG + ".reader.scene")
pblock = importlib.import_module(_PKG + ".reader.pblock")
materials = importlib.import_module(_PKG + ".reader.materials")
owner_slots = importlib.import_module(_PKG + ".reader.owner_slots")
assets = importlib.import_module(_PKG + ".reader.assets")
controllers = importlib.import_module(_PKG + ".reader.controllers")
pathnames = importlib.import_module(_PKG + ".pathnames")
ChunkError = chunks.ChunkError
CORONA_RENDERER = classdir.ClassId(0x62A85DCC, 0x523C3604)


def _oracle(path):
    with open(path[:-len(".max")] + ".oracle.json", encoding="ascii") as f:
        return json.load(f)


def _cid(hex_pair):
    return tuple(int(h, 16) for h in hex_pair)


def _key(entry):
    return _cid(entry["class_id"]), entry["name"]


def _saved_value(chunk):
    """A Bezier Float's or Bezier Color's saved value (0x2501, directly or inside 0x7127): a float or a tuple."""
    holder = chunk.first(0x7127) or chunk
    value = holder.first(0x2501)
    if value is None:
        raise AssertionError("controller at %d without a saved value (0x2501)" % chunk.offset)
    floats = value.unpack("<%df" % (value.payload_size // 4))
    return floats[0] if len(floats) == 1 else floats


def environment(scene_):
    """The object index of the scene's RenderEnvironment: its reference 0 the renderer, 5 the environment map."""
    return next(i for i in range(len(scene_)) if scene_.is_a(i, classids.SC_RENDER_ENVIRONMENT,
                                                            classids.RENDER_ENVIRONMENT))


def own_blocks(scene_, i):
    """({reference slot: ParamBlock2}, {reference slot: ParamBlock}) of object i, a light, camera, renderer or tone
    operator; a block that cannot be read raises."""
    entry, refs = scene_.entry(i), scene_.refs(i)
    blocks, legacy = {}, {}
    for slot, target in refs.items():
        block = scene_.entry(target)  # None: a modifier stack (a mesh light's own mesh)
        superclass = None if block is None else block.superclass
        if superclass == classids.SC_PARAMETER_BLOCK2:
            blocks[slot] = pblock.ParamBlock2.from_chunk(scene_.chunk(target), scene_.refs(target), refs, len(scene_),
                                                         (entry.superclass, entry.class_id))
        elif superclass == classids.SC_PARAMETER_BLOCK:
            legacy[slot] = pblock.ParamBlock.from_chunk(scene_.chunk(target))
    return blocks, legacy


def tone_operators(scene_, renderer):
    """The object indices of a Corona renderer's tone-mapping operators, the last one first; none for another."""
    if scene_.entry(renderer).class_id != CORONA_RENDERER:
        return []
    out = []
    held = next(b for b in own_blocks(scene_, renderer)[0].values() if b.block_id == 0).param(CORONA_PIPELINE)
    while held is not None and held.base_type == REFERENCE_TARGET and held.values[0].index is not None:
        i = held.values[0].index
        if i in out:
            raise AssertionError("tone operator %d comes twice in the chain" % i)
        out.append(i)
        held = next((b.param(NEXT_OPERATOR) for b in own_blocks(scene_, i)[0].values() if NEXT_OPERATOR in b), None)
    return out


# {fixture: maps of its oracle the reader does not reach}: a Gradient Ramp flag's map, held below its JData objects
UNREACHED = {"procedurals_more": {"FixtureRampFlagMap"}}
# {(superclass, class) of a map without a line in reader/owner_slots.py: its coords parameter}: Speckle, Smoke, Splat,
# Stucco, VRayEdgesTex. The reader names no target where the file stores -1; test_materials_coords.py counts how often
UNNAMED_COORDS = {(classids.SC_TEXMAP, cid): pid for cid, pid in (
    ((0x62C32B8A, 0), 7), ((0x0A845E7C, 0), 10), ((0x090B04F9, 0), 9), ((0x09312FBE, 0), 9),
    ((0x275B64B5, 0x10D60363), 1))}


def graph_roots(scene_, oracle):
    """Where the oracle's material graph starts, read from the file: the node materials, the environment map, the
    maps the exposure control's, the lights' and the cameras' blocks hold, those of the renderer parameters the oracle
    lists and of Corona's tone-mapping operators."""
    roots = [scene_.node(i).material for i in scene_.walk()]
    env = scene_.refs(environment(scene_))
    roots.append(env.get(5))

    def held(i, ids=None):  # ids: {block id: parameter ids}, all without it
        for _slot, block in sorted(own_blocks(scene_, i)[0].items()):
            for p in block:
                if p.base_type in (pblock.MATERIAL, pblock.TEXMAP) and (ids is None or
                                                                        p.id in ids.get(block.block_id, ())):
                    roots.extend(v.index for v in p.values)

    if EXPOSURE_CONTROL_SLOT in env:
        held(env[EXPOSURE_CONTROL_SLOT])
    for i in scene_.walk():
        obj = scene_.node(i).object
        entry = scene_.entry(obj)  # None: a modifier stack
        if entry is not None and entry.superclass in (classids.SC_LIGHT, classids.SC_CAMERA):
            held(obj)
    held(env[0], {b["block_id"]: {p["id"] for p in b["params"]} for b in oracle["renderer"]["blocks"]})
    for i in tone_operators(scene_, env[0]):
        held(i)
    return roots


class Parity:
    """Compares what the reader finds in one fixture with its oracle, block by block, and counts what it compared:
    graph the reader's MaterialGraph, oracle_graph the oracle's material_graph, by_key {_key(entry): object index}.
    files: the fixture's AssetTable, to compare file names (skipped without it). known: {(owner's
    superclass, its ClassId, block id, parameter id): (the saved number, None when the file holds none; why 3ds Max
    answers something else)}: exactly that saved number is skipped, exactly that absence counts as not stored, and
    used names the entries met."""

    def __init__(self, case, graph, oracle_graph, by_key, scene_, files=None, known=None):
        self.case, self.graph, self.oracle_graph, self.by_key, self.scene = case, graph, oracle_graph, by_key, scene_
        self.files, self.known, self.used = files, known or {}, set()
        self.compared, self.skipped, self.not_stored, self.animated = 0, 0, 0, 0

    def counts(self):
        return self.compared, self.skipped, self.not_stored

    def controller(self, ours, theirs, block_index, what):
        """An animated parameter: the controller the reader names is the block reference the oracle found it at,
        of the oracle's class, and its saved value is the oracle's value at frame 0."""
        self.case.assertIsInstance(ours, pblock.Animated, what)
        self.case.assertIsNotNone(ours.index, what)
        self.case.assertEqual(ours.index, self.scene.refs(block_index).get(theirs["slot"]), what + ": slot")
        self.case.assertEqual(tuple(self.scene.entry(ours.index).class_id), _cid(theirs["class_id"]), what)
        saved = _saved_value(self.scene.chunk(ours.index))
        if isinstance(theirs["value"], list):
            self.case.assertEqual(len(saved), len(theirs["value"]), what)
            for k, (a, b) in enumerate(zip(saved, theirs["value"])):
                self.number(a, b, "%s saved[%d]" % (what, k))
        else:
            self.number(saved, theirs["value"], what + " saved")
        self.animated += 1

    def number(self, ours, theirs, what):
        self.case.assertIsInstance(ours, (int, float), what)
        self.case.assertLessEqual(abs(ours - theirs), TOLERANCE * max(1.0, abs(theirs)), what)
        self.compared += 1

    def value(self, base, ours, theirs, what):
        self.case.assertNotIsInstance(ours, pblock.Animated, what)  # the oracle names no controller here
        if base in pblock.FLOAT_TYPES:
            self.number(ours, theirs, what)
        elif base in pblock.INT_TYPES:
            self.case.assertEqual(ours, theirs, what)
            self.compared += 1
        elif base in pblock.VECTOR_SIZES:
            self.case.assertEqual(len(ours), len(theirs), what)
            for k, (a, b) in enumerate(zip(ours, theirs)):
                self.number(a, b, "%s[%d]" % (what, k))
        elif base == pblock.STRING:
            if ours is None and theirs is not None:  # computed when asked (Standard's shaderByName), saved as none
                self.skipped += 1
                return
            self.case.assertEqual(ours, theirs, what)
            self.compared += 1
        elif base in (pblock.MATERIAL, pblock.TEXMAP):
            self.case.assertIsInstance(ours, pblock.Reference, what)
            want = None if theirs is None else self.by_key[_key(self.oracle_graph[theirs])]
            self.case.assertEqual(ours.index, want, what)
            self.compared += 1
        elif base == REFERENCE_TARGET:
            self.case.assertIsInstance(ours, pblock.Reference, what)
            self.target(ours.index, theirs, what)
        elif base == pblock.FILENAME and self.files is not None:
            entry = self.files.entry(ours)
            self.case.assertEqual(entry is None, not theirs, what)
            if entry is not None:
                self.case.assertEqual(pathnames.base_name(entry.path), theirs, what)
            self.compared += 1
        else:  # nodes and bitmaps: null in the oracle
            self.skipped += 1

    def target(self, ours, theirs, what):
        """A reference target: the object of a graph entry's index, else an object of the target's class."""
        if theirs is None or isinstance(theirs, int):
            self.case.assertEqual(ours, None if theirs is None else self.by_key[_key(self.oracle_graph[theirs])], what)
        else:
            self.case.assertIsNotNone(ours, what)
            entry = self.scene.entry(ours)
            self.case.assertEqual((entry.superclass, tuple(entry.class_id)),
                                  (theirs["superclass"], _cid(theirs["class_id"])), what)
        self.compared += 1

    def channels(self, owner, oracle_block):
        """A Standard material's block 3 against its Texmaps object (reader.materials.standard_maps): 3ds Max answers
        mapEnables (0), maps (1) and mapAmounts (2) from it: maps and switches compared at every channel, amounts at
        those holding a map (an empty channel's amount is never used: 3ds Max 2020 answers the table's for an empty
        Multi-Layer bump, 17, while the Texmaps object keeps 0.3 there). Returns those answers, {pid: list}, for
        stale()."""
        params = {p["id"]: p["value"] for p in oracle_block["params"]}
        std = materials.standard_maps(self.scene, self.graph.get(owner))
        self.case.assertIsNotNone(std, "Standard material %d: its Texmaps object" % owner)
        for k, (on, ref, amount) in enumerate(zip(params[0], params[1], params[2])):
            what = "Standard material %d channel %d" % (owner, k)
            index, ours_on, ours_amount = std.channel(k)
            want = None if ref is None else self.by_key[_key(self.oracle_graph[ref])]
            self.case.assertEqual(index, want, what + " map")
            self.case.assertEqual(ours_on, bool(on), what + " on")
            self.compared += 2
            if ref is not None:
                self.number(ours_amount, amount, what + " amount")
        return params

    def stale(self, owner, oracle_block):
        """skip(pid, k, ours): whether a value of this block is one the file keeps stale while 3ds Max computes its
        own (standard_shaders, standard_maps):
        - a Standard material's block 3 mapEnables, maps and mapAmounts: the tables keep the channel layout the
          material was created with (Blinn's: bump 0.3 at slot 8) where nothing was set after the shader switch,
          and a map set before it at its Blinn channel, while 3ds Max answers its shader's (Anisotropic: 0.3 at
          slot 11) from the Texmaps object. A table value that differs from 3ds Max's is skipped once channels()
          has found the Texmaps object's value equal to 3ds Max's (standard_maps FixtureMapsUnsetAmounts,
          FixtureMapsSwitchedAfter).
        - a Physical Material's mapM0 ... mapM20 (block 0, 250-270): saved empty, 3ds Max answers the map of
          parameter id - 150 (mapM1 = base_color_map).
        - the coords of a class of UNNAMED_COORDS the file names no target for."""
        entry = self.scene.entry(owner)
        params = {p["id"]: p["value"] for p in oracle_block["params"]}
        if entry is None or entry.superclass != classids.SC_MATERIAL:
            coords = None if entry is None else UNNAMED_COORDS.get((entry.superclass, tuple(entry.class_id)))
            return lambda pid, k, ours: pid == coords and ours.index is None
        if entry.class_id == classids.STANDARD_MTL and oracle_block["block_id"] == 3:
            answers = self.channels(owner, oracle_block)

            def differs(pid, k, ours):
                want = answers[pid][k]
                if pid == 1:
                    return getattr(ours, "index", None) != (None if want is None else
                                                            self.by_key[_key(self.oracle_graph[want])])
                return abs(float(ours) - float(want)) > TOLERANCE
            return lambda pid, k, ours: pid in (0, 1, 2) and differs(pid, k, ours)
        if entry.class_id == classids.PHYSICAL_MTL and oracle_block["block_id"] == 0:
            return lambda pid, k, ours: (250 <= pid <= 270 and isinstance(ours, pblock.Reference)
                                         and ours.index is None and params.get(pid) is not None
                                         and params.get(pid) == params.get(pid - 150))
        return lambda pid, k, ours: False

    def blocks(self, oracle_blocks, blocks, legacy, owner, where, partial=False, text=True):
        """partial: the oracle holds only some of the blocks' parameters (a renderer's); text=False: all but strings
        and file names (a tone operator's)."""
        for b in oracle_blocks:
            if b["kind"] == "pb2":
                ours = blocks.get(b["ref"])
                animated = {(c["id"], c["tab"]): c for c in b["controllers"]}
                block_index = self.scene.refs(owner).get(b["ref"])
                self.case.assertIsNotNone(ours, "%s: ParamBlock2 at slot %d" % (where, b["ref"]))
                self.case.assertEqual(ours.block_id, b["block_id"], where)
                self.case.assertEqual(ours.issues, (), where)  # also: as many entries as the header announces
                held = {p.id for p in ours if text or p.base_type not in (pblock.STRING, pblock.FILENAME)}
                self.case.assertTrue(partial or held <= {p["id"] for p in b["params"]}, where)
                skip = self.stale(owner, b)
                entry = self.scene.entry(owner)
                for p in b["params"]:
                    what = "%s block %d param %d %s" % (where, b["block_id"], p["id"], p["name"])
                    rp = ours.param(p["id"])
                    key = (entry.superclass, tuple(entry.class_id), b["block_id"], p["id"])
                    saved = self.known[key][0] if key in self.known else None
                    if rp is None:  # transient (mostly), a block that saves nothing (Standard's dynamics) or an
                        # empty table (Composite's unnamed parameters 0, 2 and 4); Corona names its obsolete
                        # parameters (P_OBSOLETE, never saved) "removedParam"
                        empty = p["type"] & pblock.TABLE and p["value"] == []
                        obsolete = p["name"] == "removedParam"
                        if key in self.known and saved is None:
                            self.used.add(key)
                        else:
                            self.case.assertTrue(p["transient"] or len(ours) == 0 or empty or obsolete,
                                                 what + ": not stored")
                        self.not_stored += 1
                        continue
                    if p["transient"]:  # an alias saved anyway (VRayBlendMtl coatMtl_0, blend_0): Max computes it
                        self.skipped += 1  # from the table, the saved value is stale and a reference slot empty
                        continue
                    self.case.assertEqual(rp.type, p["type"], what)
                    self.case.assertIsNone(rp.error, what)
                    base = p["type"] & ~pblock.TABLE
                    values = rp.values if rp.table else rp.values[:1]
                    theirs = p["value"] if rp.table else [p["value"]]
                    self.case.assertEqual(len(values), len(theirs), what)
                    for k, (a, t) in enumerate(zip(values, theirs)):
                        at = "%s[%d]" % (what, k) if rp.table else what
                        if skip(p["id"], k, a):
                            self.skipped += 1
                        elif (p["id"], k) in animated:
                            self.controller(a, animated[(p["id"], k)], block_index, at)
                        elif saved is not None and abs(a - saved) <= TOLERANCE * max(1.0, abs(saved)):
                            self.skipped += 1
                            self.used.add(key)
                        else:
                            self.value(base, a, t, at)
            else:
                ours = legacy.get(b["ref"])
                self.case.assertIsNotNone(ours, "%s: ParamBlock at slot %d" % (where, b["ref"]))
                self.case.assertEqual(ours.issues, (), where)
                self.case.assertEqual(ours.indices(), [p["index"] for p in b["params"]], where)
                for p in b["params"]:
                    what = "%s old block param %d" % (where, p["index"])
                    self.case.assertEqual(ours.type(p["index"]), p["type"], what)
                    self.value({0: 0, 1: 1, 2: 2, 3: 3, 4: 4}[p["type"]], ours.get(p["index"]), p["value"], what)
