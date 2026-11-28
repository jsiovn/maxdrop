-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- The 2D procedural maps Checker, Gradient and Gradient Ramp, and Dent (a legacy 3D map left without a rule on
-- purpose), for the procedural rules of convert/texmaps/. One Editable Poly box per Standard material, its diffuse
-- map the map named after the material:
-- FixtureCheckerDefault: Checker as created (black / white, tiling 1).
-- FixtureCheckerTiled: color 1 (200, 40, 20), color 2 (20, 60, 220), U tiling 2, V tiling 3, W angle 30.
-- FixtureCheckerSoft: color 1 (230, 200, 40), color 2 (30, 30, 120), soften 0.3.
-- FixtureCheckerNested: both sides Checkers: FixtureCheckerSide1 (255, 0, 0) / (255, 255, 0) at tiling 4,
-- FixtureCheckerSide2 (0, 0, 255) / (0, 255, 255) at tiling 2. No Bitmap: the fixture names no file.
-- FixtureGradientLinear: linear, colors (220, 30, 30), (30, 200, 60), (40, 50, 230), color 2 at 0.3, noise off.
-- FixtureGradientRadial: radial, colors (250, 240, 200), (120, 60, 20), (10, 10, 40), color 2 at 0.6, noise off.
-- FixtureRampLinear: Linear, interpolation Custom, flags (240, 40, 40) at 0 Ease In, (40, 220, 60) at 40 Solid,
-- (30, 40, 230) at 100 Ease Out.
-- FixtureRampRadial: Radial, interpolation Linear, flags (250, 250, 220) at 0, (200, 90, 20) at 30, (20, 20, 60) at
-- 100.
-- FixtureRampTiled: Linear, interpolation Linear, flags black at 0, (255, 128, 0) at 50, white at 100, U tiling 2,
-- V tiling 1.5, W angle 45.
-- FixtureDent: Dent as created.
-- Then the 3D maps, each its box after those ten: Noise at levels 4, thresholds 0.3 / 0.7, one per coordinate source:
-- FixtureNoiseRegular: regular, size 2.5, Object XYZ.
-- FixtureNoiseFractal: fractal, size 2.5, World XYZ, offset (1.5, -2, 0.75), tiling 1.5, angle z 30.
-- FixtureNoiseTurbulence: turbulence, size 0.25, explicit map channel 2 (its box gets channel 2 from a planar UVW Map).
-- FixtureCellularCircular: circular, size 2.5, spread 0.6, cell (240, 220, 120), division (200, 60, 40) / (20, 30, 60).
-- FixtureCellularChips: chips, size 2.5, spread 0.4, fractal (3 iterations), cell (240, 220, 80), division
-- (90, 30, 120) / (10, 10, 10).
-- MAXScript does not reach a Gradient Ramp flag's interpolation or the ramp's interpolation type: they are set
-- through the methods Digilib.dlz exports (JFlagCtlData::SetInterp, JGradCtlData::SetInterpType), called from a
-- small C# class compiled at run time. Flag interpolation: 0 Ease In, 1 Ease In Out, 2 Ease Out, 3 Linear, 4 Solid;
-- interpolation type: 0 Custom, then the same five from 1 (docs/FORMAT.md, "Materials and maps").
-- It also writes C:\maxdrop_fixtures\procedurals.maps.jsonl from the saved file loaded again: per map (each box's
-- diffuse map, then the sides of FixtureCheckerNested) its renderMap on a 16 x 16 grid (filter off, a float
-- bitmap, the gamma off, read linear: the stored values), one sample per cell center, u = (i + 0.5) / 16 and
-- v = (j + 0.5) / 16, v rising first by rows: [u, v, r, g, b], 256 per map, the colors from 0 to 1. A 3D map (Noise,
-- Cellular) gets a 64 x 64 grid the same way, renderMap's scale (10, the box's width; 1 for a map channel), and the
-- statistics of its gray (the mean of r, g, b) as docs/FORMAT.md defines them, computed in doubles.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	resetMaxFile #noPrompt
	IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)

	local root = getDir #maxroot
	local src = "using System; using System.Runtime.InteropServices;
