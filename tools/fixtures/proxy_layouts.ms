-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- Two proxy files MaxDrop 1.4.0 refuses (docs/FORMAT.md, "The older .vrmesh layout" and "The .vrmesh file"). Millimeters:
-- FixtureLayoutSource: an Editable Mesh box of 20 x 30 x 40 with material IDs 2 and 5, some hidden edges, two smoothing
-- groups, one face of none, mapping channel 1 (the box's) and 3ds Max's two hidden ones: -1 (vertex illumination) and
-- -2 (vertex alpha), four gray values each, laid on the faces in another order.
-- FixtureLayoutOld: a VRayProxy that names proxy_old.vrmesh, the older layout.
-- FixtureLayoutHidden: a VRayProxy that names proxy_hidden.vrmesh, V-Ray's export of the source.
-- Both are displayed as a bounding box: the scene's vertex count is the same whether the files are found or not.
-- One Standard material. Needs V-Ray (5), the one this was authored with; the scene stays on the default renderer.
-- Before it runs, put the older file beside the scene under another name (nothing in 3ds Max writes one):
--   python -I tools/fixtures/old_vrmesh.py tests/fixtures/proxies.vrmesh C:\maxdrop_fixtures\proxy_old.derived.vrmesh
-- It also writes, beside the scene:
-- - proxy_hidden.export.vrmesh, V-Ray's export: copy it into tests/fixtures as proxy_hidden.vrmesh. Neither file may have
--   its final name here: 3ds Max looks for a scene's files in its folder and the folders below, and would store the
--   absolute path it found.
-- - proxy_layouts.mesh.jsonl, 3ds Max's own meshes: the source, then the two proxies as V-Ray shows them with their whole
--   mesh (object space; a line per mesh as in proxies.mesh.jsonl; "uv3", "illum" and "alpha" are the corners of the
--   channels 3, -1 and -2, where a line has them).
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	local folder = @"C:\maxdrop_fixtures\"
	local derived = folder + "proxy_old.derived.vrmesh"
	local exported = folder + "proxy_hidden.export.vrmesh"
	if not doesFileExist derived do throw "proxy_layouts: no proxy_old.derived.vrmesh beside the scene"
	resetMaxFile #noPrompt
	IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)
	local oldType = units.systemType, oldScale = units.systemScale
	units.systemType = #millimeters
	units.systemScale = 1.0
	renderers.current = Default_Scanline_Renderer()

	fn num x = (local s = formattedPrint (x as float) format:".6g"; if s == "-0" then "0" else s)
	fn p3 p = "[" + num p.x + "," + num p.y + "," + num p.z + "]"
	fn flag b = if b then "1" else "0"
	fn corners m c f =
	(
		local t = meshop.getMapFace m c f
		"[" + p3 (meshop.getMapVert m c t.x) + "," + p3 (meshop.getMapVert m c t.y) + "," + \
			p3 (meshop.getMapVert m c t.z) + "]"
	)
	fn meshLine name m channels out =
	(
		format "{\"name\":\"%\",\"verts\":[" name to:out
		for i = 1 to m.numverts do format "%%" (if i > 1 then "," else "") (p3 (getVert m i)) to:out
		format "],\"faces\":[" to:out
		for f = 1 to m.numfaces do
		(
			local v = getFace m f
			format "%{\"v\":[%,%,%],\"vis\":[%,%,%],\"mat\":%,\"sg\":%" (if f > 1 then "," else "") \
				((v.x as integer) - 1) ((v.y as integer) - 1) ((v.z as integer) - 1) (flag (getEdgeVis m f 1)) \
				(flag (getEdgeVis m f 2)) (flag (getEdgeVis m f 3)) (getFaceMatID m f) (getFaceSmoothGroup m f) to:out
			for c in channels do format ",\"%\":%" c[2] (corners m c[1] f) to:out
			format "}" to:out
		)
		format "]}\n" to:out
	)

	local mtl = StandardMaterial name:"FixtureLayoutMtl"
	local src = Box name:"FixtureLayoutSource" width:20 length:30 height:40 mapcoords:true
	convertToMesh src
	src.pos = [0,-60,0]
	src.material = mtl
	src.wirecolor = color 51 102 204  -- the export holds it: a random one gives other bytes on every run
	for f = 1 to 12 do
	(
		setFaceMatID src f (if f <= 4 then 2 else 5)
		setFaceSmoothGroup src f (if f == 1 then 0 else if f <= 6 then 1 else 6)
		if f > 8 do setEdgeVis src f 1 false
	)
	for c in #(-1, -2) do
	(
		meshop.setMapSupport src c true
		meshop.setNumMapVerts src c 4
		for i = 1 to 4 do
		(
			local gray = if c == -1 then 0.25 * i else 1.0 - 0.125 * i
			meshop.setMapVert src c i [gray, gray, gray]
		)
		for f = 1 to 12 do meshop.setMapFace src c f (if (mod f 2 == 0) == (c == -1) then [1,2,3] else [4,3,2])
	)
	update src

	select src
	vrayMeshExport meshFile:exported autoCreateProxies:false exportMultiple:true animation:false maxPreviewFaces:100
	clearSelection()

	local uv = #(1, "uv"), hidden = #(uv, #(-1, "illum"), #(-2, "alpha"))
	local out = createFile (folder + "proxy_layouts.mesh.jsonl")
	meshLine src.name src.mesh hidden out
	for row in #(#("FixtureLayoutOld", derived, "proxy_old.vrmesh", #(uv, #(3, "uv3")), [0,0,0]), \
			#("FixtureLayoutHidden", exported, "proxy_hidden.vrmesh", hidden, [80,0,0])) do
	(
		local p = VRayProxy name:row[1] fileName:row[2] pos:row[5]
		p.material = mtl
		p.display = 4
		local shown = snapshotAsMesh p
		meshop.moveVert shown #all (-p.pos)
		meshLine p.name shown row[4] out
		delete shown
		p.display = 0
		p.fileName = row[3]
	)
	close out

	saveMaxFile (folder + "proxy_layouts.max") quiet:true
	local count = objects.count
	resetMaxFile #noPrompt
	units.systemType = oldType
	units.systemScale = oldScale
	"proxy_layouts: " + (count as string) + " objects"
)
