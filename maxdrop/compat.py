# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The differences between the Blender versions MaxDrop supports (4.2 LTS to 5.2 LTS), in one place."""
import math


def node_tree(block):
    """The node tree of a material or World: 4.x makes a new one with use_nodes off (a World without a tree), 5.x
    always uses nodes (and deprecates the property, so a later version may drop it)."""
    if not getattr(block, "use_nodes", True):
        block.use_nodes = True
    return block.node_tree


def light_nodes(light):
    """(tree, emission, output) of a Light: its node tree (4.x makes it when use_nodes is set, 5.x gives every light
    one), the active Light Output and the Emission linked into its Surface, made and linked when missing (a link of
    another node into that Surface is replaced). Nodes are found by type, not by name (a name may be translated)."""
    tree = node_tree(light)
    outputs = [n for n in tree.nodes if n.bl_idname == "ShaderNodeOutputLight"]
    output = next((n for n in outputs if n.is_active_output), outputs[0] if outputs else None)
    if output is None:
        output = tree.nodes.new("ShaderNodeOutputLight")
    surface = output.inputs["Surface"]
    emission = next((k.from_node for k in surface.links if k.from_node.bl_idname == "ShaderNodeEmission"), None)
    if emission is None:
        emission = tree.nodes.new("ShaderNodeEmission")
        tree.links.new(emission.outputs["Emission"], surface)
    return tree, emission, output


def thin_surface(material, output):
    """A Value node of 0 linked into output's Thickness (a Material Output of material), so that EEVEE takes the
    surface as infinitely thin and a Translucent BSDF lets the light from behind through as Cycles does; None on a
    Blender without the socket. A node, because the socket hides its value: unlinked, EEVEE takes a thickness of its
    own whatever default_value says. EEVEE without it, a 4 m plane lit from behind: 2.8 times Cycles on 4.2 and 4.5,
    0.07 times on 5.2; with it within 1 % of Cycles at alpha 1 and 5 % at alpha 0.5 on 4.2.23, 4.5.16 and 5.2
    (docs/FORMAT.md, "Two-sided in both engines"). Thickness mode (Sphere or Slab) changes nothing then and is left as it is. Not measured: what
    EEVEE's refraction and subsurface on the same material make of the thickness 0."""
    thickness = output.inputs.get("Thickness")
    if thickness is None:
        return None
    tree = node_tree(material)
    node = tree.nodes.new("ShaderNodeValue")
    node.outputs[0].default_value = 0.0
    tree.links.new(node.outputs[0], thickness)
    return node


def eevee_light_linking():
    """Whether EEVEE follows an object's light linking, as Cycles does on every version: not on 4.2 (rendered; 4.5 and
    5.2 do, 4.3 and 4.4 were not rendered and count as 4.5: Blender 4.3 brought it to EEVEE)."""
    import bpy
    return bpy.app.version >= (4, 3, 0)


def ies_gain(horizontal):
    """The gain at which Cycles' IES Texture node reads a file of these horizontal angles over its candelas, at 10 to
    90 degrees from the axis (docs/FORMAT.md, "The IES Texture node in Blender, measured"): on 4.2 and 4.5 35/32 for
    one plane (0, or 0 and 360), 17/16 for planes 0 and 180, 1 for the other layouts (other layouts of 0 to 180 and
    4.3, 4.4, 5.0 and 5.1 not measured); 1 on 5.x."""
    import bpy
    if bpy.app.version >= (5, 0, 0):
        return 1.0
    planes = {h % 360.0 for h in horizontal}
    return 35.0 / 32.0 if planes == {0.0} else 17.0 / 16.0 if planes == {0.0, 180.0} else 1.0


SKY_PHYSICAL = "PHYSICAL"  # sky_texture's request for the sky a version computes from an atmosphere
SKY_TURBIDITY = (2.0, 10.0)  # from where Preetham's formula holds to the node's limit; for both models
_SKY_NAMES = {"PREETHAM": "Preetham", "HOSEK_WILKIE": "Hosek / Wilkie", "NISHITA": "Nishita",
              "SINGLE_SCATTERING": "Single Scattering", "MULTIPLE_SCATTERING": "Multiple Scattering"}
