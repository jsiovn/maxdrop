-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- A .cgeo and the Corona proxies that name it (docs/FORMAT.md, "Proxies"). Corona current. The source is made and
-- exported in a scene in centimeters, the scene is saved in millimeters: the file's Scale counts.
-- FixtureGeoSource: the ordinary mesh that stays, a box of 20 x 30 x 40 with two corners moved, material IDs 2 and 5,
-- a second hidden edge on four faces, smoothing-group values 0, 1 and 6, mapping channels 1 (the box's) and 3 (planar,
-- 0.1 per unit); channels 0 and 2 are off.
-- Corona proxies, all of one file: FixtureGeoProxy as created, with a Multi/Sub-Object material of five;
-- FixtureGeoInches and FixtureGeoMillimeters, forceFileUnits 0 and 3 (a unit, not a switch: -1 as created takes the
-- file's own); FixtureGeoAnim, with animation values of its own; FixtureGeoPair and its instance FixtureGeoPairInst.
-- Needs Corona (12, the one this was authored with). It also writes, beside the scene:
-- - corona_proxy.export.cgeo, by Corona's own exporter, with 20 points for the viewport: copy it into tests/fixtures as
--   corona_proxy.cgeo and run tools/fixtures/blank_cgeo.py on the copy, which blanks its creation date. No file may have
--   that name here: 3ds Max looks for a scene's files in its folder and the folders below, and would store the absolute
--   path it found.
-- - corona_proxy.mesh.jsonl, 3ds Max's own answers, a JSON object per line: the source mesh and the mesh of each proxy
--   (snapshotAsMesh, object space, in the scene's millimeters) as in proxies.mesh.jsonl; "n" is the normal of every face
--   corner (an Edit Normals modifier) on the source's line and null on a proxy's: its mesh has neither normals nor
--   smoothing groups ("sg" 0). Then the parameters of every proxy ([id, name, type, value]; a file as its name alone).
--   The .max stores all of them but 2, removedParam.
-- Two runs give the same .cgeo (blanked) and sidecar; in the oracle only colorMappingOperator.id differs, a random
-- number Corona gives each tone mapping operator of a new renderer.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	resetMaxFile #noPrompt
	IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)
	local oldType = units.systemType, oldScale = units.systemScale
	units.systemType = #centimeters
	units.systemScale = 1.0
	renderers.current = Corona()
	local folder = @"C:\maxdrop_fixtures\"
	local exported = folder + "corona_proxy.export.cgeo"
	makeDir folder all:true

	fn num x = (local s = formattedPrint (x as float) format:".6g"; if s == "-0" then "0" else s)
	fn p3 p = "[" + num p.x + "," + num p.y + "," + num p.z + "]"
	fn flag b = if b then "1" else "0"
	fn corners m c f =
	(
		local t = meshop.getMapFace m c f
		"[" + p3 (meshop.getMapVert m c t.x) + "," + p3 (meshop.getMapVert m c t.y) + "," + \
			p3 (meshop.getMapVert m c t.z) + "]"
	)
	fn cornerNormals o =
	(
		max modify mode
		select o
		local en = Edit_Normals()
		addModifier o en
		local all = for f = 1 to en.GetNumFaces node:o collect
			for c = 1 to 3 collect en.GetNormal (en.GetNormalID f c node:o) node:o
		deleteModifier o en
		clearSelection()
		all
	)
	fn meshLine name m normals out =
	(
		format "{\"name\":\"%\",\"verts\":[" name to:out
		for i = 1 to m.numverts do format "%%" (if i > 1 then "," else "") (p3 (getVert m i)) to:out
		format "],\"faces\":[" to:out
		for f = 1 to m.numfaces do
		(
			local v = getFace m f
			local n = if normals == undefined then "null" else
				"[" + p3 normals[f][1] + "," + p3 normals[f][2] + "," + p3 normals[f][3] + "]"
			format "%{\"v\":[%,%,%],\"vis\":[%,%,%],\"mat\":%,\"sg\":%,\"n\":%,\"uv\":%,\"uv3\":%}" \
				(if f > 1 then "," else "") ((v.x as integer) - 1) ((v.y as integer) - 1) ((v.z as integer) - 1) \
				(flag (getEdgeVis m f 1)) (flag (getEdgeVis m f 2)) (flag (getEdgeVis m f 3)) (getFaceMatID m f) \
				(getFaceSmoothGroup m f) n (corners m 1 f) (corners m 3 f) to:out
		)
		format "]}\n" to:out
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

	local mtl = StandardMaterial name:"FixtureGeoMtl"
	local src = Box name:"FixtureGeoSource" width:20 length:30 height:40 mapcoords:true
	convertToMesh src
	src.material = mtl
	setVert src 1 [-14,-15,0]
	setVert src 8 [10,15,50]
	for f = 1 to 12 do
	(
		setFaceMatID src f (if f <= 4 then 2 else 5)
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
	for c in #(0, 2) do meshop.setMapSupport src c false
	update src

	-- fromSceneAnimated over one frame writes the same file as fromScene, whose 10,000 points make it 93 kB
	local writer = CProxy()
	CProxy.ProxyFp.fromSceneAnimated writer src exported 0 0 20 1
	delete writer
	units.systemType = #millimeters

	fn made name x mtl file =
	(
		local o = CProxy name:name filename:file pos:[x,0,0]
		o.material = mtl
		o
	)
	local multi = Multimaterial name:"FixtureGeoMulti" numsubs:5
	for i = 1 to 5 do multi.materialList[i] = StandardMaterial name:("FixtureGeoSub" + i as string)
	local single = made "FixtureGeoProxy" 0 multi exported
	local inches = made "FixtureGeoInches" 1000 mtl exported
	inches.forceFileUnits = 0
	local millimeters = made "FixtureGeoMillimeters" 2000 mtl exported
	millimeters.forceFileUnits = 3
	local own = made "FixtureGeoAnim" 3000 mtl exported
	own.animationMode = 1
	own.animationOffset = 3.0
	own.animationSpeedMultiplier = 0.5
	local pair = made "FixtureGeoPair" 4000 mtl exported
	local pairInst = instance pair name:"FixtureGeoPairInst" pos:[5000,0,0]
	pairInst.material = mtl

	local proxies = #(single, inches, millimeters, own, pair, pairInst)
	local out = createFile (folder + "corona_proxy.mesh.jsonl")
	meshLine src.name src.mesh (cornerNormals src) out
	for p in proxies do
	(
		local shown = snapshotAsMesh p
		meshop.moveVert shown #all (-p.pos)
		meshLine p.name shown undefined out
		delete shown
	)
	for p in proxies do p.filename = "corona_proxy.cgeo"
	for p in proxies do paramsLine p.name p.baseObject out
	close out

	src.pos = [0,-600,0]
	saveMaxFile (folder + "corona_proxy.max") quiet:true
	local count = objects.count
	resetMaxFile #noPrompt
	units.systemType = oldType
	units.systemScale = oldScale
	"corona_proxy: " + (count as string) + " objects"
)
