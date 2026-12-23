-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- The environment with V-Ray 5 as the current renderer (system unit millimeters). 3ds Max's own environment:
-- background (40, 80, 120), ambient (10, 20, 30), light tint (250, 240, 200), light level 1.3, and as environment
-- map a Bitmap FixtureEnvBitmap (fixture_env.png) in spherical environment mapping with Use Map on. V-Ray's own
-- overrides, each on: GI environment (60, 110, 200) x 1.7 with a VRayBitmap FixtureEnvGIMap (fixture_env_gi.png,
-- spherical) as its map, on; reflection/refraction (200, 150, 100) x 0.6; refraction (20, 200, 90) x 2.2;
-- secondary matte (120, 40, 160) x 0.9; these three without a map. One Editable Poly box FixtureEnvBox with a
-- default VRayMtl FixtureEnvMtl. The renderer's image filter is emptied (filter_kernel undefined): its blocks list
-- their owner references to it in 0x0013, which tests/unit/test_pblock.py blanks and resolves through
-- owner_slots.py, where the V-Ray renderer has no entry. The bitmaps name files that do not exist, by a bare file
-- name. Needs V-Ray (5.2, the one this was authored with). The unit settings found are restored afterwards.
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
		r.filter_kernel = undefined
		backgroundColor = color 40 80 120
		ambientColor = color 10 20 30
		lightTintColor = color 250 240 200
		lightLevel = 1.3
		local env = Bitmaptexture name:"FixtureEnvBitmap" filename:"fixture_env.png"
		env.coords.mappingType = 1  -- environment
		env.coords.mapping = 0  -- spherical
		environmentMap = env
		useEnvironmentMap = true
		r.environment_gi_on = true
		r.environment_gi_color = color 60 110 200
		r.environment_gi_color_multiplier = 1.7
		r.environment_gi_map = VRayBitmap name:"FixtureEnvGIMap" HDRIMapName:"fixture_env_gi.png" mapType:2
		r.environment_gi_map_on = true
		r.environment_rr_on = true
		r.environment_rr_color = color 200 150 100
		r.environment_rr_color_multiplier = 0.6
		r.environment_refract_on = true
		r.environment_refract_color = color 20 200 90
		r.environment_refract_color_multiplier = 2.2
		r.environment_secondaryMatte_on = true
		r.environment_secondaryMatte_color = color 120 40 160
		r.environment_secondaryMatte_color_multiplier = 0.9
		local b = Box name:"FixtureEnvBox" length:20 width:20 height:20 mapcoords:true
		b.material = VRayMtl name:"FixtureEnvMtl"
		convertToPoly b
		makeDir @"C:\maxdrop_fixtures" all:true
		saveMaxFile @"C:\maxdrop_fixtures\environment.max" quiet:true
		result = "environment: " + ((classOf renderers.current) as string) + "; background " + \
			(backgroundColor as string) + ", ambient " + (ambientColor as string) + ", tint " + \
			(lightTintColor as string) + ", level " + (lightLevel as string) + ", use map " + \
			(useEnvironmentMap as string) + ", map " + ((classOf environmentMap) as string) + " mapping " + \
			(env.coords.mappingType as string) + "/" + (env.coords.mapping as string) + "; GI " + \
			(r.environment_gi_color as string) + " x " + (r.environment_gi_color_multiplier as string) + \
			"; filter " + (r.filter_kernel as string)
	)
	catch
	(
		restore before
		throw()
	)
	restore before
	result
)
