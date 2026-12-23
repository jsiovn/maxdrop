-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- The two owner references environment and environment_sky leave empty (system unit millimeters): V-Ray 5 as the
-- current renderer with its default image filter (a VRayLanczosFilter, the renderer's slot 1, which its blocks 2
-- and 3 name by parameter 185 filter_kernel), and a Skylight FixtureOwnerSkyLight whose sky color map (block 0,
-- parameter 2, the light's slot 2) is a Bitmap FixtureOwnerSkyBitmap (fixture_sky.png, a bare file name that does
-- not exist) in spherical environment mapping, 70 percent and on, the light's sky color (200, 220, 255) and
-- multiplier 1.2. tests/unit/test_pblock.py blanks their blocks' 0x0013 tables like a format-14000 block and
-- resolves them through owner_slots.py. One Editable Poly box FixtureOwnerBox with a Standard material
-- FixtureOwnerMtl. Background, ambient, tint, level and the environment map at their defaults. Needs V-Ray (5.2,
-- the one this was authored with). The unit settings found are restored afterwards.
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
		local r = V_Ray_5__update_2_1()
		renderers.current = r
		local bm = Bitmaptexture name:"FixtureOwnerSkyBitmap" filename:"fixture_sky.png"
		bm.coords.mappingType = 1  -- environment
		bm.coords.mapping = 0  -- spherical
		local sl = Skylight name:"FixtureOwnerSkyLight" pos:[0,1000,0]
		sl.sky_mode = 1
		sl.color = color 200 220 255
		sl.multiplier = 1.2
		sl.sky_color_map = bm
		sl.sky_color_map_amt = 70.0
		sl.sky_color_map_on = true
		local b = Box name:"FixtureOwnerBox" length:20 width:20 height:20 mapcoords:true
		b.material = StandardMaterial name:"FixtureOwnerMtl" diffuse:(color 180 180 180)
		convertToPoly b
		makeDir @"C:\maxdrop_fixtures" all:true
		saveMaxFile @"C:\maxdrop_fixtures\environment_owner.max" quiet:true
		result = "environment_owner: " + (objects.count as string) + " objects; " + \
			((classOf renderers.current) as string) + " filter " + ((classOf r.filter_kernel) as string) + \
			"; skylight map " + ((classOf sl.sky_color_map) as string) + " mapping " + \
			(bm.coords.mappingType as string) + "/" + (bm.coords.mapping as string) + ", amount " + \
			(sl.sky_color_map_amt as string) + ", on " + (sl.sky_color_map_on as string)
	)
	catch
	(
		restore before
		throw()
	)
	restore before
	result
)
