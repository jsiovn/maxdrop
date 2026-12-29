# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The import report: what an import read and built, and what it did not convert, as text for the user.

    rep = gather(desc, source="scene.max", objects_built=n, meshes_built=m, dropped_uv_layers=k, pack=result)
    add_materials(rep, len(built.materials), builder.classes, conv.stats, tex.stats, index.report,
                  sockets=builder.sockets_skipped, blender=bpy.app.version_string,
                  swatches=conv.swatches, build_issues=builder.issues())   # when materials were made
    rep.text()                          # the whole report, lines joined with "\n"
    rep.summary()                       # (level, line): "INFO" when nothing was approximated or left out, else
                                        # "WARNING"; the material problems named apart from the other issues
    run_text([rep, ...], failed)        # a run of several files: every report, then the files not imported

Modifiers have three outcomes, counted per class once per node whose stack holds one: applied (baked into the
mesh), converted (to a Blender modifier) and ignored (the object arrives as evaluated below it, a "not applied"
left out). A modifier passed (a Skin or Morpher, which changes nothing at rest) is not applied either, while those
above it may be applied or converted: its own effect is what is ignored. gather() counts each node's applied,
converted and modifiers (not applied) under the three; rep.add_modifiers(outcome, class names) counts one node's
modifiers under an outcome.

desc is a convert.scene.SceneDescription. The counts of what build/ made default to the description's own. pack is
the result of maxdrop.intake.archive.unpack() when the import started from a scene pack (read by attribute, so
this module never imports the intake package), and pack_name the archive's file name: its block comes first.
add_materials takes the counters of convert.materials (MaterialConverter.stats), convert.texmaps
(TexmapConverter.stats), the texture lookup (convert.textures.TextureReport), build.materials and the scene's
swatch rule (convert.colors.Swatches: its line, and its note as an issue when the file did not say), all read by
attribute. The blocks follow the order of the log of the 3ds Max -> FBX exporter these rules come from: the scene,
the materials, the textures. A texture not found in a scene just unpacked from a pack says whether the archive
held a file of that name and why it was not written: that tells an archive at fault from the lookup.
rep.world names what became the scene's World (world_line: each source with the rays it feeds, and the World it
replaced), a line of its own: not an issue.

