-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- Corona's lights, sky, environment and tone mapping with Corona 12 as the current renderer (system unit
-- millimeters). CoronaLights, each with an intensity and a color of its own unless said: one per shape
-- (FixtureCrnSphere 0, radius 5; FixtureCrnRect 1, 30 x 20; FixtureCrnDisk 2, radius 8; FixtureCrnCyl 3, radius 4
-- and height 40); rectangles of 20 x 20 in intensity units 1, 2 and 3 (FixtureCrnUnit1 to 3, the intensity set
-- after the unit); FixtureCrnKelvin (color mode 1, 3200 K); FixtureCrnTex (color mode 2, a Checker
-- FixtureCrnTexMap as its texmap); FixtureCrnDir (directionality 0.7); FixtureCrnIes (IES on, fixture_crn.ies);
-- FixtureCrnHidden (not visible directly, in reflections, in refractions or in caustics, not occluding other
-- lights); FixtureCrnTwoSided (a rectangle emitting from both sides); FixtureCrnOff (off); FixtureCrnTargeted
-- (targeted: its target FixtureCrnTargeted.Target); FixtureCrnInst (an instance of FixtureCrnSphere, moved);
-- FixtureCrnTurned (a rectangle turned by eulerAngles 20 -10 30 and scaled 2, 1, 1). FixtureCrnSun: a CoronaSun
-- aimed at FixtureCrnSun.Target, intensity 0.5, size multiplier 2, color mode 0 with color (255, 200, 150), not
-- visible in reflections. The environment map is a CoronaSky FixtureCrnSky with Use Map on: intensity multiplier
-- 0.8, turbidity 3, ground color (70, 60, 50), horizon blur 0.2, altitude 500, sky model 0, sun selection mode 1
-- with FixtureCrnSun as its selected sun. The renderer: environment source 1, color (30, 60, 90); the direct,
-- reflection and refraction overrides on with (90, 30, 60), (60, 90, 30) and (10, 70, 130), a Checker
-- FixtureCrnReflMap as the reflection override's map, on; tone mapping on, ISO 200, f-stop 5.6, shutter speed 1/60,
-- and on the operators of its default stack simple exposure 1.5, white balance 5000 K, contrast 2, saturation 0.3,
-- green-magenta tint 0.1. One Editable Poly box FixtureCrnBox with a default CoronaPhysicalMtl FixtureCrnMtl. The
-- IES file is a bare file name that does not exist. Needs Corona (12, the one this was authored with). The unit
-- settings found are restored afterwards.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	local before = #(units.SystemType, units.SystemScale)
	fn restore before =
	(
		units.SystemType = before[1]
		units.SystemScale = before[2]
	)
	fn crn name shape w h x y intensity col =
	(
		local l = CoronaLight name:name pos:[x, y, 1000]
		l.shape = shape
		l.width = w
		l.height = h
		l.intensity = intensity
		l.color = col
		l
	)
	-- the operator of class cls in the renderer's tone-mapping stack (the renderer holds its last operator; each
	-- links to the one before it)
	fn operatorOf r cls =
	(
		local op = r.colorMap_pipeline
		local n = 0
		while op != undefined and classOf op != cls and n < 30 do
		(
			op = op.colorMappingOperator_nextOperator
			n += 1
		)
		if op == undefined or classOf op != cls do throw ("no " + (cls as string) + " in the tone-mapping stack")
		op
	)
	local result
	try
	(
		resetMaxFile #noPrompt
		units.SystemType = #millimeters
		units.SystemScale = 1.0
		local r = Corona()
		renderers.current = r
		local sphere = crn "FixtureCrnSphere" 0 5 5 0 0 10.0 (color 255 220 200)
		crn "FixtureCrnRect" 1 30 20 200 0 20.0 (color 200 220 255)
		crn "FixtureCrnDisk" 2 8 8 400 0 15.0 (color 220 255 200)
		crn "FixtureCrnCyl" 3 4 40 600 0 5.0 (color 255 255 200)
		local units1 = crn "FixtureCrnUnit1" 1 20 20 0 300 1.0 (color 255 255 255)
		units1.intensityUnits = 1
		units1.intensity = 100.0
		local units2 = crn "FixtureCrnUnit2" 1 20 20 200 300 1.0 (color 255 255 255)
		units2.intensityUnits = 2
		units2.intensity = 800.0
		local units3 = crn "FixtureCrnUnit3" 1 20 20 400 300 1.0 (color 255 255 255)
		units3.intensityUnits = 3
		units3.intensity = 50.0
		local kelvin = crn "FixtureCrnKelvin" 1 20 20 0 600 12.0 (color 255 255 255)
		kelvin.colorMode = 1
		kelvin.blackbodyTemp = 3200.0
		local tex = crn "FixtureCrnTex" 1 20 20 200 600 8.0 (color 255 255 255)
		tex.colorMode = 2
		tex.texmap = Checker name:"FixtureCrnTexMap"
		local dir = crn "FixtureCrnDir" 1 20 20 400 600 9.0 (color 255 255 255)
		dir.directionality = 0.7
		local ies = crn "FixtureCrnIes" 0 5 5 600 600 7.0 (color 255 255 255)
		ies.iesOn = true
		ies.iesFile = "fixture_crn.ies"
		local hidden = crn "FixtureCrnHidden" 1 20 20 0 900 6.0 (color 255 255 255)
		hidden.visibleDirectly = false
		hidden.visibleRefl = false
		hidden.visibleRefr = false
		hidden.visibleCaustics = false
		hidden.occludeOtherLights = false
		local two = crn "FixtureCrnTwoSided" 1 20 20 200 900 4.0 (color 255 255 255)
		two.twosidedEmission = true
		local dark = crn "FixtureCrnOff" 1 20 20 400 900 3.0 (color 255 255 255)
		dark.on = false
		local aimed = crn "FixtureCrnTargeted" 1 20 20 600 900 2.0 (color 255 255 255)
		aimed.targeted = true
		local inst = instance sphere
		inst.name = "FixtureCrnInst"
		inst.pos = [0, 1200, 1000]
		local turned = crn "FixtureCrnTurned" 1 20 20 200 1200 11.0 (color 255 255 255)
		rotate turned (eulerAngles 20 -10 30)
		turned.scale = [2, 1, 1]
		local sun = CoronaSun name:"FixtureCrnSun" pos:[-3000, -2000, 5000]
		sun.targeted = true
		sun.target.name = "FixtureCrnSun.Target"
		sun.target.pos = [0, 0, 0]
		sun.intensity = 0.5
		sun.sizeMultiplier = 2.0
		sun.colorMode = 0
		sun.colorDirect = color 255 200 150
		sun.visibleRefl = false
		local sky = CoronaSky name:"FixtureCrnSky"
		sky.skyModel = 0
		sky.intensityMultiplier = 0.8
		sky.turbidity = 3.0
		sky.groundColor = color 70 60 50
		sky.horizonBlur = 0.2
		sky.altitude = 500.0
		sky.sunSelectionMode = 1
		sky.selectedSun = sun
		environmentMap = sky
		useEnvironmentMap = true
		r.bg_source = 1
		r.bg_color = color 30 60 90
		r.bg_overrideDirect = true
		r.bg_colorDirect = color 90 30 60
		r.bg_overrideReflect = true
		r.bg_colorReflect = color 60 90 30
		r.bg_texmapReflect = Checker name:"FixtureCrnReflMap"
		r.bg_texmapUseReflect = true
		r.bg_overrideRefract = true
		r.bg_colorRefract = color 10 70 130
		r.colorMap_enabled = true
		r.colorMap_iso = 200.0
		r.colorMap_fStop = 5.6
		r.colorMap_shutterSpeed = 60.0
		(operatorOf r SimpleExposureOperatorPlugin).colorMappingOperator_simpleExposure = 1.5
		(operatorOf r WhiteBalanceOperatorPlugin).colorMappingOperator_colorTemperature = 5000.0
		(operatorOf r ContrastOperatorPlugin).colorMappingOperator_contrast = 2.0
		(operatorOf r SaturationOperatorPlugin).colorMappingOperator_saturation = 0.3
		(operatorOf r GreenMagentaTintOperatorPlugin).colorMappingOperator_greenMagentaTint = 0.1
		local b = Box name:"FixtureCrnBox" length:20 width:20 height:20 mapcoords:true
		b.material = CoronaPhysicalMtl name:"FixtureCrnMtl"
		convertToPoly b
		makeDir @"C:\maxdrop_fixtures" all:true
		saveMaxFile @"C:\maxdrop_fixtures\corona_lights.max" quiet:true
		result = "corona_lights: " + (objects.count as string) + " objects; " + ((classOf renderers.current) as string) + \
			"; target " + aimed.target.name + ", sun target " + sun.target.name + "; sky sun " + \
			(if sky.selectedSun == undefined then "none" else sky.selectedSun.name) + ", auto name '" + \
			sky.autoSelectedSunName + "'; units " + (units1.intensity as string) + "/" + (units2.intensity as string) + \
			"/" + (units3.intensity as string) + "; ies '" + ies.iesFile + "'"
	)
	catch
	(
		restore before
		throw()
	)
	restore before
	result
)
