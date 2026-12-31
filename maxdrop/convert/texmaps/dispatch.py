# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The map rules by ClassID and the kind of each material slot."""
from ...reader import classids
from .ids import (
    CELLULAR, CHECKER, COLOR, COLOR_CORRECTION, COMPOSITE, DATA, FALLOFF, GRADIENT, GRADIENT_RAMP, MIX, NOISE, OUTPUT,
    RGB_MULTIPLY, RGB_TINT, TILES, VRAY_COLOR2BUMP, VRAY_COMP_TEX, VRAY_DIRT, VRAY_EDGES_TEX,
)
from .maps import (
    _color2bump, _color_correction, _composite, _falloff, _mix, _output_map, _rgb_multiply, _rgb_tint,
)
from .maps_cellular import _cellular
from .maps_color import _corona_color, _corona_mix, _vray_color
from .maps_pattern import _checker, _gradient
from .maps_ramp import _gradient_ramp
from .maps_tiles import _tiles
from .maps_vray import _comp_tex, _dirt, _edges
from .maps_xyz import _noise


_KEEP = {MIX: _mix, RGB_MULTIPLY: _rgb_multiply, COLOR_CORRECTION: _color_correction, COMPOSITE: _composite,
         classids.CORONA_COLOR: _corona_color, classids.CORONA_MIX: _corona_mix, classids.VRAY_COLOR: _vray_color,
         FALLOFF: _falloff, OUTPUT: _output_map, RGB_TINT: _rgb_tint, VRAY_COLOR2BUMP: _color2bump,
         CHECKER: _checker, NOISE: _noise, CELLULAR: _cellular, GRADIENT: _gradient, TILES: _tiles,
         GRADIENT_RAMP: _gradient_ramp, VRAY_DIRT: _dirt, VRAY_COMP_TEX: _comp_tex, VRAY_EDGES_TEX: _edges}

# MaterialIR input -> its kind (normal and bump: MapRefs of their own)
SLOT_KINDS = (("base_color", COLOR), ("metallic", DATA), ("roughness", DATA), ("specular", COLOR),
              ("transmission", COLOR), ("emission_color", COLOR), ("alpha", DATA), ("translucency", DATA))