The report names nodes and files of the user's scene: it is shown to the user and never written into the
repository. Lists are cut after MAX_LISTED entries. No bpy.
"""
import collections
import os

from .. import pathnames
from ..reader import controllers
from . import environment, lights, proxies, textures

MAX_LISTED = 50
APPLIED, CONVERTED, IGNORED = "applied", "converted", "ignored"
LEVEL_INFO, LEVEL_WARNING = "INFO", "WARNING"
GEOMETRY = "geometry: "
SCENE = "scene"  # the label of an issue of the whole scene (index None)
NO_RENDER_SIZE = "not stored, Blender's kept"
NOT_APPLIED = " (not applied: the file has no camera)"
NO_STOPS = " (not applied: it adds no stops, and the file has no camera)"
EARLIER_EXPOSURE = " (not applied: %s, imported before it, gave the scene camera or the exposure)"
OWN_EXPOSURE = " (its own, in place of %s)"  # the scene camera's, over that of Corona's tone mapping
MOVED, BUMPED, SKIPPED = "moved", "bumped", "skipped"  # what became of a material's displacement: Report.displacements
UNKNOWN_CONTROLLER = "transform: " + controllers.UNKNOWN_CLASS  # convert.scene's wording of that issue


class Report:
    """Counters and lists of one import. issues, geometry_errors and material_issues are [(label, reason)]: a node,
    a material or map object ("object <index>"), a Blender material or a scene-level label ("scene", "environment",
    "color swatches"). materials_built is None when the import made no materials."""
    __slots__ = ("source", "unit", "meters", "nodes", "objects_built", "meshes_built", "curves_built",
                 "lights_built", "cameras_built", "scene_camera", "scene_camera_note", "render_size", "layers",
                 "hidden_layers", "selection_sets", "hidden", "unrenderable", "frozen", "groups", "placeholders",
                 "unknown_controllers", "modifiers",
                 "modifiers_applied", "modifiers_converted",
                 "dropped_uv_layers", "unknown_controller_nodes", "geometry_errors", "issues", "pack", "pack_name",
                 "materials_built", "materials", "wrappers", "grey_materials", "undisplaced", "displacements", "maps_peeled", "maps_unsupported",
                 "maps_approximated",
                 "sockets_skipped", "blender", "textures_found", "textures_missing", "texture_search_stopped",
                 "proxies_missing", "particle_flow",
                 "material_issues", "swatches", "world", "exposure", "exposure_source", "exposure_others")

    def __init__(self, source=""):
        self.source, self.unit, self.meters = source, None, 1.0
        self.nodes = self.objects_built = self.meshes_built = self.layers = self.hidden_layers = 0
        self.curves_built = self.lights_built = self.cameras_built = self.selection_sets = 0
        self.scene_camera = self.render_size = None  # the scene camera's name; "W x H" or NO_RENDER_SIZE
        self.scene_camera_note = None  # why the scene camera is the first one, when that is no issue
        self.exposure = None  # the scene's view exposure (stops): the scene camera's, else Corona's (view_exposure)
        self.exposure_source = ""  # whose it is, an exposure control's or Corona's, and that it is not applied
        self.exposure_others = []  # [(camera name, its exposure or None)] of the cameras whose exposure differs
        self.hidden = self.unrenderable = self.frozen = self.groups = self.dropped_uv_layers = 0
        self.unknown_controller_nodes = 0  # their issues, listed by class in unknown_controllers instead
        self.placeholders = collections.Counter()
        self.particle_flow = collections.Counter()  # class name -> nodes of a Particle Flow, read and not placed
        self.unknown_controllers = collections.Counter()
        self.modifiers = collections.Counter()  # class name -> nodes whose stack holds it, ignored (not applied)
        self.modifiers_applied = collections.Counter()  # class name -> nodes, baked into the mesh
        self.modifiers_converted = collections.Counter()  # class name -> nodes, as a Blender modifier
        self.geometry_errors, self.issues = [], []
        self.pack, self.pack_name = None, ""
        self.materials_built, self.blender = None, ""
        self.materials = collections.Counter()  # class name -> materials converted by its rule
        self.wrappers = collections.Counter()  # class name -> wrapper objects peeled
        self.grey_materials = collections.Counter()  # class name -> materials without a rule, made grey
        # reason -> {class name: materials whose displacement map does not count for it}
        self.undisplaced = collections.defaultdict(collections.Counter)
        self.displacements = collections.Counter()  # MOVED, BUMPED or SKIPPED -> materials; the last two have a line each
        self.maps_peeled = collections.Counter()  # class name -> map objects peeled to the map below
        self.maps_unsupported = collections.Counter()  # class name -> map objects without a usable map below
        self.maps_approximated = collections.Counter()  # class name -> map objects drawn approximately
        self.sockets_skipped = collections.Counter()  # Principled input name -> materials that needed it
        self.textures_found = []  # [(lookup rule name, files found)] in lookup order
        self.textures_missing, self.texture_search_stopped, self.material_issues = [], [], []
        self.proxies_missing = []  # a file name per issue that says so (its placeholder is what is left out)
        self.swatches = ""  # how color swatches were made linear (the scene's gamma)
        self.world = ""  # what the scene's World is now, and the World it replaced (world_line)

    def add_modifiers(self, outcome, class_names):
        """Count one node's modifiers under outcome (APPLIED, CONVERTED or IGNORED): each class once."""
        counter = {APPLIED: self.modifiers_applied, CONVERTED: self.modifiers_converted,
                   IGNORED: self.modifiers}[outcome]
        counter.update(set(class_names))

    @property
    def approximated(self):
        """How many things were converted only in part: wrappers peeled to a sub-material, maps to the map below,
        procedural maps drawn approximately."""
        return sum(self.wrappers.values()) + sum(self.maps_peeled.values()) + sum(self.maps_approximated.values())

    @property
    def material_problems(self):
        """The problems of the materials (part of left_out): materials without a rule, displacement maps not used, maps
        without a usable map below, Principled inputs this Blender lacks (per material) and the material issues of the
        converters and the builder. The swatch rule's note is not one: it is about the whole scene, an other issue."""
        return (sum(self.grey_materials.values()) + sum(self.maps_unsupported.values())
                + sum(self.sockets_skipped.values()) + sum(sum(c.values()) for c in self.undisplaced.values())
                + len(self.material_issues))

    @property
    def left_out(self):
        """How many things were not converted: placeholders (a proxy whose file was not found is one, its issue adds
        nothing), Particle Flow nodes not placed, nodes with modifiers not applied, texture files not found, and the
        issues (_problems)."""
        return (sum(self.placeholders.values()) + sum(self.particle_flow.values()) + sum(self.modifiers.values())
                + len(self.textures_missing) + self._problems())

    def _problems(self):
        """UV channels without room, unknown controllers, geometry errors, other issues but those of proxy files not
        found, and the material problems."""
        return (len(self.geometry_errors) + len(self.issues) - len(self.proxies_missing) + self.dropped_uv_layers
                + self.unknown_controller_nodes + self.material_problems)

    def summary(self):
        """(level, one line) for the operator's report."""
        name = self.source or "the scene"
        built = "%s, %s" % (_plural(self.objects_built, "object"), _plural(self.meshes_built, "mesh", "meshes"))
        if self.curves_built:
            built += ", " + _plural(self.curves_built, "curve")
        if self.materials_built is not None:
            built += ", " + _plural(self.materials_built, "material")
        if not self.left_out and not self.approximated:
            return LEVEL_INFO, "Imported %s: %s, nothing left out." % (name, built)
        parts = []
        if self.placeholders:
            parts.append(_plural(sum(self.placeholders.values()), "placeholder"))
        if self.particle_flow:
            parts.append(_plural(sum(self.particle_flow.values()), "Particle Flow node") + " not placed")
        if self.modifiers:
            parts.append(_plural(sum(self.modifiers.values()), "modifier") + " not applied")
        if self.textures_missing:
            parts.append(_plural(len(self.textures_missing), "texture") + " missing")
        if self.approximated:
            parts.append("%d approximated" % self.approximated)
        materials = self.material_problems
        if materials:
            parts.append(_plural(materials, "material problem"))
        others = self._problems() - materials
        if others:
            parts.append(_plural(others, "issue"))
        return LEVEL_WARNING, "Imported %s: %s; %s. See the text MaxDrop Report." % (name, built, ", ".join(parts))

    def text(self):
        lines = ["MaxDrop import report: %s" % (self.source or "the scene")]
        if self.pack is not None:
            lines += _pack_lines(self.pack, self.pack_name)
        if self.unit is not None:
            lines.append("Units: %s (%g m per unit)" % (self.unit, self.meters))
        else:
            lines.append("Units: not stated in the file, %g m per unit" % self.meters)
        lines.append("Nodes read: %d" % self.nodes)
        lines.append("Objects built: %d, meshes: %d" % (self.objects_built, self.meshes_built)
                     + (", curves: %d" % self.curves_built if self.curves_built else "")
                     + (", lights: %d" % self.lights_built if self.lights_built else "")
                     + (", cameras: %d" % self.cameras_built if self.cameras_built else ""))
        if self.render_size is not None or self.scene_camera is not None or self.exposure is not None:
            lines.append("Render size: %s; scene camera: %s" % (self.render_size or NO_RENDER_SIZE,
                                                                self.scene_camera or "none")
                         + (", " + self.scene_camera_note if self.scene_camera_note else "")
                         + ("; exposure: " + _stops(self.exposure) + self.exposure_source
                            if self.exposure is not None else "")
                         + ("; other cameras' exposures, not applied: " + _names(
                             ["%s %s" % (n, _stops(e)) for n, e in self.exposure_others])
                            if self.exposure_others else ""))
        if self.world:
            lines.append("World: " + self.world)
        lines.append("Layers: %d (%d hidden)" % (self.layers, self.hidden_layers))
        if self.selection_sets:
            lines.append("Selection sets: %d" % self.selection_sets)
        lines.append("Objects hidden: %d, not renderable: %d, frozen: %d" % (self.hidden, self.unrenderable,
                                                                             self.frozen))
        lines.append("Groups: %d" % self.groups)
        if self.modifiers_applied:
            lines.append("Modifiers applied (baked into the mesh), nodes by class: " + _counts(self.modifiers_applied))
        if self.modifiers_converted:
            lines.append("Modifiers converted to a Blender modifier, nodes by class: "
                         + _counts(self.modifiers_converted))
        if self.materials_built is not None:
            lines.append("Materials built: %d" % self.materials_built
                         + (" (converted by class: %s)" % _counts(self.materials) if self.materials else ""))
        if self.displacements:
            lines.append("Material displacement: %d move the surface, %d show it as bump only, %d skipped" % tuple(
                self.displacements[k] for k in (MOVED, BUMPED, SKIPPED)))
        if self.swatches:
            lines.append(self.swatches)
        if self.textures_found:
            lines.append("Textures found: %d (%s)" % (sum(n for _r, n in self.textures_found), ", ".join(
                "%s %d" % rn for rn in self.textures_found)))
        lines += self.texture_search_stopped
        if self.approximated:
            lines.append("Approximated:")
            if self.wrappers:
                lines.append("  Wrappers peeled to their sub-material, by class: " + _counts(self.wrappers))
            if self.maps_peeled:
                lines.append("  Maps peeled to the map below them, by class: " + _counts(self.maps_peeled))
            if self.maps_approximated:
                lines.append("  Procedural maps drawn approximately, by class: " + _counts(self.maps_approximated))
        if not self.left_out:
            if not self.approximated:
                lines.append("Nothing was left out.")
            return "\n".join(lines)
        if self.material_problems:
            lines.append("Material problems: %d (listed under Not converted)" % self.material_problems)
        lines.append("Not converted:")
        if self.placeholders:
            lines.append("  Placeholders (empties) by class: " + _counts(self.placeholders))
        if self.particle_flow:
            lines.append("  Particle Flow nodes not placed (a flow is not evaluated), by class: "
                         + _counts(self.particle_flow))
        if self.modifiers:
            lines.append("  Modifiers not applied (ignored: the object arrives as evaluated below it), nodes by "
                         "class: " + _counts(self.modifiers))
        if self.unknown_controllers:
            lines.append("  Unknown controllers by class (identity used): " + _counts(self.unknown_controllers))
        if self.dropped_uv_layers:
            lines.append("  UV channels past Blender's limit: %d" % self.dropped_uv_layers)
        if self.grey_materials:
            lines.append("  Material classes without a rule (grey material), by class: " + _counts(self.grey_materials))
        for reason, classes in sorted(self.undisplaced.items()):
            lines.append("  Material displacement not converted (%s), by class: %s" % (reason, _counts(classes)))
        if self.maps_unsupported:
            lines.append("  Map classes without a map below (not used), by class: " + _counts(self.maps_unsupported))
        if self.sockets_skipped:
            lines.append("  Principled inputs not on Blender %s (not set), materials: %s" % (
                self.blender or "this version", _counts(self.sockets_skipped)))
        for title, files in (("Textures", self.textures_missing),
                             ("Proxy files", proxies.names(self.proxies_missing))):
            if files:
                where = _in_pack(self.pack)
                lines.append("  %s not found: %d" % (title, len(files)))
                lines += _listed([name + where(name) for name in files])
        for title, items in (("Geometry errors", self.geometry_errors), ("Material issues", self.material_issues),
                             ("Other issues", self.issues)):
            if items:
                lines.append("  %s: %d" % (title, len(items)))
                lines += _listed(["%s: %s" % item for item in items])
        return "\n".join(lines)