public static class MaxDropGradientRamp {
  const string L = @\"" + root + "stdplugs\\Digilib.dlz\";
  const string C = @\"" + root + "core.dll\";
  [DllImport(C, EntryPoint=\"?GetAnimByHandle@Animatable@@SAPEAV1@_K@Z\")] static extern IntPtr Anim(ulong h);
  [DllImport(L, EntryPoint=\"?SetInterp@JFlagCtlData@@QEAAXHAEAM@Z\")] static extern void SetInterp_(IntPtr f, int t, ref float v);
  [DllImport(L, EntryPoint=\"?SetInterpType@JGradCtlData@@QEAAXH@Z\")] static extern void SetInterpType_(IntPtr g, int v);
  public static void SetInterp(long handle, float v) { SetInterp_(Anim((ulong)handle), 0, ref v); }
  public static void SetInterpType(long handle, int v) { SetInterpType_(Anim((ulong)handle), v); }
}"
	local pars = dotNetObject "System.CodeDom.Compiler.CompilerParameters"
	pars.GenerateInMemory = true
	local built = (dotNetObject "Microsoft.CSharp.CSharpCodeProvider").CompileAssemblyFromSource pars #(src)
	if built.Errors.Count > 0 do throw ("procedurals: C# " + built.Errors.Item[0].ToString())
	local ramps = dotNetClass (built.CompiledAssembly.GetType "MaxDropGradientRamp")

	fn num x = (local s = formattedPrint (x as float) format:".6g"; if s == "-0" then "0" else s)
	-- flags: #(color, position in percent, interpolation: set only when interpType is 0, Custom); the first at 0,
	-- the last at 100, the middle one between
	fn rampMap ramps name tp interpType flags =
	(
		local m = Gradient_Ramp name:name
		m.Gradient_Type = tp
		local data = m.Gradient_Ramp
		local ends = #(data.Flag__1, data.Flag__3, data.Flag__2)  -- Flag__3 is the middle flag of a new ramp
		for k = 1 to 3 do ends[k].color = flags[k][1]
		data.Flag__3.position = flags[2][2]
		ramps.SetInterpType (getHandleByAnim (refs.getReference data 1)) interpType
		if interpType == 0 do for k = 1 to 3 do ramps.SetInterp (getHandleByAnim ends[k]) flags[k][3]
		m
	)
	fn fixtureBox name m x =
	(
		local b = Box name:(name + "Box") length:10 width:10 height:10 pos:[x, 0, 0] mapcoords:true
		b.material = StandardMaterial name:name diffuse:(color 128 128 128) diffuseMap:m
		convertToPoly b
	)
	-- one sidecar line of a 3D map: its n x n grid at renderMap scale sc, the statistics of the gray first
	fn sample3D f mp sc n =
	(
		local bm = renderMap mp into:(bitmap n n hdr:true) filter:false scale:sc
		local rgb = #()
		local g = #()
		for j = n - 1 to 0 by -1 do
		(
			local row = getPixels bm [0, j] n linear:true  -- row 0 is the top of the map: v = 1
			for c in row do
			(
				local x = [c.r, c.g, c.b] / 255.0
				append rgb x
				append g (((c.r as double) + (c.g as double) + (c.b as double)) / 765.0d0)
			)
		)
		close bm
		local count = g.count
		local mean = 0.0d0
		for x in g do mean += x
		mean /= count
		local var = 0.0d0
		for x in g do var += (x - mean) * (x - mean)
		var /= count
		local sorted = deepCopy g
		sort sorted
		local deciles = for k = 1 to 9 collect sorted[(k * count) / 10 + 1]
		-- feature length: the first lag along a row where the autocorrelation falls below one half, interpolated
		local feature = undefined
		if var > 0 do
		(
			local prev = 1.0d0
			for lag = 1 to n - 1 while feature == undefined do
			(
				local acc = 0.0d0
				for r = 0 to n - 1 do for i = r * n + 1 to r * n + n - lag do acc += (g[i] - mean) * (g[i + lag] - mean)
				local rho = acc / (n * (n - lag)) / var
				if rho < 0.5 do feature = ((lag - 1) + (prev - 0.5) / (prev - rho)) * sc / n
				prev = rho
			)
		)
		local cid = (classOf mp).classID
		format "{\"name\":\"%\",\"class_id\":[\"0x%\",\"0x%\"],\"grid\":%" mp.name (bit.intAsHex (cid[1] as integer)) \
			(bit.intAsHex (cid[2] as integer)) n to:f
		format ",\"footprint\":{\"plane\":\"xy\",\"z\":0,\"extent\":%}" (num sc) to:f
		format ",\"stats\":{\"mean\":%,\"std\":%,\"deciles\":[" (num mean) (num (sqrt var)) to:f
		for k = 1 to 9 do format "%%" (if k == 1 then "" else ",") (num deciles[k]) to:f
		format "],\"feature_length\":%},\"samples\":[" (if feature == undefined then "null" else num feature) to:f
		for k = 1 to count do
		(
			local x = rgb[k]
			format "%[%,%,%,%,%]" (if k == 1 then "" else ",") (num (((mod (k - 1) n) + 0.5) / n)) \
				(num (((k - 1) / n + 0.5) / n)) (num x.x) (num x.y) (num x.z) to:f
		)
		format "]}\n" to:f
	)

	local tiled = Checker name:"FixtureCheckerTiled" color1:(color 200 40 20) color2:(color 20 60 220)
	tiled.coords.U_Tiling = 2.0
	tiled.coords.V_Tiling = 3.0
	tiled.coords.W_Angle = 30.0
	local side1 = Checker name:"FixtureCheckerSide1" color1:(color 255 0 0) color2:(color 255 255 0)
	side1.coords.U_Tiling = side1.coords.V_Tiling = 4.0
	local side2 = Checker name:"FixtureCheckerSide2" color1:(color 0 0 255) color2:(color 0 255 255)
	side2.coords.U_Tiling = side2.coords.V_Tiling = 2.0
	local rampTiled = rampMap ramps "FixtureRampTiled" 4 4 #(#(color 0 0 0, 0, 3), #(color 255 128 0, 50.0, 3), \
		#(color 255 255 255, 100, 3))
	rampTiled.Coordinates.U_Tiling = 2.0
	rampTiled.Coordinates.V_Tiling = 1.5
	rampTiled.Coordinates.W_Angle = 45.0
	local maps = #(
		Checker name:"FixtureCheckerDefault",
		tiled,
		Checker name:"FixtureCheckerSoft" color1:(color 230 200 40) color2:(color 30 30 120) soften:0.3,
		Checker name:"FixtureCheckerNested" map1:side1 map2:side2,
		Gradient name:"FixtureGradientLinear" color1:(color 220 30 30) color2:(color 30 200 60) \
			color3:(color 40 50 230) color2Pos:0.3 gradientType:0 noiseAmount:0.0,
		Gradient name:"FixtureGradientRadial" color1:(color 250 240 200) color2:(color 120 60 20) \
			color3:(color 10 10 40) color2Pos:0.6 gradientType:1 noiseAmount:0.0,
		rampMap ramps "FixtureRampLinear" 4 0 #(#(color 240 40 40, 0, 0), #(color 40 220 60, 40.0, 4), \
			#(color 30 40 230, 100, 2)),
		rampMap ramps "FixtureRampRadial" 8 4 #(#(color 250 250 220, 0, 3), #(color 200 90 20, 30.0, 3), \
			#(color 20 20 60, 100, 3)),
		rampTiled,
		Dent name:"FixtureDent")
	for k = 1 to maps.count do fixtureBox maps[k].name maps[k] ((k - 1) * 20)
	local fractal = Noise name:"FixtureNoiseFractal" type:1 size:2.5 levels:4.0 thresholdLow:0.3 thresholdHigh:0.7
	fractal.coords.coordType = 1  -- World XYZ
	fractal.coords.offset = [1.5, -2, 0.75]
	fractal.coords.tiling = [1.5, 1.5, 1.5]
	fractal.coords.angle = [0, 0, 30]
	local turbulence = Noise name:"FixtureNoiseTurbulence" type:2 size:0.25 levels:4.0 thresholdLow:0.3 thresholdHigh:0.7
	turbulence.coords.coordType = 2  -- explicit map channel
	turbulence.coords.mapChannel = 2
	local maps3D = #(
		Noise name:"FixtureNoiseRegular" type:0 size:2.5 levels:4.0 thresholdLow:0.3 thresholdHigh:0.7,
		fractal,
		turbulence,
		Cellular name:"FixtureCellularCircular" type:0 size:2.5 spread:0.6 cellColor:(color 240 220 120) \
			divColor1:(color 200 60 40) divColor2:(color 20 30 60),
		Cellular name:"FixtureCellularChips" type:1 size:2.5 spread:0.4 fractal:true iteration:3.0 \
			cellColor:(color 240 220 80) divColor1:(color 90 30 120) divColor2:(color 10 10 10))
	for k = 1 to maps3D.count do fixtureBox maps3D[k].name maps3D[k] ((maps.count + k - 1) * 20)
	local channel2 = getNodeByName "FixtureNoiseTurbulenceBox"
	addModifier channel2 (Uvwmap mapChannel:2)
	convertToPoly channel2

	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\procedurals.max" quiet:true
	resetMaxFile #noPrompt
	loadMaxFile @"C:\maxdrop_fixtures\procedurals.max" quiet:true

	local sampled = #()
	for o in (for o in objects collect o) do
	(
		local mp = o.material.diffuseMap
		append sampled mp
		if classOf mp == Checker and mp.map1 != undefined do join sampled #(mp.map1, mp.map2)
	)
	local f = createFile @"C:\maxdrop_fixtures\procedurals.maps.jsonl"
	fn is3D mp = classOf mp == Noise or classOf mp == Cellular
	for mp in sampled where not (is3D mp) do
	(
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
	for mp in sampled where is3D mp do sample3D f mp (if mp.coords.coordType == 2 then 1.0 else 10.0) 64
	close f
	"procedurals: " + (objects.count as string) + " objects, " + (sampled.count as string) + " maps sampled"
)
