# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The scene's view exposure from Corona's tone mapping (check_render has the fixtures' own values)."""
import contextlib
import os

import bpy

from .core import check, empty_scene, ROOT
from .nodes import _advance, _cancel_run, _state
from .tables import KEPT_EXPOSURE


@contextlib.contextmanager
def _described(change):
    """change(desc) on the description of every file an import reads."""
    from maxdrop import pipeline
    read = pipeline._read_scene

    def changed(*args):
        out = read(*args)
        change(out.desc)
        return out

    pipeline._read_scene = changed
    try:
        yield
    finally:
        pipeline._read_scene = read


def _imported(names, change=lambda desc: None):
    """(the run, whether it ended, the scene's view exposure, the report's render lines) of fixtures in one run."""
    with _described(change):
        run = _cancel_run([os.path.join(ROOT, "tests", "fixtures", n + ".max") for n in names])
        ended = not _advance(run.steps(), lambda: False)
    text = bpy.data.texts.get("MaxDrop Report")
    lines = [x for x in (text.as_string() if text else "").split("\n") if x.startswith("Render size: ")]
    return run, ended, bpy.context.scene.view_settings.exposure, lines


def check_corona_exposure():
    """corona_lights: 1.5 stops, named with their source, undone; 0 stops without a camera leave the scene's. With a
    scene camera (cameras.max as a Corona scene) 0 stops are applied, and the camera's own come first. Of several
    files one without a camera leaves the exposure to an earlier one that has any, or the scene camera."""
    from maxdrop.convert import tonemap
    corona = "Corona's Simple Exposure"

    def stops(value, own=None):
        def change(desc):
            desc.exposure = tonemap.Exposure(value, corona)
            for cd in desc.cameras.values():
                if desc.camera in cd.users:
                    cd.exposure = own
        return change

    empty_scene()
    before = _state()
    run, ended, applied, lines = _imported(["corona_lights"])
    check("corona exposure: 1.5 stops without a camera, the report names their source",
          ended and applied == 1.5 and len(lines) == 1 and lines[0].endswith("; exposure: 1.5 (%s)" % corona),
          "%s %g %s" % (ended, applied, lines))
    run.undo()
    check("corona exposure: undo() puts the view exposure before back", _state() == before, str(_state()[4]))
    for label, name, change, want, said in (
            ("0 stops without a camera leave the scene's", "corona_lights", stops(0.0), KEPT_EXPOSURE,
             "; exposure: 0 (%s) (not applied: it adds no stops, and the file has no camera)" % corona),
            ("0 stops with a scene camera are applied", "cameras", stops(0.0), 0.0, "; exposure: 0 (%s); " % corona),
            ("the scene camera's own come first", "cameras", stops(1.5, -2.0), -2.0,
             "; exposure: -2 (its own, in place of %s); " % corona)):
        empty_scene()
        _run, ended, applied, lines = _imported([name], change)
        check("corona exposure: " + label, ended and applied == want and len(lines) == 1 and said in lines[0],
              "%s %g %s" % (ended, applied, lines))
    for label, names, change, want in (
            ("of two files without a camera the first one's", ["corona_environment", "corona_lights"],
             lambda desc: None, -0.7839),
            ("a file without a camera leaves an earlier file's scene camera its exposure",
             ["cameras", "corona_lights"], lambda desc: desc.camera is not None and stops(1.5, -2.0)(desc), -2.0),
            ("and one without an exposure too", ["cameras", "corona_lights"], lambda desc: None, KEPT_EXPOSURE)):
        empty_scene()
        run, ended, applied, lines = _imported(names, change)
        said = "; exposure: 1.5 (%s) (not applied: %s.max, imported before it, gave the scene camera or the exposure)"
        check("corona exposure: " + label, ended and abs(applied - want) < 1e-3 and said % (corona, names[0])
              in lines[-1] and "imported before it" not in lines[0], "%s %g %s" % (ended, applied, lines))
    empty_scene()
    _run, ended, applied, lines = _imported(["corona_lights", "cameras"],
                                            lambda desc: desc.camera is not None and stops(1.5, -2.0)(desc))
    check("corona exposure: a later file's scene camera brings its own", ended and applied == -2.0 and len(lines) == 2,
          "%s %g %s" % (ended, applied, lines))
    empty_scene()
