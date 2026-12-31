# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""main(): every fixture, then the checks that are not one fixture's, each guarded."""
import glob
import importlib.util
import os
import sys
import traceback

import bpy

from .core import argv, check, ROOT
from .checks_booleans import check_boolean_cleanup, check_boolean_materials
from .checks_objects import check_camera_settings, check_ignore_option
from .checks_lights import (
    check_dome_undo, check_ies_cleanup, check_ies_light, check_light_nodes, check_light_spread, check_spread_cancel,
)
from .checks_corona import (
    check_corona_cylinder, check_corona_ies, check_corona_map, check_corona_map_undo, check_light_texture,
)
from .checks_maps import check_builder_volume, check_curve_step
from .checks_operator import check_mesh_steps, check_read_cancel, check_worker_errors
from .checks_builder import (
    check_builder, check_builder_added_layers, check_builder_blend, check_builder_blend_modes,
    check_builder_gamma_magnitude, check_builder_weight,
    check_found_textures,
)
from .checks_builder_inputs import (
    check_builder_fresnel_off, check_builder_mask_mean, check_builder_mono, check_builder_negative_constants,
    check_builder_saturation, check_world_shown_render, check_world_shown_sky,
)
from .checks_builder_more import (
    check_builder_debt, check_builder_diffuse_level, check_builder_multiply, check_builder_wrapper_constants,
    check_double_import, check_image_reuse, check_linear_fallback,
)
from .checks_placement import (
    check_builder_checker, check_builder_clip_mask, check_builder_clipped_normal, check_builder_gradient,
    check_builder_mirror, check_builder_noise, check_import_noise_meters,
)
from .checks_failures import (
    check_asset_table_once, check_conversion_failure, check_displacement_join_failure, check_ies_header,
    check_ies_search_stopped, check_light_note_on_failure, check_reader_defect, check_renderer_reaches_converters,
)
from .checks_corona_exposure import check_corona_exposure
from .checks_corona_world import (
    check_world_corona, check_world_corona_lightmix, check_world_corona_map, check_world_corona_sky,
    check_world_corona_sky_low,
)
from .checks_displace import check_displace
from .checks_displaced import check_displacement_failures, check_displacement_textures
from .checks_displacement_output import check_builder_displacement, check_displacement_report
from .checks_layers import check_crease_open_edges, check_material_slots, check_shear
from .checks_light_links import check_light_links, check_light_links_cleanup
from .checks_ramp import check_builder_ramp, check_builder_ramp_touching, check_import_ramp
from .checks_selection_sets import (
    check_selection_sets, check_selection_sets_cleanup, check_selection_sets_flags, check_selection_sets_names,
)
from .checks_sky import check_sky_texture, check_world_sky, check_world_sky_manual, check_world_sky_not_made
from .checks_tiles import check_builder_tiles, check_builder_tiles_inputs, check_import_tiles
from .checks_two_sided import check_builder_two_sided
from .checks_vray_maps import (
    check_builder_comp, check_builder_dirt, check_builder_edges, check_import_comp, check_import_dirt, check_import_edges,
    check_world_vray_maps,
)
from .checks_world import (
    check_split_tree, check_world_background, check_world_map, check_world_map_dome, check_world_map_lost,
    check_world_override_alone, check_world_overrides, check_world_skylight, check_world_skylight_map,
    check_world_split, check_world_two_files, check_world_undo,
)
from .checks_mix_weights import check_builder_mix_weights
from .checks_xyz import check_builder_cellular, check_builder_xyz_sources, check_import_procedurals
from .fixture import run_fixture


