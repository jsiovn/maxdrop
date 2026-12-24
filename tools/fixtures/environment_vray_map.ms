-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- One environment source: an environment map, with V-Ray current (system unit millimeters). The map is a Bitmap
-- FixtureEnvPicBitmap of fixture_dome.png (tests/fixtures/, red, green, blue, white above cyan, magenta, yellow,
-- black; keep it out of the folder this saves to and the folders in it, or the file stores its path) in spherical
-- environment mapping, U offset 0.15, Use Map on. The background color (200, 120, 40) is not in the image: it tells
-- the two apart. Ambient, tint and level at their defaults. V-Ray 5 is the current renderer, its image filter the
-- default one, its four environment overrides (GI, reflection / refraction, refraction, secondary matte) switched
-- off. A floor FixtureEnvPicFloor (4000 x 4000, one segment) and a box FixtureEnvPicBox (400 x 400 x 400) standing
-- on its middle, both Editable Poly with mapping coordinates, share the VRayMtl material FixtureEnvPicMtl, diffuse
-- (180, 180, 180). Needs V-Ray (5.2, the one this was authored with). The unit settings found are restored
-- afterwards.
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
		r.environment_gi_on = false
		r.environment_rr_on = false
		r.environment_refract_on = false
		r.environment_secondaryMatte_on = false
		backgroundColor = color 200 120 40
		local env = Bitmaptexture name:"FixtureEnvPicBitmap" filename:"fixture_dome.png"
		env.coords.mappingType = 1  -- environment
		env.coords.mapping = 0  -- spherical
		env.coords.U_Offset = 0.15
		environmentMap = env
		useEnvironmentMap = true
		local mtl = VRayMtl name:"FixtureEnvPicMtl" diffuse:(color 180 180 180)
		local ground = Plane name:"FixtureEnvPicFloor" length:4000 width:4000 lengthsegs:1 widthsegs:1 mapcoords:true
		local b = Box name:"FixtureEnvPicBox" length:400 width:400 height:400 mapcoords:true
		for o in #(ground, b) do
		(
			o.material = mtl
			convertToPoly o
		)
		makeDir @"C:\maxdrop_fixtures" all:true
		saveMaxFile @"C:\maxdrop_fixtures\environment_vray_map.max" quiet:true
		result = "environment_vray_map: " + (objects.count as string) + " objects; " + \
			((classOf renderers.current) as string) + "; background " + (backgroundColor as string) + ", use map " + \
			(useEnvironmentMap as string) + ", map " + ((classOf environmentMap) as string) + \
			" mapping " + (env.coords.mappingType as string) + "/" + (env.coords.mapping as string) + ", U offset " + \
			(env.coords.U_Offset as string)
	)
	catch
	(
		restore before
		throw()
	)
	restore before
	result
)
