-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- Corona's displacement (docs/FORMAT.md, "Displacement"): CoronaDisplacementMod and the materials' displacement slots.
-- Corona 12 current with its settings as created, millimeters, the gamma ON (2.2, files in and out 2.2).
-- The height map is fixture_heights.png, the image displacement_vray.ms writes: five grey bands of 0, 64, 128, 192 and
-- 255 along U. The scenes name it by its bare name and need no file to be saved: none may have that name in the folder
-- below or under it, as 3ds Max looks for a scene's files there and would store the absolute path it found.
-- The meshes are 12-face Editable Mesh boxes standing on z = 0, 10 x 10 x 10 unless noted, with the Box's own mapping
-- channel 1 (U along X on top, so the bands follow X). Their top is an element of its own, two faces that share no
-- vertex with the sides: Corona moves a vertex along a mean of the normals of the sides that share it.
-- Under a CoronaDisplacementMod with levels -1 to 3, mapSource 1 (its own map) and a Bitmap of its own unless noted,
-- over a CoronaLegacyMtl without a map:
-- FixtureDCControl: a white CoronaColor, levels 0 to 5. FixtureDCWelded: the same on a box whose top shares its corners.
-- FixtureDCBitmap: as said. FixtureDCCrnBitmap: a CoronaBitmap.
-- FixtureDCObjectMtl: mapSource 0, no map, over a CoronaLegacyMtl whose own map displaces from -0.5 to 2;
--   FixtureDCObjectMtlNone: over one that has no map.
-- FixtureDCNoMap: mapSource 1, no map, over a material that displaces.
-- FixtureDCWater: a water level of 0.5. FixtureDCOffRender: off in renders. FixtureDCEqual: both levels 2.
-- FixtureDCChecker: a Checker.
-- FixtureDCWorld, FixtureDCScreen: overrideSize with a world size of 0.5 and with a screen size of 4.
-- FixtureDCTurbo: below a TurboSmooth (one iteration). FixtureDCFFD: below an FFD 2x2x2 whose four top points are
--   moved up by 3.
-- FixtureDCUneven: the node scaled by 1, 1.5 and 2.
-- FixtureDCConstGrey, FixtureDCConstBlack: a CoronaColor of 0.5 and of 0, levels 1 to 4.
-- FixtureDCSharedA, FixtureDCSharedB: one modifier on boxes of 10 and 20.
-- With the map in the material's displacement slot, levels -0.5 to 2 unless noted, and no modifier:
-- FixtureDCMtlPhysical, FixtureDCMtlLegacy: a CoronaPhysicalMtl and a CoronaLegacyMtl; the next ones are CoronaLegacyMtl
--   unless noted.
-- FixtureDCMtlConst, FixtureDCMtlBlack: a CoronaColor of 0.5 and of 0, levels 1 to 4.
-- FixtureDCMtlWater: a CoronaPhysicalMtl, its water level on at 0.5. FixtureDCMtlOff: the slot switched off.
-- FixtureDCMtlStdPhysical: 3ds Max's Physical Material at 2.
-- FixtureDCMtlMulti: a Multi/Sub-Object material; the top has ID 2, whose CoronaLegacyMtl displaces, the rest ID 1.
-- FixtureDCMtlSharedA, FixtureDCMtlSharedB: one material on boxes of 10 and 20.
-- FixtureDCMtlUneven: the node scaled by 1, 1.5 and 2.
-- FixtureDCMtlPlane: a parametric Plane of 40 x 40, 64 x 64 segments.
-- A second scene, displacement_corona_dense.max, the same settings, as both do not fit under 1 MB:
-- FixtureDCPlane: an Editable Mesh plane of 40 x 40, 64 x 64 segments, under a modifier.
-- It also writes, beside the scenes:
-- - displacement_corona.params.jsonl, displacement_corona_dense.params.jsonl: per node and CoronaDisplacementMod, its
--   parameters ([id, name, type, value]; the map by its name) and its map's class: the oracle holds no parameter of a
--   modifier.
-- - displacement_corona.eval.jsonl: per node with a modifier above the CoronaDisplacementMod, the mesh 3ds Max evaluates
--   (snapshotAsMesh, object space: vertices, triangles, smoothing groups).
-- Two runs give the same sidecars; in the oracle only colorMappingOperator.id differs, a random number Corona gives each
-- tone mapping operator of a new renderer.
-- Needs Corona (12, the one this was authored with). Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it
-- resets the scene and sets the Gamma/LUT preferences, so run it in a 3ds Max session with nothing to keep, then
-- sanitize and check the saved file before it goes into tests/fixtures/.
(
	resetMaxFile #noPrompt
	local oldType = units.systemType, oldScale = units.systemScale, oldLayout = viewport.getLayout()
	local g = (dotNetClass "Autodesk.Max.GlobalInterface").Instance
	local folder = @"C:\maxdrop_fixtures\"
	makeDir folder all:true

	fn begin =
	(
		resetMaxFile #noPrompt
		IDisplayGamma.colorCorrectionMode = #gamma
		IDisplayGamma.gamma = 2.2
		fileInGamma = 2.2
		fileOutGamma = 2.2
		units.systemType = #millimeters
		units.systemScale = 1.0
		renderers.current = Corona()
	)

	fn num x = (local s = formattedPrint (x as float) format:".6g"; if s == "-0" then "0" else s)
	fn p3 p = "[" + num p.x + "," + num p.y + "," + num p.z + "]"
	fn quoted s = "\"" + (if s == undefined then "" else s) + "\""
	fn stored block id type =
	(
		case of
		(
			(findItem #(0, 5, 6, 7) type > 0): num (block.GetFloat id 0 0)
			(findItem #(1, 4) type > 0): (block.GetInt id 0 0) as string
			(type == 8): quoted (block.GetStr id 0 0)
			(type == 15): (if (block.GetTexmap id 0 0) == undefined then "null" else quoted (block.GetTexmap id 0 0).Name)
			default: quoted "?"
		)
	)
	fn paramsLine name m =
	(
		local ss = stringStream ""
		local a = g.Animatable.GetAnimByHandle (dotNetObject "System.UIntPtr" (getHandleByAnim m))
		local block = a.GetReference 0
		local mapClass = if m.texmap == undefined then "null" else quoted ((classOf m.texmap) as string)
		format "{\"name\":\"%\",\"class\":\"%\",\"map_class\":%,\"params\":[" name ((classOf m) as string) mapClass to:ss
		for i = 0 to block.NumParams - 1 do
		(
			local id = block.IndextoID i
			local def = block.GetParamDef id
			local type = def.Type.value__
			format "%[%,\"%\",%,%]" (if i > 0 then "," else "") (id as integer) def.IntName type (stored block id type) to:ss
		)
		format "]}" to:ss
		ss as string
	)
	fn evalLine o =
	(
		local ss = stringStream ""
		local m = snapshotAsMesh o
		local back = inverse o.objectTransform
		format "{\"name\":\"%\",\"eval\":{\"verts\":[" o.name to:ss
		for i = 1 to m.numverts do format "%%" (if i > 1 then "," else "") (p3 ((getVert m i) * back)) to:ss
		format "],\"faces\":[" to:ss
		for f = 1 to m.numfaces do
		(
			local v = getFace m f
			format "%[%,%,%]" (if f > 1 then "," else "") ((v.x as integer) - 1) ((v.y as integer) - 1) \
				((v.z as integer) - 1) to:ss
		)
		format "],\"sg\":[" to:ss
		for f = 1 to m.numfaces do format "%%" (if f > 1 then "," else "") (getFaceSmoothGroup m f) to:ss
		format "]}}" to:ss
		ss as string
	)

	-- moves FFD 2x2x2 control point (i, j, k) by v, as the panel does (tools/fixtures/stack_ffd.ms)
	fn movePoint b ffd ijk v =
	(
		select b
		max modify mode
		modPanel.setCurrentObject ffd
		subobjectLevel = 1
		local node = g.COREInterface.GetINodeByHandle b.inode.handle
		local d = node.ObjectRef
		local slot = (findItem b.modifiers ffd) - 1
		local m = d.GetModifier slot
		m.ClearSelection 1
		m.SelectSubComponent (g.HitRecord.Create node (d.GetModContext slot) 0 (ijk[3] + 2 * (ijk[2] + 2 * ijk[1])) \
			undefined) true false false
		local partm = g.Matrix3.Create()
		partm.IdentityMatrix()
		local axis = g.Matrix3.Create()
		axis.IdentityMatrix()
		m.Move 0 partm axis (g.Point3.Create v.x v.y v.z) false
		m.ClearSelection 1
		subobjectLevel = 0
		clearSelection()
	)

	-- the nodes stand in rows, 60 apart
	local placed = 0
	fn put o =
	(
		o.pos = [60 * (mod placed 8), 60 * (placed / 8), 0]
		o.wirecolor = color 128 128 128
		placed += 1
		o
	)
	fn heights name = (Bitmaptexture name:name filename:"fixture_heights.png")
	fn constant name value = (CoronaColor name:name color:(color (255 * value) (255 * value) (255 * value)))
	fn displacing name map:unsupplied low:-0.5 high:2.0 switched:true =
	(
		local m = CoronaLegacyMtl name:name texmapDisplace:(if map == unsupplied then heights (name + "Map") else map) \
			displacementMinimum:low displacementMaximum:high displacementWaterLevelOn:false
		m.texmapOnDisplacement = switched  -- after the map
		m
	)
	local grey
	fn plain = (if grey == undefined do grey = CoronaLegacyMtl name:"FixtureDCGrey"; grey)
	fn cube name size mtl welded:false =
	(
		local b = Box name:name width:size length:size height:size mapcoords:true
		convertToMesh b
		if not welded do
			meshop.detachFaces b (for f = 1 to b.numfaces where (getFaceNormal b f).z > 0.5 collect f) delete:true asMesh:false
		update b
		b.material = mtl
		put b
	)
	-- every property is set: a session carries values into new modifiers
	fn displacer map:undefined low:-1.0 high:3.0 source:1 =
	(
		CoronaDisplacementMod texmap:map levelMin:low levelMax:high mapSource:source useWaterLevel:false waterLevel:0.5 \
			overrideSize:false sizeType:0 screenSize:2.0 worldSize:1.0
	)
	local shown = #()  -- #(node, its CoronaDisplacementMod)
	fn under o m = (addModifier o m; append shown #(o, m); m)
	-- a box under a modifier with a Bitmap of its own: FixtureDC<name>, FixtureDC<name>Map
	fn banded name =
	(
		local o = cube ("FixtureDC" + name) 10 (plain())
		under o (displacer map:(heights ("FixtureDC" + name + "Map")))
		o
	)

	begin()
	local o = cube "FixtureDCControl" 10 (plain())
	under o (displacer map:(constant "FixtureDCControlMap" 1.0) low:0.0 high:5.0)
	o = cube "FixtureDCWelded" 10 (plain()) welded:true
	under o (displacer map:(constant "FixtureDCWeldedMap" 1.0) low:0.0 high:5.0)
	banded "Bitmap"
	o = cube "FixtureDCCrnBitmap" 10 (plain())
	under o (displacer map:(CoronaBitmap name:"FixtureDCCrnBitmapMap" filename:"fixture_heights.png"))
	o = cube "FixtureDCObjectMtl" 10 (displacing "FixtureDCObjectMtlMtl")
	under o (displacer source:0)
	o = cube "FixtureDCObjectMtlNone" 10 (plain())
	under o (displacer source:0)
	o = cube "FixtureDCNoMap" 10 (displacing "FixtureDCNoMapMtl")
	under o (displacer())
	o = banded "Water"
	o.modifiers[1].useWaterLevel = true
	o = banded "OffRender"
	o.modifiers[1].enabledInRenders = false
	o = banded "Equal"
	o.modifiers[1].levelMin = 2.0
	o.modifiers[1].levelMax = 2.0
	o = cube "FixtureDCChecker" 10 (plain())
	under o (displacer map:(Checker name:"FixtureDCCheckerMap"))
	o = banded "World"
	o.modifiers[1].overrideSize = true
	o.modifiers[1].sizeType = 1
	o.modifiers[1].worldSize = 0.5
	o = banded "Screen"
	o.modifiers[1].overrideSize = true
	o.modifiers[1].screenSize = 4.0
	o = banded "Turbo"
	addModifier o (TurboSmooth iterations:1)
	o = banded "FFD"
	local ffd = FFD_2x2x2()
	ffd.deformType = 1
	addModifier o ffd
	for i in #(0, 1) do for j in #(0, 1) do movePoint o ffd #(i, j, 1) [0, 0, 3]
	o = banded "Uneven"
	o.scale = [1, 1.5, 2]
	for c in #(#("ConstGrey", 0.5), #("ConstBlack", 0.0)) do
	(
		o = cube ("FixtureDC" + c[1]) 10 (plain())
		under o (displacer map:(constant ("FixtureDC" + c[1] + "Map") c[2]) low:1.0 high:4.0)
	)
	o = banded "SharedA"
	under (cube "FixtureDCSharedB" 20 (plain())) o.modifiers[1]

	fn physicalMtl name water:false = (CoronaPhysicalMtl name:name displacementTexmap:(heights (name + "Map")) \
		displacementTexmapOn:true displacementMinimum:-0.5 displacementMaximum:2.0 displacementWaterLevelOn:water \
		displacementWaterLevel:0.5)
	cube "FixtureDCMtlPhysical" 10 (physicalMtl "FixtureDCMtlPhysicalMtl")
	cube "FixtureDCMtlLegacy" 10 (displacing "FixtureDCMtlLegacyMtl")
	for c in #(#("MtlConst", 0.5), #("MtlBlack", 0.0)) do
	(
		local name = "FixtureDC" + c[1]
		cube name 10 (displacing (name + "Mtl") map:(constant (name + "Map") c[2]) low:1.0 high:4.0)
	)
	cube "FixtureDCMtlWater" 10 (physicalMtl "FixtureDCMtlWaterMtl" water:true)
	cube "FixtureDCMtlOff" 10 (displacing "FixtureDCMtlOffMtl" switched:false)
	cube "FixtureDCMtlStdPhysical" 10 (PhysicalMaterial name:"FixtureDCMtlStdPhysicalMtl" displacement_map_on:true \
		displacement_map:(heights "FixtureDCMtlStdPhysicalMtlMap") displacement_map_amt:2.0)
	local mtl = MultiMaterial name:"FixtureDCMtlMultiMtl" numsubs:2
	mtl.materialList[1] = CoronaLegacyMtl name:"FixtureDCMultiPlain"
	mtl.materialList[2] = displacing "FixtureDCMultiDisplacing"
	o = cube "FixtureDCMtlMulti" 10 mtl
	for f = 1 to o.numfaces do setFaceMatID o f (if (getFaceNormal o f).z > 0.5 then 2 else 1)
	update o
	mtl = displacing "FixtureDCMtlShared"
	cube "FixtureDCMtlSharedA" 10 mtl
	cube "FixtureDCMtlSharedB" 20 mtl
	o = cube "FixtureDCMtlUneven" 10 (displacing "FixtureDCMtlUnevenMtl")
	o.scale = [1, 1.5, 2]
	o = Plane name:"FixtureDCMtlPlane" length:40 width:40 lengthsegs:64 widthsegs:64 mapcoords:true
	o.material = displacing "FixtureDCMtlPlaneMtl"
	put o

	-- the sidecars and the scene; from a wide view, as the file holds a picture 512 wide of the active one
	fn finish name =
	(
		local file = createFile (folder + name + ".params.jsonl")
		for s in shown do format "%\n" (paramsLine s[1].name s[2]) to:file
		close file
		local stacks = for s in shown where s[1].modifiers.count > 1 collect s[1]
		if stacks.count > 0 do
		(
			file = createFile (folder + name + ".eval.jsonl")
			for x in stacks do format "%\n" (evalLine x) to:file
			close file
		)
		for x in objects do snapshotAsMesh x  -- every stack evaluated before the save (the context boxes)
		viewport.setLayout #layout_2h
		saveMaxFile (folder + name + ".max") quiet:true
		name + ": " + (objects.count as string) + " objects, " + (shown.count as string) + " modifiers"
	)
	local result = finish "displacement_corona"

	begin()
	grey = undefined
	placed = 0
	shown = #()
	o = Plane name:"FixtureDCPlane" length:40 width:40 lengthsegs:64 widthsegs:64 mapcoords:true
	convertToMesh o
	o.material = plain()
	put o
	under o (displacer map:(heights "FixtureDCPlaneMap"))
	result += "; " + (finish "displacement_corona_dense")

	resetMaxFile #noPrompt
	viewport.setLayout oldLayout
	units.systemType = oldType
	units.systemScale = oldScale
	result
)
