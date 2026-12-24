-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- V-Ray's displacement (docs/FORMAT.md, "Displacement"): VRayDisplacementMod and the materials' displacement slots.
-- V-Ray 5 current with its settings as created, millimeters, the gamma ON (2.2, files in and out 2.2).
-- The height map is fixture_heights.png: 160 x 32, 8-bit grey, five bands of 0, 64, 128, 192 and 255 along U.
-- The meshes are 12-face Editable Mesh boxes standing on z = 0, 10 x 10 x 10 unless noted, with mapping channel 1
-- (the Box's own: U along X on top, so the bands follow X) and channel 2 (U and V swapped: the bands follow Y).
-- Under a VRayDisplacementMod of amount 4 with a Bitmap of its own (channel 1) unless noted, over a VRayMtl without a
-- map:
-- FixtureDVControl: a white VRayColor at amount 5.
-- FixtureDVType1, Type2, Type0: 3D mapping, subdivision and 2D mapping; every other one is 3D mapping unless noted, as
--   subdivision rounds a box of 12 faces.
-- FixtureDVShift, FixtureDVRange: shift 1.5; range 0.25 to 0.75. FixtureDVType0Shift, Type0Range: the same in 2D.
-- FixtureDVType0Channel: 2D, texmapChannel 2, the Bitmap itself on channel 1 and tiled 2 x 2.
-- FixtureDVRel10, FixtureDVRel20: relativeToBBox at amount 2 on boxes of 10 and 20; FixtureDVRelTurned: turned 30
--   degrees about Z; FixtureDVRelScaled: the node scaled by 2; FixtureDVRelTurbo: below a TurboSmooth.
-- FixtureDVObjectMtl: useObjectMtl, no map, over a VRayMtl whose own map displaces at 50.
-- FixtureDVNoMap: no map, over such a material.
-- FixtureDVOffRender: off in renders. FixtureDVOff: switched off.
-- FixtureDVTurbo: below a TurboSmooth (one iteration). FixtureDVFFD: below an FFD 2x2x2 whose four top points are
--   moved up by 3.
-- FixtureDVUneven: the node scaled by 1, 1.5 and 2. FixtureDVZero: amount 0, shift 2.
-- FixtureDVWater: a water level of 1.5. FixtureDVVector: vector displacement (tangent). FixtureDVChecker: a Checker.
-- FixtureDVSharedA, FixtureDVSharedB: one modifier, relativeToBBox at amount 2, on boxes of 10 and 20.
-- With the map in the material's displacement slot and no modifier:
-- FixtureDVMtlSharedA, SharedB: one VRayMtl at 50 on boxes of 10 and 20.
-- FixtureDVMtlInstA, InstB: one at 50 on two instances, node scales 1 and 2.
-- FixtureDVMtlUneven: at 50, the node scaled by 1, 1.5 and 2.
-- FixtureDVMtlPlane: at 50, a parametric Plane of 40 x 40, 64 x 64 segments.
-- FixtureDVMtlConst: a VRayColor of 0.5 at 100. FixtureDVMtlOff: a map at 50, the slot switched off.
-- FixtureDVMtlStandard, MtlPhysical, MtlLight: a Standard (Blinn) at 50, a Physical Material and a VRayLightMtl at 0.5.
-- FixtureDVMtlMulti: a Multi/Sub-Object material; the top has ID 2, whose VRayMtl displaces at 50, the rest ID 1.
-- A second scene, displacement_vray_dense.max, the same settings, as both do not fit under 1 MB:
-- FixtureDVPlane: an Editable Mesh plane of 40 x 40, 64 x 64 segments, channel 1 alone, under a subdivision modifier
--   of amount 4: flat, so not rounded.
-- It also writes, beside the scenes:
-- - fixture_heights.export.png, the height map (written byte by byte: 3ds Max's own PNG files hold a gamma and the
--   time): copy it into tests/fixtures as fixture_heights.png. It must not have that name here: 3ds Max looks for a
--   scene's files in its folder and the folders below, and would store the absolute path it found.
-- - displacement_vray.params.jsonl, displacement_vray_dense.params.jsonl: per node and VRayDisplacementMod, its
--   parameters ([id, name, type, value]; the map by its name) and its map's class: the oracle holds no parameter of a
--   modifier.
-- - displacement_vray.eval.jsonl: per node with a modifier above the VRayDisplacementMod, the mesh 3ds Max evaluates
--   (snapshotAsMesh, object space: vertices, triangles, smoothing groups).
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene and sets the Gamma/LUT
-- preferences, so run it in a 3ds Max session with nothing to keep, then sanitize and check the saved file before it
-- goes into tests/fixtures/.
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
		renderers.current = (for c in RendererClass.classes \
			where c.classID[1] == 0x73BAB286 and c.classID[2] == 0x77F8FD0C collect c)[1]()
	)

	fn bigEndian v = for k in #(-24, -16, -8, 0) collect (bit.and (bit.shift v k) 255)
	fn pngChunk file type data =
	(
		local body = (for k = 1 to 4 collect (bit.charAsInt type[k])) + data
		local crc = -1
		for b in body do
		(
			crc = bit.xor crc b
			for k = 1 to 8 do
			(
				local odd = (bit.and crc 1) == 1
				crc = bit.and (bit.shift crc -1) 0x7FFFFFFF
				if odd do crc = bit.xor crc -306674912  -- 0xEDB88320
			)
		)
		for b in (bigEndian data.count) + body + (bigEndian (bit.xor crc -1)) do writeByte file b #unsigned
	)
	-- the height map as an 8-bit grey PNG, its data in one stored (not compressed) block
	fn writeHeights path =
	(
		local raw = #()
		for y = 1 to 32 do
		(
			append raw 0
			for v in #(0, 64, 128, 192, 255) do for x = 1 to 32 do append raw v
		)
		local a = 1, b = 0
		for v in raw do
		(
			a = mod (a + v) 65521 as integer
			b = mod (b + a) 65521 as integer
		)
		local low = bit.and raw.count 255, high = raw.count / 256
		local file = fopen path "wb"
		for v in #(137, 80, 78, 71, 13, 10, 26, 10) do writeByte file v #unsigned
		pngChunk file "IHDR" ((bigEndian 160) + (bigEndian 32) + #(8, 0, 0, 0, 0))
		pngChunk file "IDAT" (#(0x78, 1, 1, low, high, 255 - low, 255 - high) + raw + \
			#(b / 256, bit.and b 255, a / 256, bit.and a 255))
		pngChunk file "IEND" #()
		fclose file
	)
	writeHeights (folder + "fixture_heights.export.png")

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
	fn heights name channel:1 tiles:1 =
	(
		local b = Bitmaptexture name:name filename:"fixture_heights.png"
		b.coords.mapChannel = channel
		b.coords.U_Tiling = tiles
		b.coords.V_Tiling = tiles
		b
	)
	fn displacing name amount:50.0 switched:true =
	(
		local m = VRayMtl name:name texmap_displacement:(heights (name + "Map")) texmap_displacement_multiplier:amount
		m.texmap_displacement_on = switched  -- after the map: setting a map switches the slot on
		m
	)
	local grey
	fn plain = (if grey == undefined do grey = VRayMtl name:"FixtureDVGrey"; grey)
	fn cube name size mtl =
	(
		local b = Box name:name width:size length:size height:size mapcoords:true
		convertToMesh b
		meshop.setNumMaps b 3 keep:true
		meshop.setMapSupport b 2 true
		local n = meshop.getNumMapVerts b 1
		meshop.setNumMapVerts b 2 n
		for i = 1 to n do
		(
			local t = meshop.getMapVert b 1 i
			meshop.setMapVert b 2 i [t.y, t.x, t.z]
		)
		for f = 1 to b.numfaces do meshop.setMapFace b 2 f (meshop.getMapFace b 1 f)
		update b
		b.material = mtl
		put b
	)
	-- every property the fixture is about is set: a session carries values into new modifiers
	fn displacer map:undefined type:1 amount:4.0 shift:0.0 =
	(
		VRayDisplacementMod type:type texmap:map amount:amount shift:shift texmap_min:0.0 texmap_max:1.0 texmapChannel:1 \
			relativeToBBox:false useObjectMtl:false waterLevelOn:false waterLevelValue:0.0 vectorDisplacement:0 \
			keepContinuity:false
	)
	local shown = #()  -- #(node, its VRayDisplacementMod)
	fn under o m = (addModifier o m; append shown #(o, m); m)
	-- a box under a modifier with a Bitmap of its own: FixtureDV<name>, FixtureDV<name>Map
	fn banded name size:10 mtl:unsupplied type:1 amount:4.0 shift:0.0 =
	(
		local o = cube ("FixtureDV" + name) size (if mtl == unsupplied then plain() else mtl)
		under o (displacer map:(heights ("FixtureDV" + name + "Map")) type:type amount:amount shift:shift)
		o
	)

	begin()
	local o = cube "FixtureDVControl" 10 (plain())
	under o (displacer map:(VRayColor name:"FixtureDVControlMap" color:(color 255 255 255)) amount:5.0)
	banded "Type1"
	banded "Type2" type:2
	banded "Type0" type:0
	banded "Shift" shift:1.5
	o = banded "Range"
	o.modifiers[1].texmap_min = 0.25
	o.modifiers[1].texmap_max = 0.75
	banded "Type0Shift" type:0 shift:1.5
	o = banded "Type0Range" type:0
	o.modifiers[1].texmap_min = 0.25
	o.modifiers[1].texmap_max = 0.75
	o = cube "FixtureDVType0Channel" 10 (plain())
	local m = under o (displacer map:(heights "FixtureDVType0ChannelMap" tiles:2) type:0)
	m.texmapChannel = 2

	for c in #(#("Rel10", 10), #("Rel20", 20), #("RelTurned", 10), #("RelScaled", 10), #("RelTurbo", 10)) do
	(
		o = banded c[1] size:c[2] amount:2.0
		o.modifiers[1].relativeToBBox = true
		if c[1] == "RelTurned" do rotate o (eulerAngles 0 0 30)
		if c[1] == "RelScaled" do o.scale = [2, 2, 2]
		if c[1] == "RelTurbo" do addModifier o (TurboSmooth iterations:1)
	)

	o = cube "FixtureDVObjectMtl" 10 (displacing "FixtureDVObjectMtlMtl")
	m = under o (displacer())
	m.useObjectMtl = true
	o = cube "FixtureDVNoMap" 10 (displacing "FixtureDVNoMapMtl")
	under o (displacer())
	o = banded "OffRender"
	o.modifiers[1].enabledInRenders = false
	o = banded "Off"
	o.modifiers[1].enabled = false
	o = banded "Turbo"
	addModifier o (TurboSmooth iterations:1)
	o = banded "FFD"
	local ffd = FFD_2x2x2()
	ffd.deformType = 1
	addModifier o ffd
	for i in #(0, 1) do for j in #(0, 1) do movePoint o ffd #(i, j, 1) [0, 0, 3]

	o = banded "Uneven"
	o.scale = [1, 1.5, 2]
	banded "Zero" amount:0.0 shift:2.0
	o = banded "Water"
	o.modifiers[1].waterLevelOn = true
	o.modifiers[1].waterLevelValue = 1.5
	o = banded "Vector"
	o.modifiers[1].vectorDisplacement = 1
	o = cube "FixtureDVChecker" 10 (plain())
	under o (displacer map:(Checker name:"FixtureDVCheckerMap"))

	o = banded "SharedA" amount:2.0
	m = o.modifiers[1]
	m.relativeToBBox = true
	under (cube "FixtureDVSharedB" 20 (plain())) m

	local mtl = displacing "FixtureDVMtlShared"
	cube "FixtureDVMtlSharedA" 10 mtl
	cube "FixtureDVMtlSharedB" 20 mtl
	o = cube "FixtureDVMtlInstA" 10 (displacing "FixtureDVMtlInst")
	local i = instance o
	i.name = "FixtureDVMtlInstB"
	put i
	i.scale = [2, 2, 2]
	o = cube "FixtureDVMtlUneven" 10 (displacing "FixtureDVMtlUnevenMtl")
	o.scale = [1, 1.5, 2]
	o = Plane name:"FixtureDVMtlPlane" length:40 width:40 lengthsegs:64 widthsegs:64 mapcoords:true
	o.material = displacing "FixtureDVMtlPlaneMtl"
	put o
	cube "FixtureDVMtlConst" 10 (VRayMtl name:"FixtureDVMtlConstMtl" texmap_displacement_multiplier:100.0 \
		texmap_displacement:(VRayColor name:"FixtureDVMtlConstMap" color:(color 127.5 127.5 127.5)))
	cube "FixtureDVMtlOff" 10 (displacing "FixtureDVMtlOffMtl" switched:false)
	mtl = StandardMaterial name:"FixtureDVMtlStandardMtl" displacementMap:(heights "FixtureDVMtlStandardMtlMap")
	mtl.displacementMapEnable = true
	mtl.displacementMapAmount = 50.0
	cube "FixtureDVMtlStandard" 10 mtl
	cube "FixtureDVMtlPhysical" 10 (PhysicalMaterial name:"FixtureDVMtlPhysicalMtl" displacement_map_on:true \
		displacement_map:(heights "FixtureDVMtlPhysicalMtlMap") displacement_map_amt:0.5)
	cube "FixtureDVMtlLight" 10 (VRayLightMtl name:"FixtureDVMtlLightMtl" displacement_texmap_on:true \
		displacement_texmap:(heights "FixtureDVMtlLightMtlMap") displacement_multiplier:0.5)
	mtl = MultiMaterial name:"FixtureDVMtlMultiMtl" numsubs:2
	mtl.materialList[1] = VRayMtl name:"FixtureDVMultiPlain"
	mtl.materialList[2] = displacing "FixtureDVMultiDisplacing"
	o = cube "FixtureDVMtlMulti" 10 mtl
	for f = 1 to o.numfaces do setFaceMatID o f (if (getFaceNormal o f).z > 0.5 then 2 else 1)
	update o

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
	local result = finish "displacement_vray"

	begin()
	grey = undefined
	placed = 0
	shown = #()
	o = Plane name:"FixtureDVPlane" length:40 width:40 lengthsegs:64 widthsegs:64 mapcoords:true
	convertToMesh o
	o.material = plain()
	put o
	under o (displacer map:(heights "FixtureDVPlaneMap") type:2)
	result += "; " + (finish "displacement_vray_dense")

	resetMaxFile #noPrompt
	viewport.setLayout oldLayout
	units.systemType = oldType
	units.systemScale = oldScale
	result
)
