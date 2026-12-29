-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- More procedural maps: Gradient Ramp beyond procedurals.ms and Tiles, which MaxDrop draws as nodes, and Speckle, Smoke,
-- Splat and Stucco, which it has no rule for. One Editable Poly box per Standard material, its diffuse map the map named
-- after the material.
-- Gradient Ramps, three flags each, the middle one off the center where the curve counts:
-- FixtureRampEaseIn, FixtureRampEaseInOut, FixtureRampEaseOut, FixtureRampSolid: Linear, interpolation type 1, 2, 3, 5,
-- (20, 40, 200) at 0, (250, 200, 30) at 37, (60, 220, 120) at 100.
-- FixtureRampCustom: the same flags, interpolation Custom: Ease In Out, Linear, Ease In.
-- FixtureRampBox, FixtureRampSpiral, FixtureRampNormal: these gradient types, interpolation Linear, black at 0,
-- (128, 128, 128) at 50, white at 100.
-- FixtureRampNoise: Linear, those flags, noise amount 0.25, size 1, regular.
-- FixtureRampMap: Linear, those flags, on the middle one the Checker FixtureRampFlagMap ((0, 255, 0) / (0, 0, 255),
-- tiling 4).
-- Tiles, mortar (10, 20, 30), tile (200, 100, 50), no variance and the seed 1234 where nothing else is said:
-- FixtureTilesStack: Tile_Type 5, line shift 0.5, 4 x 4, both gaps 2.
-- FixtureTilesRunning: Tile_Type 1, line shift 0, 4 x 4, both gaps 0.5.
-- FixtureTilesThird: Tile_Type 4, line shift 0.2, 3 across x 6 up, horizontal gap 1, vertical gap 4.
-- FixtureTilesPlanks: Tile_Type 0, line shift 0, 0 across x 5 up, both gaps 0.5.
-- FixtureTilesVariance: Tile_Type 5 with line shift 0, 4 x 4, both gaps 1, fade variance 0.4, tile (128, 128, 128).
-- FixtureTilesMap: Tile_Type 5, line shift 0.5, 4 x 4, both gaps 2, the Checker FixtureTilesBrickMap ((0, 255, 0) /
-- (0, 0, 255), tiling 3) as the tiles' map.
-- 3D maps, Object XYZ:
-- FixtureSpeckle: size 30, color 1 black, color 2 white.
-- FixtureSpeckleTiled: size 20, tiling 2 (a third of FixtureSpeckle's scale), colors (200, 60, 40), (20, 30, 160).
-- FixtureSmoke: size 2.5, 5 iterations, exponent 1.5. FixtureSplat: size 5, 4 iterations, threshold 0.2.
-- FixtureStucco: size 2.5, thickness 0.15, threshold 0.57. Color 1 black, color 2 white in the three.
-- A ramp's interpolation and a flag's map are set through the methods Digilib.dlz exports (JFlagCtlData::SetInterp and
-- SetSubtex, JGradCtlData::SetInterpType), as procedurals.ms does.
-- It also writes C:\maxdrop_fixtures\procedurals_more.maps.jsonl from the saved file loaded again, a line per box:
-- "samples" as procedurals.ms writes them (a 2D map 16 x 16; a 3D map 64 x 64 over an extent of 10, with "grid",
-- "footprint" and "stats"). A 2D map also has "lines", finer rows and columns of the same renderMap: "along" the axis
-- that runs, "at" the other coordinate, "samples" [u, v, r, g, b]; 64 along u at 0.3125 for a ramp, 256 for a Tiles
-- along u through the first and the third of 8 rows and along v through the first of 8 columns. FixtureRampNormal also
-- has "sphere": the Scanline renderer's image of a sphere made after the load, seen along -z without perspective,
-- self-illuminated by the map: [x, y, r, g, b] per pixel, x and y the pixel's center from the sphere's, in radii, to
-- 0.95.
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
  [DllImport(L, EntryPoint=\"?SetSubtex@JFlagCtlData@@QEAAXPEAVTexmap@@@Z\")] static extern void SetSubtex_(IntPtr f, IntPtr m);
  public static void SetInterp(long handle, float v) { SetInterp_(Anim((ulong)handle), 0, ref v); }
  public static void SetInterpType(long handle, int v) { SetInterpType_(Anim((ulong)handle), v); }
  public static void SetMap(long handle, long map) { SetSubtex_(Anim((ulong)handle), Anim((ulong)map)); }
}"
	local pars = dotNetObject "System.CodeDom.Compiler.CompilerParameters"
	pars.GenerateInMemory = true
	local built = (dotNetObject "Microsoft.CSharp.CSharpCodeProvider").CompileAssemblyFromSource pars #(src)
	if built.Errors.Count > 0 do throw ("procedurals_more: C# " + built.Errors.Item[0].ToString())
	local ramps = dotNetClass (built.CompiledAssembly.GetType "MaxDropGradientRamp")

	fn num x = (local s = formattedPrint (x as float) format:".6g"; if s == "-0" then "0" else s)
	-- flags: #(color, position in percent), the first at 0, the last at 100, the middle one between; custom: the three
	-- flags' interpolations, for interpType 0
	fn rampMap ramps name tp interpType flags custom:#() =
	(
		local m = Gradient_Ramp name:name
		m.Gradient_Type = tp
		local data = m.Gradient_Ramp
		local ends = #(data.Flag__1, data.Flag__3, data.Flag__2)  -- Flag__3 is the middle flag of a new ramp
		for k = 1 to 3 do ends[k].color = flags[k][1]
		data.Flag__3.position = flags[2][2]
		ramps.SetInterpType (getHandleByAnim (refs.getReference data 1)) interpType
		for k = 1 to custom.count do ramps.SetInterp (getHandleByAnim ends[k]) (custom[k] as float)
		m
	)
	fn tilesMap name tp shift across up gapU gapV fade:0.0 brick:(color 200 100 50) =
		Tiles name:name Tile_Type:tp Line_Shift:shift Horizontal_Count:across Vertical_Count:up Horizontal_Gap:gapU \
			Vertical_Gap:gapV Fade_Variance:fade Color_Variance:0.0 Random_Seed:1234 Mortar_Color:(color 10 20 30) \
			Brick_Color:brick
	fn greenBlue name tiling =
	(
		local m = Checker name:name color1:(color 0 255 0) color2:(color 0 0 255)
		m.coords.U_Tiling = m.coords.V_Tiling = tiling
		m
	)
	fn fixtureBox name m x =
	(
		local b = Box name:(name + "Box") length:10 width:10 height:10 pos:[x, 0, 0] mapcoords:true
		b.material = StandardMaterial name:name diffuse:(color 128 128 128) diffuseMap:m
		convertToPoly b
	)

	local curve = #(#(color 20 40 200, 0), #(color 250 200 30, 37.0), #(color 60 220 120, 100))
	local gray = #(#(color 0 0 0, 0), #(color 128 128 128, 50.0), #(color 255 255 255, 100))
	local noisy = rampMap ramps "FixtureRampNoise" 4 4 gray
	noisy.Noise_Type = 0
	noisy.amount = 0.25
	noisy.size = 1.0
	local withMap = rampMap ramps "FixtureRampMap" 4 4 gray
	ramps.SetMap (getHandleByAnim withMap.Gradient_Ramp.Flag__3) (getHandleByAnim (greenBlue "FixtureRampFlagMap" 4.0))
	local bricks = tilesMap "FixtureTilesMap" 5 0.5 4 4 2.0 2.0
	bricks.Bricks_Map = greenBlue "FixtureTilesBrickMap" 3.0
	local speckleTiled = Speckle name:"FixtureSpeckleTiled" size:20 color1:(color 200 60 40) color2:(color 20 30 160)
	speckleTiled.coords.tiling = [2, 2, 2]
	local maps = #(
		rampMap ramps "FixtureRampEaseIn" 4 1 curve,
		rampMap ramps "FixtureRampEaseInOut" 4 2 curve,
		rampMap ramps "FixtureRampEaseOut" 4 3 curve,
		rampMap ramps "FixtureRampSolid" 4 5 curve,
		rampMap ramps "FixtureRampCustom" 4 0 curve custom:#(1, 3, 0),
		rampMap ramps "FixtureRampBox" 1 4 gray,
		rampMap ramps "FixtureRampSpiral" 9 4 gray,
		rampMap ramps "FixtureRampNormal" 6 4 gray,
		noisy,
		withMap,
		tilesMap "FixtureTilesStack" 5 0.5 4 4 2.0 2.0,
		tilesMap "FixtureTilesRunning" 1 0.0 4 4 0.5 0.5,
		tilesMap "FixtureTilesThird" 4 0.2 3 6 1.0 4.0,
		tilesMap "FixtureTilesPlanks" 0 0.0 0 5 0.5 0.5,
		tilesMap "FixtureTilesVariance" 5 0.0 4 4 1.0 1.0 fade:0.4 brick:(color 128 128 128),
		bricks,
		Speckle name:"FixtureSpeckle" size:30 color1:black color2:white,
		speckleTiled,
		Smoke name:"FixtureSmoke" size:2.5 iterations:5 exponent:1.5 color1:black color2:white,
		Splat name:"FixtureSplat" size:5 iterations:4 threshold:0.2 color1:black color2:white,
		Stucco name:"FixtureStucco" size:2.5 thickness:0.15 threshold:0.57 color1:black color2:white)
	for k = 1 to maps.count do fixtureBox maps[k].name maps[k] ((k - 1) * 20)

	makeDir @"C:\maxdrop_fixtures" all:true
	local layout = viewport.getLayout()
	viewport.setLayout #layout_2h  -- a flat view: the file's thumbnail is 300 KB smaller, the file under 1 MB
	saveMaxFile @"C:\maxdrop_fixtures\procedurals_more.max" quiet:true
	viewport.setLayout layout
	resetMaxFile #noPrompt
	loadMaxFile @"C:\maxdrop_fixtures\procedurals_more.max" quiet:true

	-- the colors of row j (0 at the bottom: v rises) of a renderMap bitmap, from 0 to 1
	fn mapRow bm j = for c in (getPixels bm [0, bm.height - 1 - j] bm.width linear:true) collect [c.r, c.g, c.b] / 255.0
	fn sampleText u v x = "[" + num u + "," + num v + "," + num x.x + "," + num x.y + "," + num x.z + "]"
	fn joined parts =
	(
		local s = stringStream ""
		for k = 1 to parts.count do format "%%" (if k == 1 then "" else ",") parts[k] to:s
		s as string
	)
	fn grid2D mp w h =
	(
		local bm = renderMap mp into:(bitmap w h hdr:true) filter:false
		local rows = for j = 0 to h - 1 collect mapRow bm j
		close bm
		rows
	)
	-- one of the "lines": n samples along u through row k (from 0) of m rows, or along v through column k of m columns
	fn lineText mp axis n k m =
	(
		local rows = if axis == "u" then grid2D mp n m else grid2D mp m n
		local across = (k + 0.5) / m
		local parts = #()
		for i = 1 to n do
		(
			local t = (i - 0.5) / n
			append parts (if axis == "u" then sampleText t across rows[k + 1][i] else sampleText across t rows[i][k + 1])
		)
		"{\"along\":\"" + axis + "\",\"at\":" + num across + ",\"samples\":[" + joined parts + "]}"
	)
	-- the statistics of a 3D map's grays, as docs/FORMAT.md defines them, computed in doubles
	fn statsText g n sc =
	(
		local count = g.count
		local mean = 0.0d0
		for x in g do mean += x
		mean /= count
		local var = 0.0d0
		for x in g do var += (x - mean) * (x - mean)
		var /= count
		local sorted = deepCopy g
		sort sorted
		local deciles = for k = 1 to 9 collect num sorted[(k * count) / 10 + 1]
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
		"{\"mean\":" + num mean + ",\"std\":" + num (sqrt var) + ",\"deciles\":[" + joined deciles + \
			"],\"feature_length\":" + (if feature == undefined then "null" else num feature) + "}"
	)
	fn text3D mp n sc =
	(
		local bm = renderMap mp into:(bitmap n n hdr:true) filter:false scale:sc
		local parts = #()
		local g = #()
		for j = 0 to n - 1 do
		(
			local row = getPixels bm [0, n - 1 - j] n linear:true
			for i = 1 to n do
			(
				local c = row[i]
				append parts (sampleText ((i - 0.5) / n) ((j + 0.5) / n) ([c.r, c.g, c.b] / 255.0))
				append g (((c.r as double) + (c.g as double) + (c.b as double)) / 765.0d0)
			)
		)
		close bm
		"\"grid\":" + (n as string) + ",\"footprint\":{\"plane\":\"xy\",\"z\":0,\"extent\":" + num sc + "},\"stats\":" + \
			statsText g n sc + ",\"samples\":[" + joined parts + "]"
	)
	fn sphereText mp n =
	(
		local s = Sphere radius:50 segs:200 pos:[0, 0, 1000]
		s.material = StandardMaterial diffuse:(color 0 0 0) specularLevel:0 selfIllumAmount:100 diffuseMap:mp
		local cam = Freecamera orthoProjection:true fov:45 targetDistance:200 pos:[0, 0, 1200]
		renderers.current = Default_Scanline_Renderer()
		renderers.current.antiAliasing = false
		local bm = bitmap n n hdr:true
		render camera:cam outputSize:[n, n] to:bm vfb:false
		local cell = 2.0 * 200.0 * tan 22.5 / n / 50.0  -- the camera sees 2 x 200 tan(fov / 2), here in radii
		local parts = #()
		for j = 0 to n - 1 do
		(
			local row = mapRow bm j
			for i = 1 to n do
			(
				local x = (i - 0.5 - n / 2.0) * cell
				local y = (j + 0.5 - n / 2.0) * cell
				if x * x + y * y < 0.9025 do append parts (sampleText x y row[i])
			)
		)
		close bm
		delete #(s, cam)
		joined parts
	)

	local sampled = for o in (objects as array) collect o.material.diffuseMap
	local f = createFile @"C:\maxdrop_fixtures\procedurals_more.maps.jsonl"
	for mp in sampled do
	(
		local cid = (classOf mp).classID
		format "{\"name\":\"%\",\"class_id\":[\"0x%\",\"0x%\"]," mp.name (bit.intAsHex (cid[1] as integer)) \
			(bit.intAsHex (cid[2] as integer)) to:f
		if classOf mp != Gradient_Ramp and classOf mp != Tiles then format "%" (text3D mp 64 10.0) to:f
		else
		(
			local rows = grid2D mp 16 16
			local parts = #()
			for j = 1 to 16 do for i = 1 to 16 do append parts (sampleText ((i - 0.5) / 16) ((j - 0.5) / 16) rows[j][i])
			format "\"samples\":[%]," (joined parts) to:f
			local more = if classOf mp == Tiles then #(lineText mp "u" 256 0 8, lineText mp "u" 256 2 8, lineText mp "v" 256 0 8) \
				else #(lineText mp "u" 64 2 8)
			format "\"lines\":[%]" (joined more) to:f
			if mp.name == "FixtureRampNormal" do format ",\"sphere\":[%]" (sphereText mp 32) to:f
		)
		format "}\n" to:f
	)
	close f
	"procedurals_more: " + (sampled.count as string) + " maps sampled"
)
