-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- The plain Gradient tiled with an offset and with noise (maxdrop-em3.169), gamma off. One Editable Poly box per
-- Standard material, its diffuse map the map named after the material:
-- FixtureGradientTiledLinear: linear, colors (220, 30, 30), (30, 200, 60), (40, 50, 230), color 2 at 0.3, U / V
-- tiling 2, U offset 0.37, V offset 0.13.
-- FixtureGradientTiledRadial: radial, colors (250, 240, 200), (120, 60, 20), (10, 10, 40), color 2 at 0.6, U / V
-- tiling 2, U offset -0.12, V offset 0.38.
-- FixtureGradientNoise: FixtureGradientTiledLinear's colors at tiling 1, noise amount 0.5 (the other noise
-- parameters as created).
-- The offsets keep every sample at least 0.05 from a tile's seam whatever the offset's sign and whether it moves
-- the UV before or after the tiling. It also writes C:\maxdrop_fixtures\gradients.maps.jsonl from the saved file
-- loaded again, as tools/fixtures/procedurals.ms writes its 2D maps: per map its renderMap on a 16 x 16 grid
-- (filter off, a float bitmap, the gamma off, read linear: the stored values), one sample per cell center,
-- [u, v, r, g, b], v rising first by rows, 256 per map.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	resetMaxFile #noPrompt
	IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)

	fn num x = (local s = formattedPrint (x as float) format:".6g"; if s == "-0" then "0" else s)
	fn placed m u v uo vo =
	(
		m.coords.U_Tiling = u
		m.coords.V_Tiling = v
		m.coords.U_Offset = uo
		m.coords.V_Offset = vo
		m
	)
	local maps = #(
		placed (Gradient name:"FixtureGradientTiledLinear" color1:(color 220 30 30) color2:(color 30 200 60) \
			color3:(color 40 50 230) color2Pos:0.3 gradientType:0 noiseAmount:0.0) 2.0 2.0 0.37 0.13,
		placed (Gradient name:"FixtureGradientTiledRadial" color1:(color 250 240 200) color2:(color 120 60 20) \
			color3:(color 10 10 40) color2Pos:0.6 gradientType:1 noiseAmount:0.0) 2.0 2.0 -0.12 0.38,
		Gradient name:"FixtureGradientNoise" color1:(color 220 30 30) color2:(color 30 200 60) \
			color3:(color 40 50 230) color2Pos:0.3 gradientType:0 noiseAmount:0.5)
	for k = 1 to maps.count do
	(
		local b = Box name:(maps[k].name + "Box") length:10 width:10 height:10 pos:[(k - 1) * 20, 0, 0] mapcoords:true
		b.material = StandardMaterial name:maps[k].name diffuse:(color 128 128 128) diffuseMap:maps[k]
		convertToPoly b
	)

	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\gradients.max" quiet:true
	resetMaxFile #noPrompt
	loadMaxFile @"C:\maxdrop_fixtures\gradients.max" quiet:true
	if IDisplayGamma.colorCorrectionMode != #none do throw "gradients: the reloaded scene is not gamma off"

	local f = createFile @"C:\maxdrop_fixtures\gradients.maps.jsonl"
	for o in (for o in objects collect o) do
	(
		local mp = o.material.diffuseMap
		local bm = renderMap mp into:(bitmap 16 16 hdr:true) filter:false
		local cid = (classOf mp).classID
		local s = "{\"name\":\"" + mp.name + "\",\"class_id\":[\"0x" + (bit.intAsHex (cid[1] as integer)) + "\",\"0x" + \
			(bit.intAsHex (cid[2] as integer)) + "\"],\"samples\":["
		for j = 15 to 0 by -1 do
		(
			local row = getPixels bm [0, j] 16 linear:true  -- row 0 is the top of the map: v = 1
			for i = 1 to 16 do
			(
				local c = row[i]
				s += (if j == 15 and i == 1 then "" else ",") + "[" + num ((i - 0.5) / 16.0) + "," + \
					num ((15 - j + 0.5) / 16.0) + "," + num (c.r / 255.0) + "," + num (c.g / 255.0) + "," + \
					num (c.b / 255.0) + "]"
			)
		)
		close bm
		format "%]}\n" s to:f
	)
	close f
	"gradients: " + (objects.count as string) + " objects sampled"
)