def run_text(reports, failed):
    """The text of a run of several files (or of one with files not imported): each report's text in import order,
    then "Not imported: <line>" for each of failed, a blank line between them."""
    return "\n\n".join([rep.text() for rep in reports] + ["Not imported: " + line for line in failed])


def _listed(items):
    """The lines of a list in the report, indented, cut after MAX_LISTED."""
    lines = ["    " + item for item in items[:MAX_LISTED]]
    if len(items) > MAX_LISTED:
        lines.append("    ... and %d more" % (len(items) - MAX_LISTED))
    return lines


def _in_pack(pack):
    """name -> what the archive held of a texture file of that name; "" for every name when the scene was not
    unpacked just now (only an unpack lists the archive)."""
    if pack is None or getattr(pack, "mode", "") != "unpacked":
        return lambda name: ""
    held = {}  # name key -> note; the first kind that names the file wins
    for path, reason in getattr(pack, "refused", None) or ():
        held.setdefault(_key(path), ": in the archive, refused: %s" % reason)
    for path in getattr(pack, "not_regular", None) or ():
        held.setdefault(_key(path), ": in the archive, not a regular file")
    # a collided name had another copy written beside the scene: only a lookup fault leaves it missing
    for path in getattr(pack, "collided", None) or ():
        held.setdefault(_key(path), ": in the archive more than once, a copy written (not written: %s)" % path)
    skipped = {k.casefold() for k in (getattr(pack, "skipped", None) or {})}

    def where(name):
        note = held.get(_key(name))
        if note:
            return note
        ext = os.path.splitext(name)[1].casefold() or "(no extension)"
        if ext in skipped:
            return ": the archive's %s files were skipped" % ext
        return ": not in the archive"
    return where


