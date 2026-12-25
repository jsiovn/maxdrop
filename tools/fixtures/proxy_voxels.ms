-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- .vrmesh files of several voxels and of two frames, and the VRayProxy nodes that name them (docs/FORMAT.md,
-- "Proxies"). Millimeters, V-Ray current. Three files, written by V-Ray's own exporter:
-- proxy_voxels.vrmesh: three meshes as a single file, a voxel each: FixtureVoxSource (a box of 20 x 30 x 40, material
--   IDs 1 and 3, a second hidden edge on four faces, smoothing-group values 0, 1 and 6, mapping channels 1 and 3), a
--   sphere (ID 2, one smoothing group, channel 1) and a pyramid turned on its side (ID 3, no group, no mapping).
-- proxy_frames.vrmesh: a box whose width and height grow evenly, by 2 and 10 a frame, over frames 0 and 1.
-- proxy_cut.vrmesh: a plane of 60 x 40, 6 x 4 segments (48 triangles), at 30 faces per voxel: two voxels.
-- Nodes, each proxy shown as a bounding box: 8 vertices whether its file is found or not (the box itself comes from
-- the file, so the oracle is dumped with the three files beside the scene):
-- FixtureVoxSource, the one ordinary mesh left; FixtureVoxProxy, with a Multi/Sub-Object material of three;
-- FixtureVoxProxyA and B, two objects that name the same file, and AInst, an instance of A; FixtureVoxProxyFlip, with
-- Flip axis and Scale 0.5; FixtureVoxFrames as created and FixtureVoxFramesAnim with an animation type, offset and
-- speed of its own; FixtureVoxCut; FixtureVoxMissing and FixtureVoxAlembic, whose files do not exist.
-- Needs V-Ray (5, the one this was authored with). It also writes, beside the scene:
-- - proxy_voxels.export.vrmesh, proxy_frames.export.vrmesh and proxy_cut.export.vrmesh: copy them into tests/fixtures
--   without ".export". They must not have those names here: 3ds Max looks for a scene's files in its folder and the
--   folders below, and would store the absolute path it found.
-- - proxy_voxels.mesh.jsonl, 3ds Max's own answers, a JSON object per line. First the mesh of each proxy as V-Ray
--   shows it (display 4, snapshotAsMesh, object space) as in proxies.mesh.jsonl; "uv" and "uv3" are null where the
--   mesh has no such channel, and a missing file gives an empty mesh. The channels 0 and 2 that the box has in the file
--   (they come with channel 3) are not in the sidecar. A line of an animated file has its scene frame
--   ("frame") and, for the node with animation parameters of its own, "own_animation":true: that node shows the file
--   at 1 + 0.5 x the scene frame. Then what rebuilds the plane of proxy_cut.vrmesh ("source"), and the parameters of
--   every proxy ([id, name, type, value]; a file as its name alone).
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	resetMaxFile #noPrompt
	IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)
	local oldType = units.systemType, oldScale = units.systemScale
	units.systemType = #millimeters
	units.systemScale = 1.0
	renderers.current = (for c in RendererClass.classes \
		where c.classID[1] == 0x73BAB286 and c.classID[2] == 0x77F8FD0C collect c)[1]()
	local folder = @"C:\maxdrop_fixtures\"
	makeDir folder all:true

	fn num x = (local s = formattedPrint (x as float) format:".6g"; if s == "-0" then "0" else s)
	fn p3 p = "[" + num p.x + "," + num p.y + "," + num p.z + "]"
	fn flag b = if b then "1" else "0"
	fn corners m c f =
	(
		if c >= meshop.getNumMaps m or not (meshop.getMapSupport m c) then return "null"
		local t = meshop.getMapFace m c f
		"[" + p3 (meshop.getMapVert m c t.x) + "," + p3 (meshop.getMapVert m c t.y) + "," + \
			p3 (meshop.getMapVert m c t.z) + "]"
	)
	fn meshLine name extra m out =
	(
		format "{\"name\":\"%\",%\"verts\":[" name extra to:out
		for i = 1 to m.numverts do format "%%" (if i > 1 then "," else "") (p3 (getVert m i)) to:out
		format "],\"faces\":[" to:out
		for f = 1 to m.numfaces do
		(
			local v = getFace m f
			format "%{\"v\":[%,%,%],\"vis\":[%,%,%],\"mat\":%,\"sg\":%,\"uv\":%,\"uv3\":%}" (if f > 1 then "," else "") \
				((v.x as integer) - 1) ((v.y as integer) - 1) ((v.z as integer) - 1) (flag (getEdgeVis m f 1)) \
				(flag (getEdgeVis m f 2)) (flag (getEdgeVis m f 3)) (getFaceMatID m f) (getFaceSmoothGroup m f) \
				(corners m 1 f) (corners m 3 f) to:out
		)
		format "]}\n" to:out
	)
	fn shownLine p t extra out =
	(
		at time t
		(
			local shown = snapshotAsMesh p
			meshop.moveVert shown #all (-p.pos)
			meshLine p.name extra shown out
			delete shown
		)
	)
	fn quoted s = "\"" + (if s == undefined then "" else s) + "\""
	fn stored block id type tab =
	(
		case of
		(
			(findItem #(0, 5, 6, 7) type > 0): num (block.GetFloat id 0 tab)
			(findItem #(1, 4) type > 0): (block.GetInt id 0 tab) as string
			(type == 8): quoted (block.GetStr id 0 tab)
			(type == 9): quoted (filenameFromPath (block.GetStr id 0 tab))
			default: quoted "?"
		)
	)
	fn paramsLine name obj out =
	(
		local g = (dotNetClass "Autodesk.Max.GlobalInterface").Instance
		local a = g.Animatable.GetAnimByHandle (dotNetObject "System.UIntPtr" (getHandleByAnim obj))
		local block = a.GetReference 0
		format "{\"name\":\"%\",\"class\":\"%\",\"params\":[" name ((classOf obj) as string) to:out
		for i = 0 to block.NumParams - 1 do
		(
			local id = block.IndextoID i
			local def = block.GetParamDef id
			local type = def.Type.value__
			local value
			if type >= 0x800 then
			(
				value = "["
				for k = 0 to (block.Count id) - 1 do
					value += (if k > 0 then "," else "") + (stored block id (type - 0x800) k)
				value += "]"
			)
			else value = stored block id type 0
			format "%[%,\"%\",%,%]" (if i > 0 then "," else "") (id as integer) def.IntName type value to:out
		)
		format "]}\n" to:out
	)

	local mtl = StandardMaterial name:"FixtureVoxMtl"

	-- the three meshes of the single file; the export holds their wire colors: a random one gives other bytes each run
	local src = Box name:"FixtureVoxSource" width:20 length:30 height:40 mapcoords:true
	convertToMesh src
	src.pos = [-60,-60,0]
	src.wirecolor = color 51 102 204
	src.material = mtl
	for f = 1 to 12 do
	(
		setFaceMatID src f (if f <= 4 then 1 else 3)
		setFaceSmoothGroup src f (if f == 1 then 0 else if f <= 6 then 1 else 6)
		if f > 8 do setEdgeVis src f 1 false
	)
	meshop.setNumMaps src 4 keep:true
	meshop.setMapSupport src 3 true
	meshop.setNumMapVerts src 3 src.numverts
	for i = 1 to src.numverts do
	(
		local p = in coordsys local getVert src i
		meshop.setMapVert src 3 i [0.1 * p.x, 0.1 * p.y, 0.1 * p.z]
	)
	for f = 1 to 12 do meshop.setMapFace src 3 f (getFace src f)
	update src

	local ball = Sphere name:"FixtureVoxBall" radius:10 segs:8 smooth:true mapcoords:true
	convertToMesh ball
	for f = 1 to ball.numfaces do
	(
		setFaceMatID ball f 2
		setFaceSmoothGroup ball f 1
	)
	update ball
	ball.pos = [-20,-60,10]
	ball.wirecolor = color 204 102 51
	ball.material = mtl

	local side = Pyramid name:"FixtureVoxPyramid" width:12 depth:16 height:20 mapcoords:false
	convertToMesh side
	for f = 1 to side.numfaces do
	(
		setFaceMatID side f 3
		setFaceSmoothGroup side f 0
	)
	update side
	rotate side (angleAxis 90 [1,0,0])
	side.pos = [20,-60,8]
	side.wirecolor = color 102 204 51
	side.material = mtl

	local voxels = folder + "proxy_voxels.export.vrmesh"
	select #(src, ball, side)
	vrayMeshExport meshFile:voxels autoCreateProxies:false exportMultiple:false animation:false maxPreviewFaces:100

	-- linear keys on to frame 2, so that both frames of the export move
	local growing = Box name:"FixtureVoxGrowing" width:10 length:20 height:30 mapcoords:true
	growing.width.controller = Linear_Float()
	growing.height.controller = Linear_Float()
	for t = 0 to 2 do
	(
		addNewKey growing.width.controller t
		addNewKey growing.height.controller t
	)
	for k = 1 to 3 do
	(
		growing.width.controller.keys[k].value = 10 + 2 * (k - 1)
		growing.height.controller.keys[k].value = 30 + 10 * (k - 1)
	)
	growing.wirecolor = color 204 51 102
	growing.material = mtl
	local frames = folder + "proxy_frames.export.vrmesh"
	select growing
	vrayMeshExport meshFile:frames autoCreateProxies:false exportMultiple:true animation:true animationRange:#explicit \
		animationStart:0 animationEnd:1 maxPreviewFaces:100

	local sheet = Plane name:"FixtureVoxSheet" width:60 length:40 widthsegs:6 lengthsegs:4 mapcoords:true
	local sheetSize = #(sheet.width, sheet.length, sheet.widthsegs, sheet.lengthsegs)
	convertToMesh sheet
	local low = getVert sheet 1, high = getVert sheet 1
	for i = 2 to sheet.numverts do for k = 1 to 3 do
	(
		low[k] = amin low[k] (getVert sheet i)[k]
		high[k] = amax high[k] (getVert sheet i)[k]
	)
	sheet.wirecolor = color 51 204 102
	sheet.material = mtl
	local cut = folder + "proxy_cut.export.vrmesh"
	select sheet
	vrayMeshExport meshFile:cut autoCreateProxies:false exportMultiple:true animation:false maxPreviewFaces:100 \
		facesPerVoxel:30
	clearSelection()

	fn made name file p mtl = (local o = VRayProxy name:name fileName:file pos:p; o.material = mtl; o)
	local multi = Multimaterial name:"FixtureVoxMulti" numsubs:3
	for i = 1 to 3 do multi.materialList[i] = StandardMaterial name:("FixtureVoxSub" + i as string)
	local single = made "FixtureVoxProxy" voxels [0,60,0] multi
	local a = made "FixtureVoxProxyA" voxels [160,60,0] mtl
	local b = made "FixtureVoxProxyB" voxels [320,60,0] mtl
	local aInst = instance a name:"FixtureVoxProxyAInst" pos:[480,60,0]
	aInst.material = mtl
	local flip = made "FixtureVoxProxyFlip" voxels [640,60,0] mtl
	flip.flip_axis = true
	flip.proxy_scale = 0.5
	local moving = made "FixtureVoxFrames" frames [0,200,0] mtl
	local own = made "FixtureVoxFramesAnim" frames [160,200,0] mtl
	own.anim_type = 1
	own.anim_offset = 1.0
	own.anim_speed = 0.5
	local pieces = made "FixtureVoxCut" cut [320,200,0] mtl
	local missing = made "FixtureVoxMissing" "fixture_missing.vrmesh" [480,200,0] mtl
	local alembic = made "FixtureVoxAlembic" "fixture_missing.abc" [640,200,0] mtl

	local proxies = #(single, a, b, aInst, flip, moving, own, pieces, missing, alembic)
	local out = createFile (folder + "proxy_voxels.mesh.jsonl")
	for p in proxies do
	(
		p.display = 4
		case p of
		(
			moving: for t = 0 to 1 do shownLine p t ("\"frame\":" + t as string + ",") out
			own: for t = 0 to 1 do shownLine p t ("\"frame\":" + t as string + ",\"own_animation\":true,") out
			default: shownLine p 0 "" out
		)
	)
	format "{\"name\":\"FixtureVoxCut\",\"source\":{\"verts\":%,\"faces\":%,\"min\":%,\"max\":%," \
		sheet.numverts sheet.numfaces (p3 low) (p3 high) to:out
	format "\"width\":%,\"length\":%,\"width_segs\":%,\"length_segs\":%}}\n" \
		(num sheetSize[1]) (num sheetSize[2]) sheetSize[3] sheetSize[4] to:out
	for p in proxies do p.display = 0
	for p in #(single, a, b, flip) do p.fileName = "proxy_voxels.vrmesh"
	for p in #(moving, own) do p.fileName = "proxy_frames.vrmesh"
	pieces.fileName = "proxy_cut.vrmesh"
	for p in proxies do paramsLine p.name p.baseObject out
	close out

	delete #(ball, side, growing, sheet)
	saveMaxFile (folder + "proxy_voxels.max") quiet:true
	local count = objects.count
	resetMaxFile #noPrompt
	units.systemType = oldType
	units.systemScale = oldScale
	"proxy_voxels: " + (count as string) + " objects"
)
