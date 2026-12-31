-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- Use Real-World Scale of a map, with V-Ray current (system unit millimeters, gamma off). Four boxes of 200 x 100 x 10:
-- FixtureRWBoxOn and FixtureRWBoxOff, a Box with Real-World Map Size on and off; FixtureRWPolyOn and FixtureRWPolyOff,
-- an Editable Poly without mapping under a UVW Map (planar, 200 x 100) with it on and off. Eight small Editable Poly
-- boxes. One VRayMtl per box, in its diffuse slot the map named after it; the images are fixture_dome.png
-- (tests/fixtures/, red, green, blue, white above cyan, magenta, yellow, black; the file holds the bare name):
-- FixtureRWPlainChecker: the switch off, tiling 2.5 x 2; the control.
-- FixtureRWChecker: a size of 80 x 50, offset 10, 7. FixtureRWBitmap: a Bitmap, the same.
-- FixtureRWPlainBitmap: the switch off, tiling 1/80 x 1/50, offset 10, 7: the values FixtureRWBitmap stores.
-- FixtureRWBitmapTurned: as FixtureRWBitmap, W angle 30. FixtureRWBitmapOnce: its U tile off. FixtureRWBitmapMirror:
-- its U mirror on. FixtureRWBitmapTiles: the switch on, tiling 2.5 x 2 (a size of 0.4 x 0.5), offset 0.05, 0.
-- FixtureRWVRayBitmap: a VRayBitmap as FixtureRWBitmapTurned.
-- FixtureRWCorona, FixtureRWCoronaTurned: a CoronaBitmap, a size of 80 x 50, offset 10, 7, W angle 0 and 30.
-- FixtureRWCoronaPlain: a CoronaBitmap without the switch, tiling 2.5 x 2, offset 0.05, 0, W angle 30.
-- It saves to C:\maxdrop_fixtures\realworld_maps\, a folder of its own: keep fixture_dome.png out of it, or the file
-- stores its path. Beside the scene it writes realworld_maps.measured.jsonl from the saved file loaded again: V-Ray
-- renders of the four boxes' tops, seen from above without perspective, with each map in turn in a white VRayLightMtl
-- (white is also where the map draws nothing). One line per map and box, x and y in units from the top's lower left
-- corner, a color as a letter (K black, R, G, B, C, M, Y, W white); the three maps of tiling 2.5 x 2 on the two boxes
-- with the switch off alone (on FixtureRWBoxOn their cells are finer than a pixel):
-- "u" and "v": where the color changes along y = 12.75 and along x = 17.25, to half a unit.
-- "rows": the colors at x = 5.25, 15.25 ... 195.25, a string for each y = 94.75, 84.75 ... 4.75.
-- The script stops when the control's cells on FixtureRWBoxOff are not where its tiling puts them.
-- docs/FORMAT.md, "Real-world scale, measured", has the rule.
-- Needs V-Ray (5.2) and Corona (12), the ones this was authored with. The unit settings found are restored afterwards.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	local folder = @"C:\maxdrop_fixtures\realworld_maps\"
	local picture = pathConfig.normalizePath \
		((getFilenamePath (getSourceFileName())) + @"..\..\tests\fixtures\fixture_dome.png")
	local before = #(units.SystemType, units.SystemScale)
	fn restore before =
	(
		units.SystemType = before[1]
		units.SystemScale = before[2]
	)
	-- the coordinates of a Checker, a Bitmap or a VRayBitmap; w and h a size with real on, else a tiling
	fn place m real w h u v angle:0.0 =
	(
		local c = m.coords
		c.realWorldScale = real
		c.U_Tiling = if real then 1.0 / w else w
		c.V_Tiling = if real then 1.0 / h else h
		c.U_Offset = u
		c.V_Offset = v
		c.W_angle = angle
		m
	)
	fn picMap name = Bitmaptexture name:name filename:"fixture_dome.png"
	fn coronaMap name real w h u v angle:0.0 =
	(
		local c = CoronaBitmap name:name filename:"fixture_dome.png"
		c.realWorldScale = real  -- first: with it on, MAXScript's uvwScale is the size
		c.uvwScale = [w, h, 1]
		c.uvwOffset = [u, v, 0]
		c.wAngle = angle
		c
	)
	fn slab name x y = Box name:name length:100 width:200 height:10 pos:[x, y, 0] lengthsegs:1 widthsegs:1 heightsegs:1 \
		mapcoords:true
	fn uvwBox name x y real =
	(
		local b = slab name x y
		b.mapcoords = false
		convertToPoly b
		local m = Uvwmap maptype:0 length:100 width:200
		addModifier b m
		m.realWorldMapSize = real
		b
	)
	fn prepare =
	(
		local r = renderers.current
		r.colorMapping_type = 0
		r.colorMapping_gamma = 1.0
		r.colorMapping_clampOutput = false
		r.colorMapping_subpixel = false
		r.options_defaultLights = 0
		r.gi_on = false
		r.filter_on = false
		r.system_frameStamp_on = false
		r.imageSampler_type = 1
		r.twoLevel_baseSubdivs = 4
		r.twoLevel_fineSubdivs = 4
		r.twoLevel_adaptiveEnable = false
		r.dmc_lockNoisePattern = true
	)
	fn letter c =
	(
		local names = #("K", "R", "G", "Y", "B", "M", "C", "W")
		names[1 + (if c.r > 127.5 then 1 else 0) + (if c.g > 127.5 then 2 else 0) + (if c.b > 127.5 then 4 else 0)]
	)
	-- the top of box b, 200 x 200 units on 400 x 400 pixels: colors[j][i] at x = i / 2 - 0.25, y = j / 2 - 0.25
	fn topOf b =
	(
		local cam = Freecamera orthoProjection:true fov:(2.0 * atan (200 / 4000.0)) targetDistance:2000
		cam.pos = b.pos + [0, 0, 2010]
		local bm = bitmap 400 400 hdr:true
		render camera:cam to:bm vfb:false quiet:true progressbar:false
		delete cam
		local colors = for j = 1 to 200 collect (for c in (getPixels bm [0, 300 - j] 400 linear:true) collect letter c)
		close bm
		colors
	)
	-- [0.0, first color], then [place, next color] where the color changes
	fn changes line =
	(
		local places = #(0.0), names = #(line[1])
		for i = 2 to line.count where line[i] != line[i - 1] do
		(
			append places ((i - 1) / 2.0)
			append names line[i]
		)
		#(places, names)
	)
	fn changesText c =
	(
		local s = stringStream ""
		for i = 1 to c[1].count do
			format "%[%,\"%\"]" (if i == 1 then "" else ",") (formattedPrint c[1][i] format:".4g") c[2][i] to:s
		"[" + (s as string) + "]"
	)
	fn along colors = changes colors[26]
	fn up colors =
	(
		local line = #()
		for j = 1 to 200 do append line colors[j][35]
		changes line
	)
	fn rowText colors j =
	(
		local row = ""
		for i = 11 to 391 by 20 do row += colors[j][i]
		row
	)
	fn lineText m b =
	(
		b.material = VRayLightMtl texmap:m color:white
		local colors = topOf b
		local rows = ""
		for j = 190 to 10 by -20 do rows += (if j == 190 then "" else ",") + "\"" + rowText colors j + "\""
		"{\"name\":\"" + m.name + "\",\"box\":\"" + b.name + "\",\"u\":" + changesText (along colors) + \
			",\"v\":" + changesText (up colors) + ",\"rows\":[" + rows + "]}"
	)

	local result
	try
	(
		if not doesFileExist picture do throw ("realworld_maps: no " + picture)
		resetMaxFile #noPrompt
		IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)
		units.SystemType = #millimeters
		units.SystemScale = 1.0
		renderers.current = V_Ray_5__update_2_1()
		backgroundColor = black
		local once = place (picMap "FixtureRWBitmapOnce") true 80.0 50.0 10.0 7.0
		once.coords.U_Tile = false
		local mirrored = place (picMap "FixtureRWBitmapMirror") true 80.0 50.0 10.0 7.0
		mirrored.coords.U_Mirror = true
		local maps = #(place (Checker name:"FixtureRWPlainChecker") false 2.5 2.0 0.0 0.0, \
			place (Checker name:"FixtureRWChecker") true 80.0 50.0 10.0 7.0, \
			place (picMap "FixtureRWBitmap") true 80.0 50.0 10.0 7.0, \
			place (picMap "FixtureRWPlainBitmap") false (1.0 / 80) (1.0 / 50) 10.0 7.0, \
			place (picMap "FixtureRWBitmapTurned") true 80.0 50.0 10.0 7.0 angle:30.0, once, mirrored, \
			place (picMap "FixtureRWBitmapTiles") true 0.4 0.5 0.05 0.0, \
			place (VRayBitmap name:"FixtureRWVRayBitmap" HDRIMapName:"fixture_dome.png") true 80.0 50.0 10.0 7.0 angle:30.0, \
			coronaMap "FixtureRWCorona" true 80.0 50.0 10.0 7.0, \
			coronaMap "FixtureRWCoronaTurned" true 80.0 50.0 10.0 7.0 angle:30.0, \
			coronaMap "FixtureRWCoronaPlain" false 2.5 2.0 0.05 0.0 angle:30.0)
		local boxOn = slab "FixtureRWBoxOn" 0 0
		boxOn.realWorldMapSize = true
		local boxOff = slab "FixtureRWBoxOff" 300 0
		boxOff.realWorldMapSize = false
		local made = #(boxOn, boxOff, uvwBox "FixtureRWPolyOn" 0 200 true, uvwBox "FixtureRWPolyOff" 300 200 false)
		for k = 5 to maps.count do
		(
			local b = Box name:(maps[k].name + "Box") length:20 width:20 height:20 pos:[(k - 5) * 40, -150, 0] mapcoords:true
			convertToPoly b
			append made b
		)
		for k = 1 to maps.count do
			made[k].material = VRayMtl name:maps[k].name diffuse:(color 128 128 128) texmap_diffuse:maps[k]

		makeDir folder all:true
		deleteFile (folder + "realworld_maps.measured.jsonl")  -- an older run's, if this one stops
		local layout = viewport.getLayout()
		viewport.setLayout #layout_2h  -- a flat view: the file's thumbnail is smaller
		saveMaxFile (folder + "realworld_maps.max") quiet:true
		viewport.setLayout layout
		resetMaxFile #noPrompt
		loadMaxFile (folder + "realworld_maps.max") quiet:true useFileUnits:true
		prepare()
		local boxes = for n in #("FixtureRWBoxOn", "FixtureRWBoxOff", "FixtureRWPolyOn", "FixtureRWPolyOff") collect
			getNodeByName n
		maps = for name in (for m in maps collect m.name) collect
		(
			local found
			for o in (objects as array) where o.material.name == name do found = o.material.texmap_diffuse
			found
		)
		for o in (objects as array) where findItem boxes o == 0 do delete o
		for m in maps do case classOf m of
		(
			Bitmaptexture: m.filename = picture
			VRayBitmap: m.HDRIMapName = picture
			CoronaBitmap: m.filename = picture
		)

		boxes[2].material = VRayLightMtl texmap:maps[1]
		local cells = topOf boxes[2]
		local got = #((along cells)[1], (up cells)[1])
		local want = #(#(0.0, 20.0, 60.0, 100.0, 140.0, 180.0), #(0.0, 25.0, 50.0, 75.0))
		for k = 1 to 2 do
		(
			local good = got[k].count == want[k].count
			if good do for i = 1 to want[k].count where abs (got[k][i] - want[k][i]) > 0.5 do good = false
			if not good do throw ("realworld_maps: the plain Checker changes at " + (got as string))
		)
		local lines = #()
		local fine = #("FixtureRWPlainChecker", "FixtureRWBitmapTiles", "FixtureRWCoronaPlain")
		for m in maps do for b in boxes where findItem fine m.name == 0 or matchPattern b.name pattern:"*Off" do
			append lines (lineText m b)
		local file = createFile (folder + "realworld_maps.measured.jsonl")
		for l in lines do format "%\n" l to:file
		close file
		resetMaxFile #noPrompt
		result = "realworld_maps: " + (maps.count as string) + " maps, " + (lines.count as string) + " lines"
	)
	catch
	(
		restore before
		throw()
	)
	restore before
	result
)