def _key(path):
    return textures.name_key(pathnames.base_name(path))


def _plural(n, word, plural=None):
    return "%d %s" % (n, word if n == 1 else (plural or word + "s"))


def _counts(counter):
    items = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))
    shown = ", ".join("%s %d" % (k or "(unnamed class)", v) for k, v in items[:MAX_LISTED])
    if len(items) > MAX_LISTED:
        shown += ", ... and %d more classes" % (len(items) - MAX_LISTED)
    return shown


def _stops(exposure):
    return "none" if exposure is None else "%g" % exposure


def _names(items):
    shown = ", ".join(str(x) for x in items[:MAX_LISTED])
    if len(items) > MAX_LISTED:
        shown += ", ... and %d more" % (len(items) - MAX_LISTED)
    return shown


def _pack_lines(pack, pack_name):
    lines = ["Scene pack: %s" % (pack_name or os.path.basename(getattr(pack, "folder", "") or "") or "(archive)")]
    lines.append("  Pack folder: %s" % getattr(pack, "folder", ""))
    lines.append("  Unpacker: %s" % getattr(pack, "backend", ""))
    mode = getattr(pack, "mode", "")
    if mode == "in_place":
        lines.append("  Files: a copy already in that folder, used in place")
    else:
        lines.append("  Files written: %d, reused from an earlier unpack: %d" % (getattr(pack, "written", 0),
                                                                                getattr(pack, "reused", 0)))
    skipped = getattr(pack, "skipped", None) or {}
    if skipped:
        lines.append("  Skipped by extension: " + _counts(collections.Counter(skipped)))
    collided = list(getattr(pack, "collided", None) or ())
    if collided:
        lines.append("  Names that collided (the copy nearer the scene was kept): %d: %s" % (len(collided),
                                                                                            _names(collided)))
    refused = list(getattr(pack, "refused", None) or ())
    if refused:
        lines.append("  Refused: %d: %s" % (len(refused), _names(["%s (%s)" % r for r in refused])))
    not_regular = list(getattr(pack, "not_regular", None) or ())
    if not_regular:
        lines.append("  Not regular files: %d: %s" % (len(not_regular), _names(not_regular)))
    if getattr(pack, "unwanted", 0):
        lines.append("  Files the scene does not use, left out: %d" % pack.unwanted)
    guessed = list(getattr(pack, "guessed", None) or ())
    if guessed:
        lines.append("  Names stored without a known encoding, read as a guess: %d" % len(guessed))
    return lines


