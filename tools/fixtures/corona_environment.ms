-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- Daylight with Corona 12 current (system unit millimeters): the renderer's environment source is 0, 3ds Max's
-- environment, and its own color (30, 60, 90) is not used. The environment map is a CoronaSky FixtureCrnDaySky, Use
-- Map on: sky model 2 (Hosek & Wilkie), intensity multiplier 0.7, turbidity 3.5, ground color (90, 80, 60), horizon
-- blur 0.1, altitude 300, its sun selection automatic (0, the default). FixtureCrnDaySun: one CoronaSun at (-3000,
-- -2000, 1312) aimed at FixtureCrnDaySun.Target at the origin, 20.0 degrees above the horizon, along no world axis,
-- intensity 0.8, size multiplier 1.5, color mode 2 (realistic, the default). FixtureCrnDayLight: a rectangle
-- CoronaLight of 400 x 300 at (800, 600, 1500), intensity 5, color (255, 220, 180). Tone mapping on, ISO 400, f-stop
-- 5.6, shutter speed 125; its operators, the first applied first: Photographic Exposure (in place of the default
-- stack's Simple Exposure), White Balance, Green-Magenta Tint, Contrast and Saturation at their defaults, Filmic
-- (highlight compression 0.3, rich shadows 0.2) switched off, Reinhard (highlight compression 2.5), ACES OT at its
-- defaults. Corona draws an id for each operator of a new stack: the script numbers them 1 to 8, or no two runs save
-- the same. Background, ambient, tint and level at their defaults. A floor FixtureCrnDayFloor (4000 x 4000, one
-- segment) and a box FixtureCrnDayBox (400 x 400 x 400) standing on its middle, both Editable Poly with mapping
-- coordinates, share the CoronaPhysicalMtl FixtureCrnDayMtl, base color (180, 180, 180). Needs Corona (12, the one
-- this was authored with). The unit settings found are restored afterwards.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	local before = #(units.SystemType, units.SystemScale)
	fn restore before =
	(
		units.SystemType = before[1]
		units.SystemScale = before[2]
	)
	-- the renderer's tone-mapping operators, the first applied first (the renderer holds the last one, each links to
	-- the one before it)
	fn operatorsOf r =
	(
		local out = #()
		local op = r.colorMap_pipeline
		while op != undefined and out.count < 30 do
		(
			insertItem op out 1
			op = op.colorMappingOperator_nextOperator
		)
		out
	)
	local result
	try
	(
		resetMaxFile #noPrompt
		units.SystemType = #millimeters
		units.SystemScale = 1.0
		local r = Corona()
		renderers.current = r
		local sun = CoronaSun name:"FixtureCrnDaySun" pos:[-3000, -2000, 1312]
		sun.targeted = true
		sun.target.name = "FixtureCrnDaySun.Target"
		sun.target.pos = [0, 0, 0]
		sun.intensity = 0.8
		sun.sizeMultiplier = 1.5
		local sky = CoronaSky name:"FixtureCrnDaySky"
		sky.skyModel = 2
		sky.intensityMultiplier = 0.7
		sky.turbidity = 3.5
		sky.groundColor = color 90 80 60
		sky.horizonBlur = 0.1
		sky.altitude = 300.0
		environmentMap = sky
		useEnvironmentMap = true
		r.bg_source = 0
		r.bg_color = color 30 60 90
		local lamp = CoronaLight name:"FixtureCrnDayLight" pos:[800, 600, 1500]
		lamp.shape = 1
		lamp.width = 400
		lamp.height = 300
		lamp.iesOn = false
		lamp.intensity = 5.0
		lamp.color = color 255 220 180
		r.colorMap_enabled = true
		r.colorMap_iso = 400.0
		r.colorMap_fStop = 5.6
		r.colorMap_shutterSpeed = 125.0
		local chain = operatorsOf r
		if classOf chain[1] != SimpleExposureOperatorPlugin do throw "the default stack does not start with Simple Exposure"
		chain[1] = PhotographicExposureOperatorPlugin()
		local filmic = FilmicOperatorPlugin()
		filmic.colorMappingOperator_highlightCompression = 0.3
		filmic.colorMappingOperator_richShadows = 0.2
		filmic.colorMappingOperator_enabled = false
		local reinhard = ReinhardOperatorPlugin()
		reinhard.colorMappingOperator_highlightCompression = 2.5
		insertItem filmic chain chain.count
		insertItem reinhard chain chain.count
		for i = 1 to chain.count do
		(
			chain[i].colorMappingOperator_nextOperator = if i == 1 then undefined else chain[i - 1]
			chain[i].colorMappingOperator_id = i
		)
		r.colorMap_pipeline = chain[chain.count]
		local mtl = CoronaPhysicalMtl name:"FixtureCrnDayMtl"
		mtl.baseColor = color 180 180 180
		local ground = Plane name:"FixtureCrnDayFloor" length:4000 width:4000 lengthsegs:1 widthsegs:1 mapcoords:true
		local b = Box name:"FixtureCrnDayBox" length:400 width:400 height:400 mapcoords:true
		for o in #(ground, b) do
		(
			o.material = mtl
			convertToPoly o
		)
		makeDir @"C:\maxdrop_fixtures" all:true
		saveMaxFile @"C:\maxdrop_fixtures\corona_environment.max" quiet:true
		result = "corona_environment: " + (objects.count as string) + " objects; " + \
			((classOf renderers.current) as string) + ", source " + (r.bg_source as string) + "; use map " + \
			(useEnvironmentMap as string) + ", map " + ((classOf environmentMap) as string) + ", auto sun '" + \
			sky.autoSelectedSunName + "'; operators"
		for op in operatorsOf r do result += " " + ((classOf op) as string) + ":" + \
			(op.colorMappingOperator_enabled as string)
	)
	catch
	(
		restore before
		throw()
	)
	restore before
	result
)
