-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- V-Ray's utility maps, with V-Ray current (system unit millimeters, gamma off). One Editable Poly box per VRayMtl, in
-- its diffuse slot (in bump for the two FixtureEdgesRound*) the map named after the material.
-- VRayDirt, unoccluded (200, 100, 50), occluded (10, 20, 30), radius 100, distribution 1, falloff 0, mode 0, 32 subdivs
-- (not taken as samples) where nothing else is said:
-- FixtureDirt: these values. FixtureDirtWide: radius 400. FixtureDirtUniform: distribution 0.
-- FixtureDirtFalloff: falloff 1.5. FixtureDirtUniformFalloff: distribution 0, falloff 0.5.
-- FixtureDirtGrazing: distribution -5. FixtureDirtInner: mode 4. FixtureDirtInvert: invert normal, which V-Ray 5.2
-- does not save.
-- FixtureDirtSame: consider same object only.
-- FixtureDirtMaps: a VRayColor on the occluded color (0, 1, 0) at 50, on the unoccluded color (0.2, 0.4, 0.8) at 100 and
-- on the radius (0.5) at 50.
-- VRayCompTex, A a VRayColor (0.8, 0.4, 0.1) of alpha 0.4, B one of (0.25, 0.5, 0.75) and alpha 0.7:
-- FixtureComp0 to FixtureComp6, FixtureComp9, FixtureComp10: that operator. FixtureCompHalf: operator 0, multiplier 0.5.
-- VRayEdgesTex, edges (200, 100, 50):
-- FixtureEdgesWorld: width type 0, thickness 8, pixel width 3. FixtureEdgesPixels: type 1, thickness 5, pixel width 6.
-- FixtureEdgesMap: type 0, thickness 8, a VRayColor 0.5 on the thickness. FixtureEdgesRound: type 0, thickness 20, at a
-- bump amount of 30. FixtureEdgesRoundPixels: type 1, thickness 20, pixel width 3, at 100.
-- It also writes C:\maxdrop_fixtures\vray_utility_maps.measured.jsonl from the saved file loaded again: V-Ray renders,
-- seen from above without perspective, of objects made after the load and never saved. In every line "name" is the map.
-- "control": FixtureDirt on a flat floor, [r, g, b]; the script stops when it is not the unoccluded color within 1 %.
-- VRayDirt: "corner" "wall", a floor that meets a wall, two boxes; "attached", the two as one mesh; "edge", the top of a
-- box up to its outer edge. "samples": [x, r, g, b], x the distance from the wall or the edge in radii.
-- VRayCompTex: "black" and "white", the map in a VRayLightMtl of that color; "diffuse", V-Ray's diffuse filter element
-- with the map in the diffuse slot of a VRayMtl whose diffuse color is (255, 0, 255).
-- VRayEdgesTex: "pixel" the size of a pixel in units, "middle" the width of the line drawn along an edge inside a flat
-- face, "border" that of the half seen along the outer edge, in units. In bump: "samples": [distance from the outer edge
-- in units, sine of the angle between the face's normal and the one V-Ray shades with].
-- docs/FORMAT.md, "VRayDirt, VRayCompTex and VRayEdgesTex, measured", says how it renders.
-- Needs V-Ray (5.2, the one this was authored with). The unit settings found are restored afterwards.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	local folder = @"C:\maxdrop_fixtures\"
	local before = #(units.SystemType, units.SystemScale)
	fn restore before =
	(
		units.SystemType = before[1]
		units.SystemScale = before[2]
	)
	fn num x = (local s = formattedPrint (x as float) format:".6g"; if s == "-0" then "0" else s)
	fn triple p = "[" + num p.x + "," + num p.y + "," + num p.z + "]"
	fn flat name r g b alpha:1.0 =
	(
		local c = VRayColor name:name
		c.red = r
		c.green = g
		c.blue = b
		c.alpha = alpha
		c
	)
	fn dirtMap name radius:100.0 distribution:1.0 falloff:0.0 =
	(
		local d = VRayDirt name:name
		d.radius = radius
		d.unoccluded_color = color 200 100 50
		d.occluded_color = color 10 20 30
		d.distribution = distribution
		d.falloff = falloff
		d.subdivs = 32
		d.subdivs_as_samples = false
		d
	)
	fn compMap name operator =
	(
		local c = VRayCompTex name:name
		c.sourceA = flat (name + "A") 0.8 0.4 0.1 alpha:0.4
		c.sourceB = flat (name + "B") 0.25 0.5 0.75 alpha:0.7
		c.operator = operator
		c
	)
	fn edgesMap name type thickness pixels =
	(
		local e = VRayEdgesTex name:name
		e.edgesColor = color 200 100 50
		e.widthType = type
		e.thickness = thickness
		e.pixelWidth = pixels
		e
	)
	fn fixtureBox mp x bump:0 =
	(
		local m = VRayMtl name:mp.name diffuse:(color 128 128 128)
		if bump == 0 then m.texmap_diffuse = mp
		else
		(
			m.texmap_bump = mp
			m.texmap_bump_multiplier = bump
		)
		local b = Box name:(mp.name + "Box") length:10 width:10 height:10 pos:[x, 0, 0] mapcoords:true
		b.material = m
		convertToPoly b
	)

	-- V-Ray for a measurement: linear, no GI, no lights, no filter, 16 rays a pixel, the same noise in every render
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
		r.dmc_useLocalSubdivs = true
		r.dmc_earlyTermination_amount = 0.0
		r.dmc_lockNoisePattern = true
	)
	fn selfLit mp back:black = VRayLightMtl texmap:mp color:back
	fn slab x0 x1 z0 z1 =
		Box length:8000 width:(x1 - x0) height:(z1 - z0) pos:[(x0 + x1) / 2.0, 0, z0] widthsegs:1 lengthsegs:1 heightsegs:1
	-- n x n pixels of the square of the given size around (x, y), seen from above
	fn topView x y size n =
	(
		local cam = Freecamera orthoProjection:true fov:(2.0 * atan (size / 4000.0)) targetDistance:2000 pos:[x, y, 2000]
		local bm = bitmap n n hdr:true
		render camera:cam to:bm vfb:false quiet:true progressbar:false
		delete cam
		bm
	)
	fn mean bm x y w h =
	(
		local sum = [0, 0, 0]
		for j = y to y + h - 1 do for c in (getPixels bm [x, j] w linear:true) do sum += [c.r, c.g, c.b]
		sum / (255.0 * w * h)
	)
	fn center bm = (local c = mean bm (bm.width / 2 - 4) (bm.height / 2 - 4) 8 8; close bm; c)
	fn joined parts =
	(
		local s = stringStream ""
		for k = 1 to parts.count do format "%%" (if k == 1 then "" else ",") parts[k] to:s
		s as string
	)
	-- 16 strips parallel to the wall or edge at x = 0, 0.02 radii wide, at 0.05, 0.15 ... 1.55 radii
	fn stripsText radius =
	(
		local bm = topView (0.8 * radius) 0 (1.6 * radius) 160
		local parts = for i = 1 to 16 collect
		(
			local c = mean bm (10 * i - 6) 0 2 160
			"[" + num ((i - 0.5) / 10.0) + "," + num c.x + "," + num c.y + "," + num c.z + "]"
		)
		close bm
		joined parts
	)
	fn dirtText d corner =
	(
		local made = if corner == "edge" then #(slab 0 8000 -1000 0) else #(slab -4000 4000 -1000 0, slab -1000 0 0 1500)
		for o in made do o.material = selfLit d
		if corner == "attached" do
		(
			convertToMesh made[1]
			convertToMesh made[2]
			meshop.attach made[1] made[2]
			made = #(made[1])
		)
		local s = stripsText d.radius
		delete made
		"\"corner\":\"" + corner + "\",\"samples\":[" + s + "]"
	)
	-- the pixels of V-Ray's render element i, unclamped where V-Ray keeps it so
	fn element kind n x y size =
	(
		local r = renderers.current
		r.output_on = true
		r.output_getsetsfrommax = false
		r.output_width = n
		r.output_height = n
		local elements = maxOps.GetCurRenderElementMgr()
		elements.RemoveAllRenderElements()
		elements.AddRenderElement (kind())
		close (topView x y size n)
		r.output_on = false
		elements.RemoveAllRenderElements()
		vrayVFBGetChannelBitmap 3  -- after the color and the alpha channel
	)
	fn compText c =
	(
		local floor = slab -200 200 -50 0
		floor.material = selfLit c
		local dark = center (topView 0 0 160 32)
		floor.material = selfLit c back:white
		local light = center (topView 0 0 160 32)
		floor.material = VRayMtl diffuse:(color 255 0 255) texmap_diffuse:c
		local filter = center (element VRayDiffuseFilter 32 0 0 160)
		delete floor
		"\"black\":" + triple dark + ",\"white\":" + triple light + ",\"diffuse\":" + triple filter
	)
	fn edgesBox = Box length:200 width:200 height:50 pos:[0, 0, -50] widthsegs:2 lengthsegs:1 heightsegs:1
	fn edgesText e n =
	(
		local b = edgesBox()
		b.material = selfLit e
		local size = 220.0
		local bm = topView 0 30 size n
		local row = getPixels bm [0, n / 2] n linear:true
		close bm
		delete b
		local middle = 0.0, border = 0.0
		for i = 1 to n do
			if i > n / 4 and i <= 3 * n / 4 then middle += row[i].r / 200.0 else border += row[i].r / 400.0
		"\"pixel\":" + num (size / n) + ",\"middle\":" + num (middle * size / n) + ",\"border\":" + num (border * size / n)
	)
	fn roundText m =
	(
		local b = edgesBox()
		b.material = m
		local bm = element VRayBumpNormals 256 80 30 40.0
		local row = getPixels bm [0, 128] 256 linear:true
		close bm
		delete b
		-- the element's red is 0.5 - x / 2 of the normal
		local parts = #()
		for i = 9 to 256 by 8 do
			append parts ("[" + num (40.0 - (i - 0.5) * 40.0 / 256) + "," + num (1.0 - 2.0 * row[i].r / 255.0) + "]")
		joined parts
	)

	local result
	try
	(
		resetMaxFile #noPrompt
		IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)
		units.SystemType = #millimeters
		units.SystemScale = 1.0
		renderers.current = V_Ray_5__update_2_1()
		backgroundColor = black
		local inner = dirtMap "FixtureDirtInner"
		inner.mode = 4
		local invert = dirtMap "FixtureDirtInvert"
		invert.invert_normal = true
		local same = dirtMap "FixtureDirtSame"
		same.consider_same_object_only = true
		local slotted = dirtMap "FixtureDirtMaps"
		slotted.texmap_occluded_color = flat "FixtureDirtOccluded" 0 1 0
		slotted.texmap_occluded_color_multiplier = 50.0
		slotted.texmap_unoccluded_color = flat "FixtureDirtUnoccluded" 0.2 0.4 0.8
		slotted.texmap_radius = flat "FixtureDirtRadius" 0.5 0.5 0.5
		slotted.texmap_radius_multiplier = 50.0
		local maps = #(dirtMap "FixtureDirt", dirtMap "FixtureDirtWide" radius:400.0, \
			dirtMap "FixtureDirtUniform" distribution:0.0, dirtMap "FixtureDirtFalloff" falloff:1.5, \
			dirtMap "FixtureDirtUniformFalloff" distribution:0.0 falloff:0.5, \
			dirtMap "FixtureDirtGrazing" distribution:-5.0, inner, invert, same, slotted)
		for o in #(0, 1, 2, 3, 4, 5, 6, 9, 10) do append maps (compMap ("FixtureComp" + o as string) o)
		local half = compMap "FixtureCompHalf" 0
		half.multiplier = 0.5
		append maps half
		append maps (edgesMap "FixtureEdgesWorld" 0 8.0 3.0)
		append maps (edgesMap "FixtureEdgesPixels" 1 5.0 6.0)
		local thin = edgesMap "FixtureEdgesMap" 0 8.0 3.0
		thin.texmap_thickness = flat "FixtureEdgesThickness" 0.5 0.5 0.5
		append maps thin
		for k = 1 to maps.count do fixtureBox maps[k] ((k - 1) * 20)
		fixtureBox (edgesMap "FixtureEdgesRound" 0 20.0 3.0) (maps.count * 20) bump:30.0
		fixtureBox (edgesMap "FixtureEdgesRoundPixels" 1 20.0 3.0) ((maps.count + 1) * 20) bump:100.0

		makeDir folder all:true
		deleteFile (folder + "vray_utility_maps.measured.jsonl")  -- an older run's, if this one stops
		local layout = viewport.getLayout()
		viewport.setLayout #layout_2h  -- a flat view: the file's thumbnail is smaller
		saveMaxFile (folder + "vray_utility_maps.max") quiet:true
		viewport.setLayout layout
		resetMaxFile #noPrompt
		loadMaxFile (folder + "vray_utility_maps.max") quiet:true useFileUnits:true
		prepare()
		local mtls = for o in (objects as array) collect o.material
		delete (objects as array)

		local floor = slab -4000 4000 -1000 0
		floor.material = selfLit mtls[1].texmap_diffuse
		local control = center (topView 0 0 160 32)
		delete floor
		local want = [200, 100, 50] / 255.0
		for k = 1 to 3 do if abs (control[k] / want[k] - 1.0) > 0.01 do
			throw ("vray_utility_maps: the flat floor is " + (control as string))
		local lines = #("{\"name\":\"FixtureDirt\",\"control\":" + triple control + "}")
		for m in mtls do
		(
			local mp = if m.texmap_diffuse != undefined then m.texmap_diffuse else m.texmap_bump
			local head = "{\"name\":\"" + mp.name + "\","
			case classOf mp of
			(
				VRayDirt:
				(
					local corners = #("wall")
					if mp.consider_same_object_only do append corners "attached"
					if mp.mode == 4 or mp.name == "FixtureDirtInvert" do append corners "edge"
					for c in corners do append lines (head + dirtText mp c + "}")
				)
				VRayCompTex: append lines (head + compText mp + "}")
				VRayEdgesTex:
					if m.texmap_diffuse == undefined then append lines (head + "\"samples\":[" + roundText m + "]}")
					else for n in #(256, 512) do append lines (head + edgesText mp n + "}")
			)
		)
		local file = createFile (folder + "vray_utility_maps.measured.jsonl")
		for l in lines do format "%\n" l to:file
		close file
		resetMaxFile #noPrompt
		result = "vray_utility_maps: " + (mtls.count as string) + " maps, " + (lines.count as string) + " lines"
	)
	catch
	(
		restore before
		throw()
	)
	restore before
	result
)