_PHYSICAL_SKIES = ("SINGLE_SCATTERING", "NISHITA", "MULTIPLE_SCATTERING")
_SKY_ORDER = {"PREETHAM": ("PREETHAM", "HOSEK_WILKIE") + _PHYSICAL_SKIES,
              "HOSEK_WILKIE": ("HOSEK_WILKIE", "PREETHAM") + _PHYSICAL_SKIES,
              SKY_PHYSICAL: _PHYSICAL_SKIES + ("HOSEK_WILKIE", "PREETHAM")}


def sky_name(used):
    """What Blender calls the sky model of a sky_type."""
    return _SKY_NAMES[used]


def sky_type(wanted, available):
    """(the sky_type to use for the model wanted, a note or None): wanted is 'PREETHAM', 'HOSEK_WILKIE' or SKY_PHYSICAL,
    available the node's own sky_type identifiers. The note says which model stands in for one this Blender lacks.
    Physical is Nishita on 4.x and Single Scattering on 5.x, the same sky within 0.6 %; 5.x's own default, Multiple
    Scattering, is bluer than the skies of V-Ray and Corona (docs/FORMAT.md, "Blender's Sky Texture, measured")."""
    order = _SKY_ORDER[wanted]
    used = next(t for t in order if t in available)
    if used == wanted or (wanted == SKY_PHYSICAL and used in _PHYSICAL_SKIES):
        return used, None
    name = "physical" if wanted == SKY_PHYSICAL else _SKY_NAMES[wanted]
    return used, "this Blender has no %s sky: its %s sky is used" % (name, _SKY_NAMES[used])


def sky_texture(tree, wanted, sun, turbidity=2.5, albedo=0.2):
    """(node, sky_type, notes) of a new Sky Texture in tree: the model wanted (see sky_type), its sun toward the vector
    sun of Blender's world, without the sun's disc. notes: what is not as asked, a text each. Every other value is the
    one build.sky's table was measured at, not the version's default (an altitude of 0 on 4.x, 100 m on 5.x). A property
    the version lacks is left out: the haze is dust_density on 4.x, aerosol_density on 5.x. turbidity counts for
    Preetham and Hosek / Wilkie, albedo (the ground's, 0 to 1) for the latter; a physical sky has neither, which is no
    note.

    Preetham and Hosek / Wilkie read sun_direction, the physical skies sun_elevation and sun_rotation (0 is +Y, 90
    degrees +X); both are set, so the sun stays when the model is changed by hand. The first two end at the horizon: a
    sun below it is put on it, with a note, as Preetham goes black there and Hosek / Wilkie does not change."""
    node = tree.nodes.new("ShaderNodeTexSky")
    used, note = sky_type(wanted, [item.identifier for item in node.bl_rna.properties["sky_type"].enum_items])
    notes = [note] if note else []
    x, y, z = sun
    height, turn = math.atan2(z, math.hypot(x, y)), math.atan2(x, y)
    values = {"sky_type": used, "sun_elevation": height, "sun_rotation": turn, "sun_disc": False, "sun_intensity": 1.0,
              "altitude": 0.0, "air_density": 1.0, "dust_density": 1.0, "aerosol_density": 1.0, "ozone_density": 1.0}
    if used not in _PHYSICAL_SKIES:
        if height < -0.001:  # radians: a sun on the horizon but for rounding is no note
            notes.append("the %s sky ends at the horizon: its sun, %.1f degrees below, is put on it" % (
                _SKY_NAMES[used], -math.degrees(height)))
        height = max(height, 0.0)
        low, high = SKY_TURBIDITY
        values["turbidity"] = min(max(turbidity, low), high)
        values["ground_albedo"] = albedo
        if values["turbidity"] != turbidity:
            notes.append("a turbidity of %g is outside the %g to %g MaxDrop uses for the %s sky: %g is used" % (
                turbidity, low, high, _SKY_NAMES[used], values["turbidity"]))
    values["sun_direction"] = (math.cos(height) * math.sin(turn), math.cos(height) * math.cos(turn), math.sin(height))
    for name, value in values.items():
        if hasattr(node, name):
            setattr(node, name, value)
    return node, used, notes


try:
    from bpy_extras.io_utils import poll_file_object_drop
except ImportError:
    # The manifest claims 4.2.0 and the 4.2 API documentation does not list this helper (4.2.23 has it).
    def poll_file_object_drop(context):
        """A drop on the 3D Viewport or on the Outliner in View Layer mode, as bpy_extras defines it."""
        area = context.area
        if not area:
            return False
        return area.type == 'VIEW_3D' or (area.type == 'OUTLINER' and area.spaces.active.display_mode == 'VIEW_LAYER')