def _bench():
    """tests/blender/bench.py, the performance budget of one big mesh (its own docstring says what it checks)."""
    spec = importlib.util.spec_from_file_location("maxdrop_bench", os.path.join(ROOT, "tests", "blender", "bench.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    print("Blender " + bpy.app.version_string)
    sys.path.insert(0, ROOT)
    import maxdrop
    maxdrop.register()
    check("package imported from the repo root",
          os.path.normcase(os.path.dirname(os.path.dirname(maxdrop.__file__))) == os.path.normcase(ROOT))
    from maxdrop.build import collections as build_collections
    from maxdrop.build import objects as build_objects
    from maxdrop.build import report as build_report
    from maxdrop.convert import report as convert_report
    from maxdrop.convert import scene as convert_scene
    modules = (convert_scene, convert_report, build_objects, build_collections, build_report)
    paths = argv or sorted(glob.glob(os.path.join(ROOT, "tests", "fixtures", "*.max")))
    check("fixtures found", bool(paths))
    for path in paths:
        try:
            run_fixture(path, modules)
        except Exception:
            traceback.print_exc()
            check("%s: no exception" % os.path.basename(path), False)
    if not argv:
        try:
            check_shear(modules)
        except Exception:
            traceback.print_exc()
            check("shear: no exception", False)
        try:
            check_ignore_option(os.path.join(ROOT, "tests", "fixtures", "stack_convert.max"), modules)
        except Exception:
            traceback.print_exc()
            check("modifiers ignored: no exception", False)
        for label, run_check in (("material slots", lambda: check_material_slots(modules)),
                                 ("found textures", check_found_textures), ("builder", check_builder),
                                 ("builder debt", check_builder_debt), ("builder mirror", check_builder_mirror),
                                 ("builder blend", check_builder_blend), ("builder mono", check_builder_mono),
                                 ("builder added layers", check_builder_added_layers),
                                 ("builder two-sided", check_builder_two_sided),
                                 ("builder mix weights", check_builder_mix_weights),
                                 ("builder blend modes", check_builder_blend_modes),
                                 ("builder gamma magnitude", check_builder_gamma_magnitude),
                                 ("builder multiply", check_builder_multiply),
                                 ("builder negative constants", check_builder_negative_constants),
                                 ("builder diffuse level", check_builder_diffuse_level),
                                 ("builder wrapper constants", check_builder_wrapper_constants),
                                 ("builder volume", check_builder_volume),
                                 ("builder weight", check_builder_weight),
                                 ("builder fresnel off", check_builder_fresnel_off),
                                 ("builder clip mask", check_builder_clip_mask),
                                 ("builder clipped normal", check_builder_clipped_normal),
                                 ("builder checker", check_builder_checker),
                                 ("builder gradient", check_builder_gradient),
                                 ("builder noise", check_builder_noise),
                                 ("import noise meters", check_import_noise_meters),
                                 ("builder xyz sources", check_builder_xyz_sources),
                                 ("builder cellular", check_builder_cellular),
                                 ("import procedurals", check_import_procedurals),
                                 ("builder tiles", check_builder_tiles),
                                 ("builder tiles inputs", check_builder_tiles_inputs),
                                 ("import tiles", check_import_tiles),
                                 ("builder ramp", check_builder_ramp),
                                 ("builder ramp touching", check_builder_ramp_touching),
                                 ("import ramp", check_import_ramp),
                                 ("builder dirt", check_builder_dirt), ("import dirt", check_import_dirt),
                                 ("builder comp", check_builder_comp), ("import comp", check_import_comp),
                                 ("builder edges", check_builder_edges), ("import edges", check_import_edges),
                                 ("world vray maps", check_world_vray_maps),
                                 ("builder mask mean", check_builder_mask_mean),
                                 ("builder saturation", check_builder_saturation),
                                 ("world shown sky", check_world_shown_sky),
                                 ("world shown render", check_world_shown_render),
                                 ("world background", check_world_background),
                                 ("world map", check_world_map), ("world map lost", check_world_map_lost),
                                 ("world map dome", check_world_map_dome),
                                 ("world overrides", check_world_overrides),
                                 ("world override alone", check_world_override_alone),
                                 ("world skylight", check_world_skylight),
                                 ("world skylight map", check_world_skylight_map),
                                 ("world split", check_world_split), ("split tree", check_split_tree),
                                 ("world undo", check_world_undo),
                                 ("world two files", check_world_two_files),
                                 ("sky texture", check_sky_texture),
                                 ("world sky", check_world_sky), ("world sky manual", check_world_sky_manual),
                                 ("world sky not made", check_world_sky_not_made),
                                 ("world corona", check_world_corona),
                                 ("world corona lightmix", check_world_corona_lightmix),
                                 ("world corona map", check_world_corona_map),
                                 ("world corona sky", check_world_corona_sky),
                                 ("world corona sky low", check_world_corona_sky_low),
                                 ("corona exposure", check_corona_exposure),
                                 ("curve step", check_curve_step),
                                 ("crease open edges", check_crease_open_edges),
                                 ("linear fallback", check_linear_fallback),
                                 ("image reuse", check_image_reuse), ("double import", check_double_import),
                                 ("worker errors", check_worker_errors),
                                 ("camera settings", lambda: check_camera_settings(
                                     os.path.join(ROOT, "tests", "fixtures", "cameras.max"),
                                     os.path.join(ROOT, "tests", "fixtures", "primitives.max"))),
                                 ("read cancel", lambda: check_read_cancel(
                                     os.path.join(ROOT, "tests", "fixtures", "primitives.max"))),
                                 ("mesh steps", lambda: check_mesh_steps(
                                     [os.path.join(ROOT, "tests", "fixtures", n) for n in ("multi_uv.max",
                                                                                          "primitives.max")],
                                     os.path.join(ROOT, "tests", "fixtures", "primitives.max"))),
                                 ("conversion failure", lambda: check_conversion_failure(
                                     os.path.join(ROOT, "tests", "fixtures", "vray_maps.max"))),
                                 ("displacement join failure", lambda: check_displacement_join_failure(
                                     os.path.join(ROOT, "tests", "fixtures", "displacement_vray.max"))),
                                 ("light note on failure", lambda: check_light_note_on_failure(
                                     os.path.join(ROOT, "tests", "fixtures", "vray_lights.max"))),
                                 ("dome undo", lambda: check_dome_undo(
                                     os.path.join(ROOT, "tests", "fixtures", "vray_dome.max"))),
                                 ("reader defect", lambda: check_reader_defect(
                                     os.path.join(ROOT, "tests", "fixtures", "primitives.max"),
                                     os.path.join(ROOT, "tests", "fixtures", "multi_uv.max"))),
                                 ("asset table once", lambda: check_asset_table_once(
                                     os.path.join(ROOT, "tests", "fixtures", "vray_lights.max"))),
                                 ("renderer reaches converters", lambda: check_renderer_reaches_converters(
                                     os.path.join(ROOT, "tests", "fixtures", "vray_dome.max"))),
                                 ("ies header", lambda: check_ies_header(
                                     os.path.join(ROOT, "tests", "fixtures", "lights_photometric.max"))),
                                 ("ies search stopped", lambda: check_ies_search_stopped(
                                     os.path.join(ROOT, "tests", "fixtures", "lights_photometric.max"))),
                                 ("light nodes", check_light_nodes),
                                 ("light spread", check_light_spread),
                                 ("ies light", check_ies_light),
                                 ("ies cleanup", lambda: check_ies_cleanup(
                                     os.path.join(ROOT, "tests", "fixtures", "lights_photometric.max"))),
                                 ("corona ies", lambda: check_corona_ies(
                                     os.path.join(ROOT, "tests", "fixtures", "corona_lights.max"))),
                                 ("corona map", lambda: check_corona_map(
                                     os.path.join(ROOT, "tests", "fixtures", "corona_lights.max"))),
                                 ("corona map undo", lambda: check_corona_map_undo(
                                     os.path.join(ROOT, "tests", "fixtures", "corona_lights.max"))),
                                 ("corona cylinder", lambda: check_corona_cylinder(
                                     os.path.join(ROOT, "tests", "fixtures", "corona_lights.max"))),
                                 ("light texture", check_light_texture),
                                 ("spread cancel", lambda: check_spread_cancel(
                                     os.path.join(ROOT, "tests", "fixtures", "vray_mesh_light.max"))),
                                 ("boolean materials", lambda: check_boolean_materials(modules)),
                                 ("boolean cleanup", check_boolean_cleanup),
                                 ("selection sets", check_selection_sets),
                                 ("selection sets flags", check_selection_sets_flags),
                                 ("selection sets names", check_selection_sets_names),
                                 ("selection sets cleanup", check_selection_sets_cleanup),
                                 ("light links", check_light_links),
                                 ("light links cleanup", check_light_links_cleanup),
                                 ("displace", check_displace),
                                 ("displacement failures", check_displacement_failures),
                                 ("displacement textures", check_displacement_textures),
                                 ("displacement report", check_displacement_report),
                                 ("builder displacement", check_builder_displacement),
                                 ("benchmark", lambda: _bench().run(check))):
            try:
                run_check()
            except Exception:
                traceback.print_exc()
                check("%s: no exception" % label, False)
