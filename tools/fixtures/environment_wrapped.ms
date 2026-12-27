-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- An environment map behind a Color Correction, with V-Ray current (system unit millimeters, gamma off): the scene of
-- environment_vray_map with a map around its image, and a second one in V-Ray's GI override.
-- The environment map is the Color Correction FixtureEnvWrapSlot (hue shift 40, saturation -40, brightness 10) over the
-- Bitmap FixtureEnvWrapSlotBitmap; the GI override, on, holds FixtureEnvWrapGI (hue shift -60, saturation -80,
-- brightness -10) over FixtureEnvWrapGIBitmap. Both images are fixture_dome.png (tests/fixtures/, red, green, blue,
-- white above cyan, magenta, yellow, black), in spherical environment mapping, U offset 0.15. Use Map on. The other
-- three overrides are off. The background color (200, 120, 40) is not in the image. A floor FixtureEnvWrapFloor
-- (4000 x 4000) and a box FixtureEnvWrapBox (400 x 400 x 400), both Editable Poly, share the VRayMtl FixtureEnvWrapMtl.
-- It saves to C:\maxdrop_fixtures\environment_wrapped\, a folder of its own: keep fixture_dome.png out of it, or the
-- file stores its path. Beside the scene it writes environment_wrapped.measured.jsonl from the saved file loaded again:
-- V-Ray renders, colors as [r, g, b], a line per "case":
-- "none", the two Bitmaps without a Color Correction; "default", each under a new Color Correction; "fixture", as
-- saved.
-- "toward": the background 20 degrees above the horizon toward +X, -X and -Y. "floor": a white floor made after the
-- load alone under the environment. "floor_slot": the same with the GI override off.
-- The script stops when "default" is more than 1 % from "none".
-- docs/FORMAT.md, "A map behind a Color Correction in the environment, measured", says how it renders.
-- Needs V-Ray (5.2, the one this was authored with). The unit settings found are restored afterwards.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	local folder = @"C:\maxdrop_fixtures\environment_wrapped\"
	local picture = pathConfig.normalizePath \
		((getFilenamePath (getSourceFileName())) + @"..\..\tests\fixtures\fixture_dome.png")
	local before = #(units.SystemType, units.SystemScale)
	fn restore before =
	(
		units.SystemType = before[1]
		units.SystemScale = before[2]
	)
	fn num x = (local s = formattedPrint (x as float) format:".4f"; if s == "-0.0000" then "0.0000" else s)
	fn triple p = "[" + num p.x + "," + num p.y + "," + num p.z + "]"
	fn picMap name =
	(
		local b = Bitmaptexture name:name filename:"fixture_dome.png"
		b.coords.mappingType = 1  -- environment
		b.coords.mapping = 0  -- spherical
		b.coords.U_Offset = 0.15
		b
	)
	fn corrected name hue saturation brightness =
	(
		local c = ColorCorrection name:name
		c.map = picMap (name + "Bitmap")
		c.hueShift = hue
		c.saturation = saturation
		c.brightness = brightness
		c
	)
	fn center cam n =
	(
		local bm = bitmap n n hdr:true
		render camera:cam to:bm vfb:false quiet:true progressbar:false
		local sum = [0, 0, 0]
		for y = n / 2 - 4 to n / 2 + 3 do for c in (getPixels bm [n / 2 - 4, y] 8 linear:true) do sum += [c.r, c.g, c.b]
		close bm
		sum / 64.0 / 255.0
	)
	fn looking eye aim angle =
		Targetcamera pos:eye fov:angle target:(Targetobject pos:aim)
	fn removeCam cam =
	(
		local aim = cam.target
		delete cam
		if isValidNode aim do delete aim
	)
	fn prepare =
	(
		local r = renderers.current
		r.colorMapping_type = 0
		r.colorMapping_gamma = 1.0
		r.colorMapping_clampOutput = false
		r.colorMapping_subpixel = false
		r.options_defaultLights = 0
		r.gi_on = true
		r.gi_primary_type = 2  -- brute force
		r.gi_secondary_type = 0  -- none
		r.filter_on = false
		r.system_frameStamp_on = false
		r.imageSampler_type = 1
		r.twoLevel_baseSubdivs = 32
		r.twoLevel_fineSubdivs = 32
		r.twoLevel_adaptiveEnable = false
		r.dmc_lockNoisePattern = true
	)
	-- #(toward +X, -X, -Y, floor, floor without the GI override)
	fn lightOf slotMap giMap =
	(
		local r = renderers.current
		environmentMap = slotMap
		useEnvironmentMap = true
		r.environment_gi_map = giMap
		local eye = [0, 0, 300000]
		local found = #()
		for d in #([1, 0], [-1, 0], [0, -1]) do
		(
			local cam = looking eye (eye + 1000 * [d.x * cos 20, d.y * cos 20, sin 20]) 1.25
			append found (center cam 16)
			removeCam cam
		)
		local cam = looking [0, 0, 900] [0, 0, 0] 60
		r.environment_gi_on = true
		append found (center cam 64)
		r.environment_gi_on = false
		append found (center cam 64)
		r.environment_gi_on = true
		removeCam cam
		found
	)
	fn lineText name found =
		"{\"case\":\"" + name + "\",\"toward\":{\"+X\":" + triple found[1] + ",\"-X\":" + triple found[2] + ",\"-Y\":" + \
			triple found[3] + "},\"floor\":" + triple found[4] + ",\"floor_slot\":" + triple found[5] + "}"

	local result
	try
	(
		if not doesFileExist picture do throw ("environment_wrapped: no " + picture)
		resetMaxFile #noPrompt
		IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)
		units.SystemType = #millimeters
		units.SystemScale = 1.0
		local r = V_Ray_5__update_2_1()
		renderers.current = r
		r.environment_gi_on = true
		r.environment_gi_map = corrected "FixtureEnvWrapGI" -60.0 -80.0 -10.0
		r.environment_gi_map_on = true
		r.environment_rr_on = false
		r.environment_refract_on = false
		r.environment_secondaryMatte_on = false
		backgroundColor = color 200 120 40
		environmentMap = corrected "FixtureEnvWrapSlot" 40.0 -40.0 10.0
		useEnvironmentMap = true
		local mtl = VRayMtl name:"FixtureEnvWrapMtl" diffuse:(color 180 180 180)
		local ground = Plane name:"FixtureEnvWrapFloor" length:4000 width:4000 lengthsegs:1 widthsegs:1 mapcoords:true
		local b = Box name:"FixtureEnvWrapBox" length:400 width:400 height:400 mapcoords:true
		for o in #(ground, b) do
		(
			o.material = mtl
			convertToPoly o
		)
		makeDir folder all:true
		deleteFile (folder + "environment_wrapped.measured.jsonl")  -- an older run's, if this one stops
		local layout = viewport.getLayout()
		viewport.setLayout #layout_2h  -- a flat view: the file's thumbnail is smaller
		saveMaxFile (folder + "environment_wrapped.max") quiet:true
		viewport.setLayout layout
		resetMaxFile #noPrompt
		loadMaxFile (folder + "environment_wrapped.max") quiet:true useFileUnits:true
		prepare()
		delete (objects as array)
		Plane length:20000 width:20000 lengthsegs:1 widthsegs:1 material:(VRayMtl diffuse:white reflection:black)
		local wraps = #(environmentMap, renderers.current.environment_gi_map)
		for w in wraps do
		(
			local c = w.map.coords
			if c.mappingType != 1 or c.mapping != 0 do throw ("environment_wrapped: " + w.name + " is not over a spherical map")
			w.map.filename = picture
		)
		local none = lightOf wraps[1].map wraps[2].map
		local plain = lightOf (ColorCorrection map:wraps[1].map) (ColorCorrection map:wraps[2].map)
		for k = 1 to none.count do for i = 1 to 3 do if abs (plain[k][i] - none[k][i]) > 0.01 * (amax none[k][i] 0.1) do
			throw ("environment_wrapped: a default Color Correction gives " + (plain as string) + ", not " + (none as string))
		local lines = #(lineText "none" none, lineText "default" plain, lineText "fixture" (lightOf wraps[1] wraps[2]))
		local file = createFile (folder + "environment_wrapped.measured.jsonl")
		for l in lines do format "%\n" l to:file
		close file
		resetMaxFile #noPrompt
		result = "environment_wrapped: " + (lines.count as string) + " lines"
	)
	catch
	(
		restore before
		throw()
	)
	restore before
	result
)
