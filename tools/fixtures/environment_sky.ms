-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- A VRaySky with its own values as the environment map, with Use Map off (system unit millimeters): manual sun
-- node FixtureSkySun, turbidity 5, ozone 0.2, water 3, intensity multiplier 0.03, size multiplier 1.5, filter
-- (255, 220, 180), sun invisible, sky model 3, horizontal illumination 30000, ground albedo (60, 50, 40), blend angle
-- 4, horizon offset 2. FixtureSkySun: a VRaySun aimed at FixtureSkySun.Target, turbidity 4, ozone 0.5, water vapour
-- 1, intensity multiplier 0.8, size multiplier 2, filter (255, 240, 210), ground albedo (90, 80, 70), horizontal
-- illumination 20000, blend angle 6, horizon offset 1, its color mode and sky model the default. Three Skylights:
-- FixtureSkyLight (sky color (200, 220, 255), multiplier 1.5, shadows on by the light's own switch, 12 rays per
-- sample, ray bias 0.01), FixtureSkyLightEnv (use scene environment, multiplier 0.8, off) and FixtureSkyLightMap
-- (sky color map 60 percent and on, with no map: a Skylight's map is an owner reference (block 0, id 2) that
-- tests/unit/test_pblock.py resolves through owner_slots.py, where the Skylight has no entry). Background, ambient,
-- tint and level at their defaults. One Editable Poly box FixtureSkyBox with a Standard material FixtureSkyMtl.
-- Needs V-Ray (5.2, the one this was authored with); the scene stays on the default renderer. The unit settings
-- found are restored afterwards.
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
		renderers.current = Default_Scanline_Renderer()
		local sun = VRaySun name:"FixtureSkySun" pos:[-3000,-2000,5000] \
			target:(Targetobject name:"FixtureSkySun.Target" pos:[0,0,0])
		sun.turbidity = 4.0
		sun.ozone = 0.5
		sun.water_vapour = 1.0
		sun.intensity_multiplier = 0.8
		sun.size_multiplier = 2.0
		sun.filter_color = color 255 240 210
		sun.ground_albedo = color 90 80 70
		sun.indirect_horiz_illum = 20000.0
		sun.blend_angle = 6.0
		sun.horizon_offset = 1.0
		local sky = VRaySky name:"FixtureSkyMap"
		sky.manual_sun_node = true
		sky.sun_node = sun
		sky.sun_turbidity = 5.0
		sky.sun_ozone = 0.2
		sky.sun_water = 3.0
		sky.sun_intensity_multiplier = 0.03
		sky.sun_size_multiplier = 1.5
		sky.sun_filter_color = color 255 220 180
		sky.sun_invisible = true
		sky.sky_model = 3
		sky.indirect_horiz_illum = 30000.0
		sky.ground_albedo = color 60 50 40
		sky.blend_angle = 4.0
		sky.horizon_offset = 2.0
		environmentMap = sky
		useEnvironmentMap = false
		local sl = Skylight name:"FixtureSkyLight" pos:[0,1000,0]
		sl.sky_mode = 1
		sl.color = color 200 220 255
		sl.multiplier = 1.5
		sl.baseObject.castShadows = true
		sl.rays_per_sample = 12
		sl.ray_bias = 0.01
		local se = Skylight name:"FixtureSkyLightEnv" pos:[500,1000,0]
		se.sky_mode = 0
		se.multiplier = 0.8
		se.on = false
		local sm = Skylight name:"FixtureSkyLightMap" pos:[1000,1000,0]
		sm.sky_color_map_amt = 60.0
		sm.sky_color_map_on = true
		local b = Box name:"FixtureSkyBox" length:20 width:20 height:20 mapcoords:true
		b.material = StandardMaterial name:"FixtureSkyMtl" diffuse:(color 180 180 180)
		convertToPoly b
		makeDir @"C:\maxdrop_fixtures" all:true
		saveMaxFile @"C:\maxdrop_fixtures\environment_sky.max" quiet:true
		result = "environment_sky: " + (objects.count as string) + " objects; " + \
			((classOf renderers.current) as string) + "; use map " + (useEnvironmentMap as string) + ", map " + \
			((classOf environmentMap) as string) + " sun node " + (sky.sun_node.name) + ", sky model " + \
			(sky.sky_model as string) + "; sun " + (sun.intensity_multiplier as string) + "; skylights " + \
			(sl.sky_mode as string) + "/" + (se.sky_mode as string) + "/" + (sm.sky_mode as string)
	)
	catch
	(
		restore before
		throw()
	)
	restore before
	result
)