def gather(desc, source="", objects_built=None, meshes_built=None, dropped_uv_layers=0, pack=None, pack_name="",
           curves_built=None, lights_built=None, cameras_built=None):
    """The Report of one import from its SceneDescription and what build/ made of it."""
    rep = Report(source)
    rep.unit = desc.unit.name if desc.unit is not None else None
    rep.meters = desc.meters
    rep.particle_flow.update(desc.particle_flow)
    rep.nodes = len(desc.nodes) + sum(rep.particle_flow.values())  # those of the file
    rep.objects_built = len(desc.nodes) if objects_built is None else objects_built
    rep.meshes_built = len(desc.meshes) if meshes_built is None else meshes_built
    rep.curves_built = len(desc.curves) if curves_built is None else curves_built
    rep.lights_built = (len(getattr(desc, "lights", ())) + len(getattr(desc, "emitters", ())) if lights_built is None
                       else lights_built)
    rep.cameras_built = len(getattr(desc, "cameras", ())) if cameras_built is None else cameras_built
    render, camera = getattr(desc, "render", None), getattr(desc, "camera", None)
    if render is not None:
        size = "%d x %d" % (render.width, render.height) if render.width is not None else NO_RENDER_SIZE
        aspect = render.pixel_aspect
        rep.render_size = size + (", pixel aspect %g" % aspect if aspect not in (None, 1.0) else "") + (
            NOT_APPLIED if camera is None else "")
    rep.dropped_uv_layers = dropped_uv_layers
    rep.layers = len(desc.layers)
    rep.hidden_layers = sum(1 for la in desc.layers if la.hidden)
    rep.selection_sets = len(desc.selection_sets)
    for node in desc.nodes:
        rep.hidden += node.hidden
        rep.unrenderable += not node.renderable
        rep.frozen += node.frozen
        rep.groups += node.group_head
        rep.add_modifiers(IGNORED, node.modifiers)
        rep.add_modifiers(APPLIED, getattr(node, "applied", ()))
        rep.add_modifiers(CONVERTED, [m.class_name for m in getattr(node, "converted", ())])
    rep.placeholders.update(desc.placeholders)
    rep.unknown_controllers.update(desc.unknown_controllers)
    rep.proxies_missing = list(getattr(desc, "proxies_missing", ()))
    rep.textures_missing = list(getattr(desc, "textures_missing", ()))
    labels = {node.index: node.name or "object %d" % node.index for node in desc.nodes}
    corona = getattr(desc, "exposure", None)
    if camera is not None:
        rep.scene_camera = labels.get(camera, "object %d" % camera)
        rep.scene_camera_note = getattr(desc, "camera_note", None)
        cds = list(getattr(desc, "cameras", {}).values())
        own = next((cd for cd in cds if camera in cd.users), None)
        rep.exposure = own.exposure if own is not None else None
        if own is not None and own.exposure_source:
            rep.exposure_source = " (%s)" % own.exposure_source
        if corona is not None:
            rep.exposure_source = " (%s)" % corona.source if rep.exposure is None else OWN_EXPOSURE % corona.source
            cds = [cd for cd in cds if cd.exposure is not None]  # one without an exposure of its own gets Corona's too
            rep.exposure = corona.stops if rep.exposure is None else rep.exposure
        shown = _stops(rep.exposure)  # compared as printed: a difference the line cannot show is none
        rep.exposure_others = [(labels.get(cd.users[0], "object %d" % cd.users[0]) if cd.users else cd.name,
                                cd.exposure) for cd in cds if cd is not own and _stops(cd.exposure) != shown]
    elif corona is not None:
        rep.exposure = corona.stops
        rep.exposure_source = " (%s)" % corona.source + (NO_STOPS if desc.view_exposure is None else "")
    for index, reason in desc.issues:
        label = index if isinstance(index, str) else SCENE if index is None else labels.get(index, "object %d" % index)
        if reason == UNKNOWN_CONTROLLER and desc.unknown_controllers:  # counted by class already
            rep.unknown_controller_nodes += 1
        elif reason.startswith(GEOMETRY):
            rep.geometry_errors.append((label, reason[len(GEOMETRY):]))
        else:
            rep.issues.append((label, reason))
    rep.pack, rep.pack_name = pack, pack_name
    return rep


