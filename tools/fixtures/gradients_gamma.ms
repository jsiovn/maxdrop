-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- The plain Gradient with the gamma ON (2.2, files in and out 2.2; maxdrop-em3.169). One Editable Poly box per
-- Standard material, its diffuse map the map named after the material:
-- FixtureGradientGammaRamp: linear, colors (250, 230, 40), (120, 20, 160), (5, 30, 10), color 2 at 0.4: dark to
-- bright, so interpolating the stored swatches and interpolating them decoded differ by far more than a 255th.
-- FixtureGradientGammaFlat: linear, its three colors 128 grey: the control (a swatch's internal value with the gamma
-- on is the stored one, 0.502: docs/FORMAT.md, "Scene gamma").
-- It also writes C:\maxdrop_fixtures\gradients_gamma.maps.jsonl from the saved file loaded again, as
-- tools/fixtures/procedurals.ms writes its 2D maps (renderMap on a 16 x 16 grid, filter off, a float bitmap, read
-- linear), here with the gamma on: [u, v, r, g, b], v rising first by rows, 256 per map.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene and sets the Gamma/LUT
-- preferences, so run it in a 3ds Max session with nothing to keep, then sanitize and check the saved file before
-- it goes into tests/fixtures/.
(
	resetMaxFile #noPrompt
	IDisplayGamma.colorCorrectionMode = #gamma
	IDisplayGamma.gamma = 2.2
	fileInGamma = 2.2
	fileOutGamma = 2.2

	fn num x = (local s = formattedPrint (x as float) format:".6g"; if s == "-0" then "0" else s)
	local grey = color 128 128 128
	local maps = #(
		Gradient name:"FixtureGradientGammaRamp" color1:(color 250 230 40) color2:(color 120 20 160) \
			color3:(color 5 30 10) color2Pos:0.4 gradientType:0 noiseAmount:0.0,
		Gradient name:"FixtureGradientGammaFlat" color1:grey color2:grey color3:grey color2Pos:0.5 gradientType:0 \
			noiseAmount:0.0)
	for k = 1 to maps.count do
	(
		local b = Box name:(maps[k].name + "Box") length:10 width:10 height:10 pos:[(k - 1) * 20, 0, 0] mapcoords:true
		b.material = StandardMaterial name:maps[k].name diffuse:(color 128 128 128) diffuseMap:maps[k]
		convertToPoly b
	)

	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\gradients_gamma.max" quiet:true
	resetMaxFile #noPrompt
	loadMaxFile @"C:\maxdrop_fixtures\gradients_gamma.max" quiet:true
	if IDisplayGamma.colorCorrectionMode != #gamma do throw "gradients_gamma: the reloaded scene is not gamma on"

	local f = createFile @"C:\maxdrop_fixtures\gradients_gamma.maps.jsonl"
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
	"gradients_gamma: " + (objects.count as string) + " objects sampled"
)
