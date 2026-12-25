-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- Measures how far V-Ray moves the surface of every node of a displacement fixture (docs/FORMAT.md, "Displacement,
-- measured"):
--
--   fileIn @"<repo>\tools\fixtures\displacement_heights.ms"
--   MaxDropHeights.measureFile @"<repo>\tests\fixtures\displacement_vray.max" @"<out>\displacement_vray.heights.jsonl"
--
-- Each node is rendered alone from straight above by an orthographic camera with a VRayZDepth element: a distance per
-- pixel, so a height. Read are five points of its top, the middles of the height map's bands (at 0.1, 0.3, 0.5, 0.7 and
-- 0.9 of its own width, half its depth), as the difference of two renders: as the scene is, and with nothing
-- displaced (the modifier's amount and shift 0, which keeps what a subdivision does to the mesh; without such a
-- modifier the renderer's displacement switch off). A move is in scene units, up along Z.
-- One line of JSON per node, in scene order: "bands" (the five moves, dark to light), "move" where the five agree
-- within 0.01 (a map of one value, no displacement), or "not_measured" with the reason: a top that is not flat when
-- nothing is displaced moves straight up in its middle only.
-- The control comes first: FixtureDVControl's white map at amount 5 has to move its top by 5 within 0.03. A scene is
-- refused without it, and one without that node (displacement_vray_dense) until another passed in the session.
-- The image must lie beside the scene. It resets the scene: run it in a 3ds Max session with nothing to keep, with
-- V-Ray (5, the one this was written with), as `3dsmaxbatch` does.
global MaxDropHeights

struct MaxDropHeightsStruct
(
	pixels = 512,
	far = 200.0,  -- the camera's height, and the depth element's range
	control = #("FixtureDVControl", 5.0, 0.03),
	passed = false,  -- the control, in this session
	-- no five heights on top of these: why
	notMeasured = #( \
		#("FixtureDVWater", "a water level cuts the surface away"), \
		#("FixtureDVVector", "vector displacement moves the surface sideways"), \
		#("FixtureDVChecker", "a Checker has no bands") \
	),
	-- a map laid out otherwise: its bands lie along the depth, at these fractions
	alongDepth = #(#("FixtureDVType0Channel", #(0.3, 0.4, 0.5, 0.6, 0.7))),
	cam,

	fn num x =
	(
		local s = formattedPrint (x as float) format:".3f"
		if s == "-0.000" then "0" else trimRight (trimRight s "0") "."
	),

	-- V-Ray set up to give a depth per pixel, unfiltered, through its own frame buffer
	fn prepare =
	(
		local r = renderers.current
		r.output_on = true
		r.output_getsetsfrommax = false
		r.output_width = pixels
		r.output_height = pixels
		r.system_frameStamp_on = false
		r.options_defaultLights = 0
		r.gi_on = false
		r.filter_on = false
		local elements = maxOps.GetCurRenderElementMgr()
		elements.RemoveAllRenderElements()
		elements.AddRenderElement (VRayZDepth zdepth_min:0.0 zdepth_max:far clamp_zdepth:false invert_zdepth:false \
			filterOn:false)
		cam = Targetcamera name:"HeightsCam" target:(Targetobject name:"HeightsCam.Target")
		cam.orthoProjection = true
	),

	-- the depth image of node o alone: #(bitmap, its middle, its width in units)
	fn depth o =
	(
		hide (for x in objects where not (matchPattern x.name pattern:"HeightsCam*") collect x)
		unhide o
		local middle = (o.min + o.max) / 2.0
		local size = 1.4 * (amax (o.max.x - o.min.x) (o.max.y - o.min.y)) + 8.0
		cam.pos = [middle.x, middle.y, far]
		cam.target.pos = [middle.x, middle.y, 0]
		cam.fov = 2.0 * atan (0.5 * size / far)
		local bm = bitmap pixels pixels hdr:true
		render camera:cam to:bm vfb:false quiet:true progressbar:false
		close bm
		-- after the color and the alpha channel come the elements
		#(vrayVFBGetChannelBitmap 3, middle, size)
	),

	-- the surface's height above world point p: the mean of 3 x 3 pixels
	fn heightAt image p =
	(
		local x = (((p.x - image[2].x) / image[3] + 0.5) * pixels) as integer
		local y = ((0.5 - (p.y - image[2].y) / image[3]) * pixels) as integer
		local total = 0.0
		for k = -1 to 1 do for c in (getPixels image[1] [x - 1, y + k] 3 linear:true) do total += c.r
		far - total / 9.0 / 255.0 * far
	),

	fn displacementOf o =
	(
		for m in o.modifiers where (classOf m) == VRayDisplacementMod do return m
		undefined
	),

	-- the middles of the five bands on o's top, in world space
	fn bandPoints o =
	(
		local fractions = #(0.1, 0.3, 0.5, 0.7, 0.9), axis = 1
		for x in alongDepth where x[1] == o.name do
		(
			fractions = x[2]
			axis = 2
		)
		local low = [1e9, 1e9, 1e9], high = -low
		local t = o.mesh  -- object space; snapshotAsMesh would displace it by the material's slot
		for i = 1 to t.numverts do
		(
			local v = getVert t i
			for k = 1 to 3 do
			(
				low[k] = amin low[k] v[k]
				high[k] = amax high[k] v[k]
			)
		)
		for f in fractions collect
		(
			local p = (low + high) / 2.0
			p[axis] = low[axis] + f * (high[axis] - low[axis])
			p.z = high.z
			p * o.objectTransform
		)
	),

	fn heights o points = (local image = depth o; for p in points collect heightAt image p),

	-- the heights at points with nothing displaced
	fn flat o points =
	(
		local m = displacementOf o
		if m == undefined or not m.enabled or (m.texmap == undefined and not m.useObjectMtl) then
		(
			local r = renderers.current, was = r.options_displacement
			r.options_displacement = false
			local out = heights o points
			r.options_displacement = was
			out
		)
		else
		(
			local was = #(m.amount, m.shift, m.waterLevelOn)
			m.amount = 0.0
			m.shift = 0.0
			m.waterLevelOn = false
			local out = heights o points
			m.amount = was[1]
			m.shift = was[2]
			m.waterLevelOn = was[3]
			out
		)
	),

	fn spread values = (amax values) - (amin values),

	fn record o =
	(
		local head = "{\"node\":\"" + o.name + "\","
		for x in notMeasured where x[1] == o.name do return head + "\"not_measured\":\"" + x[2] + "\"}"
		local points = bandPoints o
		local up = heights o points, base = flat o points
		local d = for k = 1 to points.count collect up[k] - base[k]
		if (spread base) > 0.01 then
			head + "\"not_measured\":\"its top is not flat: its middle moves up by " + (num d[3]) + "\"}"
		else if (spread d) < 0.01 then head + "\"move\":" + (num d[3]) + "}"
		else
		(
			local s = ""
			for k = 1 to d.count do s += (if k > 1 then "," else "") + (num d[k])
			head + "\"bands\":[" + s + "]}"
		)
	),

	fn loadScene path =
	(
		resetMaxFile #noPrompt
		if not (loadMaxFile path useFileUnits:true quiet:true) do
			throw ("MaxDrop heights: cannot load " + (filenameFromPath path))
		if not (doesFileExist ((getFilenamePath path) + "fixture_heights.png")) do
			throw "MaxDrop heights: no fixture_heights.png beside the scene"
		prepare()
		for o in objects where not (matchPattern o.name pattern:"HeightsCam*") collect o
	),

	fn measureFile path out =
	(
		local nodes = loadScene path
		local check = getNodeByName control[1]
		local s = ""
		if check != undefined then
		(
			passed = false
			local points = bandPoints check
			local up = heights check points, base = flat check points
			for k = 1 to points.count where abs (up[k] - base[k] - control[2]) > control[3] do
				throw ("MaxDrop heights: the control moved by " + (num (up[k] - base[k])))
			passed = true
			s = ", control " + (num (up[3] - base[3]))
		)
		else if not passed do throw "MaxDrop heights: no control in this scene and none passed before: measure its scene first"
		local lines = for o in nodes collect record o
		local file = createFile out
		for l in lines do format "%\n" l to:file
		close file
		resetMaxFile #noPrompt
		"heights: " + (lines.count as string) + " nodes" + s
	)
)

MaxDropHeights = MaxDropHeightsStruct()