def world_line(wd, before=None):
    """What the report's "World:" line says of a convert.environment.WorldDescription: its sources, each with the kinds
    of ray it feeds (not a lone dome light, whose own switches say so, nor a source that feeds them all), and before,
    the name of the World it replaced."""
    sources = wd.sources()
    parts = []
    for source in sources:
        rays = wd.rays(source)
        if len(sources) == 1 and (isinstance(source, lights.DomeDescription) or len(rays) == len(environment.RAYS)):
            parts.append(source.label)
        else:
            parts.append("%s (%s rays)" % (source.label, " and ".join(filter(None, (", ".join(rays[:-1]), rays[-1])))))
    return ", ".join(parts) + (", in place of %s (kept)" % before if before else "")


def search_stopped(lookup):
    """The report's lines of where the walk of a convert.textures.TextureReport stopped (its truncated)."""
    return [line[:1].upper() + line[1:] for line in lookup.stopped()]


def add_materials(rep, materials_built, classes=(), conv_stats=None, tex_stats=None, lookup=None, sockets=(),
                  blender="", swatches=None, build_issues=(), displacements=()):
    """Add what the material import did to rep: materials_built (Blender materials made), classes {class name:
    materials converted by a rule} and sockets {Principled input name: materials that needed it} from
    build.materials; conv_stats (peeled, unknown, undisplaced, issues), tex_stats (peeled, unsupported, approximated, issues) and
    lookup (a TextureReport: found, missing, truncated) from the converters; blender: the version the sockets are
    missing from; swatches: the converters' convert.colors.Swatches (its line; its note, set when the scene's gamma
    was not found, an issue); build_issues: build.materials' [(Blender material label, reason)], material issues too;
    displacements: build.materials' {MOVED, BUMPED or SKIPPED: materials}.
    """
    rep.materials_built, rep.blender = materials_built, blender
    if swatches is not None:
        rep.swatches = swatches.line()
        if swatches.note:
            rep.issues.append(("color swatches", swatches.note))
    rep.materials.update(classes)
    rep.sockets_skipped.update(sockets)
    rep.displacements.update(displacements)
    if conv_stats is not None:
        rep.wrappers.update(conv_stats.peeled)
        rep.grey_materials.update(conv_stats.unknown)
        for reason, by_class in conv_stats.undisplaced.items():
            rep.undisplaced[reason].update(by_class)
        rep.material_issues.extend(("object %d" % index, reason) for index, reason in conv_stats.issues)
    if tex_stats is not None:
        rep.maps_peeled.update(tex_stats.peeled)
        rep.maps_unsupported.update(tex_stats.unsupported)
        rep.maps_approximated.update(tex_stats.approximated)
        rep.material_issues.extend(("object %d" % index, reason) for index, reason in tex_stats.issues)
    if lookup is not None:
        rep.textures_found = [(textures.RULE_NAMES[r], lookup.found.get(r, 0)) for r in textures.RULES]
        rep.textures_missing = sorted({x.lower(): x for x in rep.textures_missing + lookup.missing}.values(),
                                      key=str.lower)  # a displacement modifier's (gather) may be a material's too
        rep.texture_search_stopped = search_stopped(lookup)
    rep.material_issues.extend(build_issues)
    return rep
