# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A light's exclude or include list (convert.lights.linking LightLinks) as Blender's light linking.

    linked = link(desc, built, cols)    # after build.collections.link_sets; how many lights got one

One collection per list holds the objects of its nodes, Exclude or Include on each: the light's receiver collection for
the light they get, its blocker collection for the shadows they cast. It is in no scene, so it shows nothing; the light
keeps it in the file. Not before the modifiers are added: their helper objects go into every collection the object is
in. Blender takes an empty collection for no list, where an include list that serves nothing leaves V-Ray's light
without effect: the light's own object, which receives and blocks nothing, then is its only member.

Rendered on 4.2, 4.5 and 5.2 (docs/FORMAT.md, "A sun's exclude list"): Cycles follows both collections on each, EEVEE
on 4.5 and 5.2; EEVEE of 4.2 ignores them (compat.eevee_light_linking).
"""
EXCLUDE, INCLUDE = 'EXCLUDE', 'INCLUDE'


def link(desc, built, cols):
    made, linked = {}, 0  # made: LightLinks -> its Collection: the suns of one list at several heights share it
    for ld in desc.lights.values():
        links = ld.links
        if links is None:
            continue
        lights = [built.objects[n] for n in ld.users if n in built.objects]
        if not lights:
            continue
        col = made.get(links)
        if col is None:
            state = INCLUDE if links.include else EXCLUDE
            objects = [built.objects[n] for n in links.nodes if n in built.objects]  # a Particle Flow node has none
            if not objects and not links.include:
                continue
            col = made[links] = cols.new("%s %s" % (ld.name, state.title()))
            for ob in objects or lights[:1]:
                col.objects.link(ob)
            for member in col.collection_objects:
                member.light_linking.link_state = state
        for ob in lights:
            if links.light:
                ob.light_linking.receiver_collection = col
            if links.shadows:
                ob.light_linking.blocker_collection = col
            linked += 1
    return linked
