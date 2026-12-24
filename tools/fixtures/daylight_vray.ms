-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- Daylight with V-Ray current (system unit millimeters): a default VRaySky FixtureDaySky as the environment map,
-- Use Map on, its manual sun node off (it follows the scene's sun), and one VRaySun FixtureDaySun at (-3000, -2400,
-- 1030) aimed at FixtureDaySun.Target at the origin: 15.0 degrees above the horizon, along no world axis. The sun's
-- turbidity is 4.5 and its intensity multiplier 0.6, the rest its defaults. Background, ambient, tint and level at
-- their defaults. V-Ray 5 is the current renderer, its image filter the default one, its four environment overrides
-- (GI, reflection / refraction, refraction, secondary matte) switched off. A floor FixtureDayFloor (4000 x 4000,
-- one segment) and a box FixtureDayBox (400 x 400 x 400) standing on its middle, both Editable Poly with mapping
-- coordinates, share the VRayMtl material FixtureDayMtl, diffuse (180, 180, 180). Needs V-Ray (5.2, the one this
-- was authored with). The unit settings found are restored afterwards.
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
		local sun = VRaySun name:"FixtureDaySun" pos:[-3000,-2400,1030] \
			target:(Targetobject name:"FixtureDaySun.Target" pos:[0,0,0])
		sun.turbidity = 4.5
		sun.intensity_multiplier = 0.6
		local sky = VRaySky name:"FixtureDaySky"
		sky.manual_sun_node = false
		environmentMap = sky
		useEnvironmentMap = true
		local mtl = VRayMtl name:"FixtureDayMtl" diffuse:(color 180 180 180)
		local ground = Plane name:"FixtureDayFloor" length:4000 width:4000 lengthsegs:1 widthsegs:1 mapcoords:true
		local b = Box name:"FixtureDayBox" length:400 width:400 height:400 mapcoords:true
		for o in #(ground, b) do
		(
			o.material = mtl
			convertToPoly o
		)
		makeDir @"C:\maxdrop_fixtures" all:true
		saveMaxFile @"C:\maxdrop_fixtures\daylight_vray.max" quiet:true
		result = "daylight_vray: " + (objects.count as string) + " objects; " + \
			((classOf renderers.current) as string) + "; background " + (backgroundColor as string) + ", use map " + \
			(useEnvironmentMap as string) + ", map " + ((classOf environmentMap) as string) + \
			" manual sun node " + (sky.manual_sun_node as string) + ", sky model " + (sky.sky_model as string) + \
			"; sun turbidity " + (sun.turbidity as string) + " x " + (sun.intensity_multiplier as string)
	)
	catch
	(
		restore before
		throw()
	)
	restore before
	result
)
