-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- The exclude and include lists of a VRaySun (system unit millimeters). A floor FixtureListFloor (4000 x 4000, one
-- segment), a plate FixtureListPlate (1000 x 1000 x 50) 1000 above it and a post FixtureListPost (200 x 200 x 600)
-- standing at (1500, 0), all Editable Poly with mapping coordinates; the post is the one member of the group
-- FixtureListGroup. Eight VRaySuns without a target, 5000 high in a row along Y, shine straight down (their defaults):
-- FixtureSunPlain with the empty exclude list of a new sun, FixtureSunShadow excludes the plate from shadow casting,
-- FixtureSunLight the plate from illumination, FixtureSunBoth the plate and the group's head from both,
-- FixtureSunOnly includes the group's head for illumination, FixtureSunCast the floor for shadow casting,
-- FixtureSunNone includes nothing, FixtureSunGone excludes a node that is deleted before saving.
-- Needs V-Ray (5.2, the one this was authored with). The unit settings found are restored afterwards.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	local before = #(units.SystemType, units.SystemScale)
	fn restore before =
	(
		units.SystemType = before[1]
		units.SystemScale = before[2]
	)
	local result
	try
	(
		resetMaxFile #noPrompt
		units.SystemType = #millimeters
		units.SystemScale = 1.0
		local ground = Plane name:"FixtureListFloor" length:4000 width:4000 lengthsegs:1 widthsegs:1 mapcoords:true
		local plate = Box name:"FixtureListPlate" length:1000 width:1000 height:50 pos:[0,0,1000] mapcoords:true
		local post = Box name:"FixtureListPost" length:200 width:200 height:600 pos:[1500,0,0] mapcoords:true
		for o in #(ground, plate, post) do convertToPoly o
		local head = group post name:"FixtureListGroup"
		local gone = Box name:"FixtureListGone" length:100 width:100 height:100
		local suns = #()
		for n in #("Plain", "Shadow", "Light", "Both", "Only", "Cast", "None", "Gone") do
			append suns (VRaySun name:("FixtureSun" + n) pos:[0, 200 * suns.count, 5000])
		-- inclExclType: 1 illumination, 2 shadow casting, 3 both (a new sun's)
		suns[2].inclExclType = 2
		suns[2].excludeList = #(plate)
		suns[3].inclExclType = 1
		suns[3].excludeList = #(plate)
		suns[4].excludeList = #(plate, head)
		suns[5].inclExclType = 1
		suns[5].includeList = #(head)
		suns[6].inclExclType = 2
		suns[6].includeList = #(ground)
		suns[7].includeList = #()
		suns[8].excludeList = #(gone)
		delete gone
		makeDir @"C:\maxdrop_fixtures" all:true
		saveMaxFile @"C:\maxdrop_fixtures\sun_lists.max" quiet:true
		result = "sun_lists: " + (objects.count as string) + " objects"
		for s in suns do
			result += "; " + s.name + " " + (s.inclExclType as string) + " excl " + (s.excludeList as string) + \
				" incl " + (s.includeList as string)
	)
	catch
	(
		restore before
		throw()
	)
	restore before
	result
)
