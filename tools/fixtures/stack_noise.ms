-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- Noise modifiers on Editable Poly boxes (20 x 20 x 20, 4 x 4 x 4 segments, mapping coordinates on), Animate Noise
-- off; a scale of 7 unless said (no vertex then sits on a whole noise coordinate in the first octave, where the
-- noise is 0):
-- FixtureNoiseZ: strength on one axis, [0, 0, 5], seed 0.
-- FixtureNoiseXYZ: strength on three axes, [4, 3, 5], seed 0.
-- FixtureNoiseSeed: as FixtureNoiseXYZ with seed 7.
-- FixtureNoiseScale: as FixtureNoiseXYZ with scale 13.
-- FixtureNoiseFractal: as FixtureNoiseXYZ with fractal on, roughness 0.3, iterations 4.
-- FixtureNoiseGizmo: as FixtureNoiseXYZ with its gizmo moved by [3, -2, 4].
-- FixtureNoiseCenter: as FixtureNoiseXYZ with its center moved to [2, 1, -3].
-- FixtureNoiseUVW: as FixtureNoiseXYZ, under a UVW Map (planar).
-- One Standard material on every node.
-- It also writes C:\maxdrop_fixtures\stack_noise.eval.jsonl, the reference the oracle lacks (it holds no vertex
-- positions of a modified mesh): per node, in object space, the evaluated mesh (snapshotAsMesh: vertices, triangles,
-- smoothing groups, material IDs) under "eval"; under "probed" the same with the modifiers above the Noise switched
-- off (its output); under "below" the same with the Noise switched off too (the mesh it receives); all switched on
-- again before the save.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a fresh 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	resetMaxFile #noPrompt
	IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)

	fn num x = (local s = formattedPrint (x as float) format:".7g"; if s == "-0" then "0" else s)
	fn p3 p = "[" + num p.x + "," + num p.y + "," + num p.z + "]"
	fn meshJson o =
	(
		local ss = stringStream ""
		local m = snapshotAsMesh o
		local back = inverse o.objectTransform
		format "{\"verts\":[" to:ss
		for i = 1 to m.numverts do (if i > 1 do format "," to:ss; format "%" (p3 ((getVert m i) * back)) to:ss)
		format "],\"faces\":[" to:ss
		for f = 1 to m.numfaces do
		(
			if f > 1 do format "," to:ss
			local v = getFace m f
			format "[%,%,%]" ((v.x as integer) - 1) ((v.y as integer) - 1) ((v.z as integer) - 1) to:ss
		)
		format "],\"sg\":[" to:ss
		for f = 1 to m.numfaces do (if f > 1 do format "," to:ss; format "%" (getFaceSmoothGroup m f) to:ss)
		format "],\"mat\":[" to:ss
		for f = 1 to m.numfaces do (if f > 1 do format "," to:ss; format "%" (getFaceMatID m f) to:ss)
		format "]}" to:ss
		ss as string
	)

	fn polyBox name pos =
	(
		local b = Box name:name length:20 width:20 height:20 lengthsegs:4 widthsegs:4 heightsegs:4 mapcoords:true
		convertToPoly b
		b.pos = pos
		b
	)
	fn noised name pos strength seed scale =
	(
		local b = polyBox name pos
		local n = NoiseModifier strength:strength seed:seed scale:scale animate:false fractal:false
		addModifier b n
		#(b, n)
	)

	local cases = #()  -- #(node, the Noise, the modifiers above it)
	local xyz = [4, 3, 5]

	local z = noised "FixtureNoiseZ" [0, 0, 0] [0, 0, 5] 0 7.0
	append cases #(z[1], z[2], #())

	local a = noised "FixtureNoiseXYZ" [40, 0, 0] xyz 0 7.0
	append cases #(a[1], a[2], #())

	local s = noised "FixtureNoiseSeed" [80, 0, 0] xyz 7 7.0
	append cases #(s[1], s[2], #())

	local c = noised "FixtureNoiseScale" [0, 40, 0] xyz 0 13.0
	append cases #(c[1], c[2], #())

	local fr = noised "FixtureNoiseFractal" [40, 40, 0] xyz 0 7.0
	fr[2].fractal = true
	fr[2].roughness = 0.3
	fr[2].iterations = 4.0
	append cases #(fr[1], fr[2], #())

	local g = noised "FixtureNoiseGizmo" [80, 40, 0] xyz 0 7.0
	g[2].gizmo.position = [3, -2, 4]
	append cases #(g[1], g[2], #())

	local ce = noised "FixtureNoiseCenter" [0, 80, 0] xyz 0 7.0
	ce[2].center = [2, 1, -3]
	append cases #(ce[1], ce[2], #())

	local u = noised "FixtureNoiseUVW" [40, 80, 0] xyz 0 7.0
	local uv = Uvwmap maptype:0
	addModifier u[1] uv
	append cases #(u[1], u[2], #(uv))

	local mat = StandardMaterial name:"FixtureGrey" diffuse:(color 128 128 128)
	for o in objects do o.material = mat

	local lines = #()
	for cs in cases do
	(
		local o = cs[1]
		local whole = meshJson o
		for m in cs[3] do m.enabled = false
		local probed = meshJson o
		cs[2].enabled = false
		local below = meshJson o
		cs[2].enabled = true
		for m in cs[3] do m.enabled = true
		append lines ("{\"name\":\"" + o.name + "\",\"eval\":" + whole + ",\"probed\":" + probed + ",\"below\":" + below + "}")
	)
	for o in objects do snapshotAsMesh o  -- every stack evaluated before the save (the context boxes)

	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\stack_noise.max" quiet:true
	local f = createFile @"C:\maxdrop_fixtures\stack_noise.eval.jsonl"
	for l in lines do format "%\n" l to:f
	close f
	"stack_noise: " + (objects.count as string) + " objects"
)
