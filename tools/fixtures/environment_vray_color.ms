-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- One environment source: the background color (70, 110, 160), with V-Ray current (system unit millimeters). Use
-- Map is off, the environment map slot empty. Ambient, tint and level at their defaults. V-Ray 5 is the current
-- renderer, its image filter the default one, its four environment overrides (GI, reflection / refraction,
-- refraction, secondary matte) switched off. A floor FixtureEnvVRayFloor (4000 x 4000, one segment) and a box
-- FixtureEnvVRayBox (400 x 400 x 400) standing on its middle, both Editable Poly with mapping coordinates, share
-- the VRayMtl material FixtureEnvVRayMtl, diffuse (180, 180, 180). Needs V-Ray (5.2, the one this was authored
-- with). The unit settings found are restored afterwards.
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
		backgroundColor = color 70 110 160
		useEnvironmentMap = false
		local mtl = VRayMtl name:"FixtureEnvVRayMtl" diffuse:(color 180 180 180)
		local ground = Plane name:"FixtureEnvVRayFloor" length:4000 width:4000 lengthsegs:1 widthsegs:1 mapcoords:true
		local b = Box name:"FixtureEnvVRayBox" length:400 width:400 height:400 mapcoords:true
		for o in #(ground, b) do
		(
			o.material = mtl
			convertToPoly o
		)
		makeDir @"C:\maxdrop_fixtures" all:true
		saveMaxFile @"C:\maxdrop_fixtures\environment_vray_color.max" quiet:true
		result = "environment_vray_color: " + (objects.count as string) + " objects; " + \
			((classOf renderers.current) as string) + "; background " + (backgroundColor as string) + ", use map " + \
			(useEnvironmentMap as string) + ", map " + ((classOf environmentMap) as string) + \
			"; filter " + ((classOf r.filter_kernel) as string)
	)
	catch
	(
		restore before
		throw()
	)
	restore before
	result
)
