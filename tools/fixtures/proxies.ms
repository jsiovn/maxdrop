-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- Proxies and displacement modifiers (docs/FORMAT.md, "Proxies" and "Displacement"). Millimeters:
-- FixtureProxySource: the source mesh, an Editable Mesh box of 20 x 30 x 40 with material IDs 2 and 5, some hidden
-- edges, two smoothing groups, one face of none, mapping channels 1 (the box's) and 3 (planar, 0.1 per unit);
-- channel 2 comes with channel 3 and is not in the sidecar.
-- FixtureProxy, FixtureProxyFlip: two VRayProxy nodes that name V-Ray's export of the source, proxies.vrmesh; the
-- second with Flip axis and Scale 2.5. Both are displayed as a bounding box: 8 vertices whether the file is found or
-- not, so the scene's vertex count is the same when it is saved and when the oracle is dumped.
-- FixtureCoronaProxy: a Corona proxy that names proxies.cgeo, which does not exist, with animation values of its own.
-- FixtureDispVRay: an Editable Mesh box under a VRayDisplacementMod (subdivision, amount 7, shift 1.5, range -0.5 to
-- 2, water level 0.25, Keep continuity, Use object material) without a map: the reader has no owner slot for it.
-- FixtureDispCorona: one under a CoronaDisplacementMod (a Checker, levels -1 to 6, water level 0.25, a subdivision
-- size of its own in world units).
-- One Standard material. Needs V-Ray (5) and Corona (12), the ones this was authored with; the scene stays on the
-- default renderer.
-- It also writes, beside the scene:
-- - proxies.export.vrmesh, V-Ray's export: copy it into tests/fixtures as proxies.vrmesh. It must not have that name
--   here: 3ds Max looks for a scene's files in its folder and the folders below, and would store the absolute
--   path it found.
-- - proxies.mesh.jsonl, 3ds Max's own answers: the source mesh and the two proxies as V-Ray shows them with their
--   whole mesh (object space; a line per mesh as in primitives.mesh.jsonl, "uv3" the corners of channel 3), then the
--   parameters of the proxies and the modifiers ([id, name, type, value]; a file as its name alone). The .max stores
--   all of them but the Corona proxy's 2, removedParam.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	resetMaxFile #noPrompt
	IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)
	local oldType = units.systemType, oldScale = units.systemScale
	units.systemType = #millimeters
	units.systemScale = 1.0
	renderers.current = Default_Scanline_Renderer()
	local folder = @"C:\maxdrop_fixtures\"
	local exported = folder + "proxies.export.vrmesh"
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
	fn meshLine name m out =
	(
		format "{\"name\":\"%\",\"verts\":[" name to:out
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
	fn quoted s = "\"" + (if s == undefined then "" else s) + "\""
	fn stored block id type tab =
	(
		case of
		(
			(findItem #(0, 5, 6, 7) type > 0): num (block.GetFloat id 0 tab)
			(findItem #(1, 4) type > 0): (block.GetInt id 0 tab) as string
			(type == 8): quoted (block.GetStr id 0 tab)
			(type == 9): quoted (filenameFromPath (block.GetStr id 0 tab))
			(type == 15): (if (block.GetTexmap id 0 tab) == undefined then "null" else quoted (block.GetTexmap id 0 tab).ClassName)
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
	fn editableBox name w l h p mtl =
	(
		local b = Box name:name width:w length:l height:h mapcoords:true
		convertToMesh b
		b.pos = p
		b.material = mtl
		b
	)

	local mtl = StandardMaterial name:"FixtureProxyMtl"
	local src = editableBox "FixtureProxySource" 20 30 40 [0,-60,0] mtl
	src.wirecolor = color 51 102 204  -- the export holds it: a random one gives other bytes on every run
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
	update src

	select src
	vrayMeshExport meshFile:exported autoCreateProxies:false exportMultiple:true animation:false maxPreviewFaces:100
	clearSelection()

	local proxy = VRayProxy name:"FixtureProxy" fileName:exported pos:[0,0,0]
	proxy.material = mtl
	local flip = VRayProxy name:"FixtureProxyFlip" fileName:exported pos:[80,0,0]
	flip.material = mtl
	flip.flip_axis = true
	flip.proxy_scale = 2.5
	local out = createFile (folder + "proxies.mesh.jsonl")
	meshLine src.name src.mesh out
	for p in #(proxy, flip) do
	(
		p.display = 4
		local shown = snapshotAsMesh p
		meshop.moveVert shown #all (-p.pos)
		meshLine p.name shown out
		delete shown
		p.display = 0
		p.fileName = "proxies.vrmesh"
	)

	local cp = CProxy name:"FixtureCoronaProxy" filename:"proxies.cgeo" pos:[160,0,0]
	cp.material = mtl
	cp.animationMode = 1
	cp.animationOffset = 3.0
	cp.animationSpeedMultiplier = 0.5

	local dv = editableBox "FixtureDispVRay" 10 10 10 [0,60,0] mtl
	local vm = VRayDisplacementMod type:2 amount:7 shift:1.5 texmap_min:-0.5 texmap_max:2 waterLevelOn:true \
		waterLevelValue:0.25 keepContinuity:true useObjectMtl:true
	addModifier dv vm
	local dc = editableBox "FixtureDispCorona" 10 10 10 [40,60,0] mtl
	local cm = CoronaDisplacementMod texmap:(Checker name:"FixtureDispMap") levelMin:-1 levelMax:6 useWaterLevel:true \
		waterLevel:0.25 overrideSize:true sizeType:1 worldSize:0.5
	addModifier dc cm

	for o in #(proxy, flip, cp) do paramsLine o.name o.baseObject out
	paramsLine dv.name vm out
	paramsLine dc.name cm out
	close out

	saveMaxFile (folder + "proxies.max") quiet:true
	local count = objects.count
	resetMaxFile #noPrompt
	units.systemType = oldType
	units.systemScale = oldScale
	"proxies: " + (count as string) + " objects"
)
