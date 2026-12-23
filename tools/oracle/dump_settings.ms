-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- The oracle's lights, environment and renderer settings, and the graph roots beside the node materials
-- (docs/ORACLE.md). Loaded by dump_scene.ms, whose MaxDropOracle writes the blocks: not run on its own.

global MaxDropOracle
global MaxDropOracleSettings

struct MaxDropOracleSettingsStruct
(
	-- the renderer parameters that are written: per renderer class its blocks and their ids. A renderer's other
	-- parameters hold output paths and log names, which depend on the machine.
	rendererLists = #( \
		#(#(0x73BAB286, 0x77F8FD0C), #( \
			#(7, #(60, 61, 62, 63, 64, 143, 144, 145, 146, 147, 249, 250, 251, 252, 253, 340, 341, 342, 343, 344)))), \
		#(#(0x62A85DCC, 0x523C3604), #( \
			#(0, #(1057, 192, 1001, 1013, 151, 190, 1002, 1014, 153, 191, 1003, 1015, 172, 189, 1012, 1016, 1111, 1112, \
				1113, 331, 341, 342, 343, 390, 1970)))) \
	),
	-- Corona's tone mapping: the renderer's parameter that names the last operator, each operator's that names the one
	-- before it
	coronaRenderer = #(0x62A85DCC, 0x523C3604),
	pipelineId = 390,
	nextOperatorId = 10001,
	maxOperators = 64,

	-- a reference target: the index of a material or map of the graph, else its class (the superclass too: a map's
	-- coordinates and its output share a class pair)
	fn targetValue t acc =
	(
		if t == undefined do return "null"
		local index = MaxDropOracle.graphIndex t acc
		if index != "null" then index
		else MaxDropOracle.inline #(#("class_id", MaxDropOracle.classPair t), #("superclass", (t.SuperClassID.value__) as string))
	),

	fn pb2sOf a =
	(
		local out = #()
		for r = 0 to a.NumRefs - 1 do
		(
			local x = a.GetReference r
			if x != undefined and x.SuperClassID.value__ == 0x82 do append out #(r, x)
		)
		out
	),

	-- the materials and maps v and its blocks reference, as MAXScript values
	fn graphCandidates v =
	(
		local out = #()
		for i = 1 to refs.getNumRefs v do
		(
			local x = refs.getReference v i
			if MaxDropOracle.isGraphValue x do append out x
			if x != undefined and (classOf x) == ParamBlock2ParamBlock2 do for k = 1 to refs.getNumRefs x do
			(
				local y = refs.getReference x k
				if MaxDropOracle.isGraphValue y do append out y
			)
		)
		out
	),

	-- the materials and maps the parameters of v's blocks hold; lists: only these blocks and ids (as rendererLists)
	fn heldMaps v lists:undefined =
	(
		local out = #()
		local candidates = graphCandidates v
		local ptrs = for c in candidates collect MaxDropOracle.ptrOf (MaxDropOracle.animOf c)
		for b in pb2sOf (MaxDropOracle.animOf v) do
		(
			local pb = b[2]
			local ids = undefined
			if lists != undefined do for l in lists where l[1] == (pb.Id as integer) do ids = l[2]
			for i = 0 to pb.NumParams - 1 do
			(
				local id = pb.IndextoID i
				local tp = (pb.GetParamDef id).Type.value__
				local base = bit.and tp 0x7FF
				local wanted = lists == undefined or (ids != undefined and (findItem ids (id as integer)) > 0)
				if wanted and (base == 14 or base == 15) do
				(
					local n = if (bit.and tp 0x800) != 0 then pb.Count id else 1
					for k = 0 to n - 1 do
					(
						local t = if base == 14 then pb.GetMtl id 0 k else pb.GetTexmap id 0 k
						local found = if t == undefined then 0 else findItem ptrs (MaxDropOracle.ptrOf t)
						if found > 0 do appendIfUnique out candidates[found]
					)
				)
			)
		)
		out
	),

	fn rendererList r =
	(
		local c = (classOf r).classID
		for l in rendererLists where l[1][1] == c[1] and l[1][2] == c[2] do return l[2]
		#()
	),

	-- what the material graph visits after the node materials
	fn graphRoots nodes =
	(
		local out = #()
		if environmentMap != undefined do append out environmentMap
		for n in nodes where (superClassOf n.baseObject) == light or (superClassOf n.baseObject) == camera do
			join out (heldMaps n.baseObject)
		if renderers.current != undefined do join out (heldMaps renderers.current lists:(rendererList renderers.current))
		out
	),

	fn lightJson n acc =
	(
		local b = n.baseObject
		if superClassOf b != light do return "null"
		local o = MaxDropOracle
		o.shift (o.obj #(#("blocks", o.block (o.ownBlocks (o.animOf b) acc) 4), #("class_id", o.cid (classOf b))) 4) 2
	),

	fn environmentJson acc =
	(
		local o = MaxDropOracle
		local g = (dotNetClass "Autodesk.Max.GlobalInterface").Instance
		local ci = g.COREInterface
		local iv = g.Interval.Create()
		iv.SetInfinite()
		local e = SceneExposureControl.exposureControl
		local exposure = "null"
		if e != undefined do
			exposure = o.obj #(#("blocks", o.block (o.ownBlocks (o.animOf e) acc text:false) 4), #("class_id", o.cid (classOf e))) 4
		o.obj #( \
			#("ambient", o.vec (ci.GetAmbient 0 iv)), \
			#("background", o.vec (ci.GetBackGround 0 iv)), \
			#("exposure_control", exposure), \
			#("level", o.num (ci.GetLightLevel 0 iv)), \
			#("map", o.graphIndex ci.EnvironmentMap acc), \
			#("tint", o.vec (ci.GetLightTint 0 iv)), \
			#("use_map", o.bool ci.UseEnvironmentMap) \
		) 2
	),

	-- Corona's tone-mapping operators from the renderer's reference on, the last one applied first in the list
	fn operatorsJson r acc =
	(
		local out = #()
		local c = (classOf r).classID
		if c[1] != coronaRenderer[1] or c[2] != coronaRenderer[2] do return out
		local seen = #()
		local holder = #(MaxDropOracle.animOf r, pipelineId)
		while holder != undefined and out.count < maxOperators do
		(
			local t = undefined
			for b in pb2sOf holder[1] where t == undefined do
				for i = 0 to b[2].NumParams - 1 where ((b[2].IndextoID i) as integer) == holder[2] do
					t = b[2].GetReferenceTarget (b[2].IndextoID i) 0 0
			holder = undefined
			if t != undefined and (findItem seen (MaxDropOracle.ptrOf t)) == 0 do
			(
				append seen (MaxDropOracle.ptrOf t)
				append out (MaxDropOracle.obj #(#("blocks", MaxDropOracle.block (MaxDropOracle.ownBlocks t acc text:false) 4), #("class_id", MaxDropOracle.classPair t)) 4)
				holder = #(t, nextOperatorId)
			)
		)
		out
	),

	fn rendererJson acc =
	(
		local r = renderers.current
		if r == undefined do return "null"
		local o = MaxDropOracle
		local lists = rendererList r
		local blocks = #()
		for b in pb2sOf (o.animOf r) do for l in lists where l[1] == (b[2].Id as integer) do
			append blocks (o.pb2Json b[2] b[1] acc only:l[2] text:false)
		o.obj #( \
			#("blocks", o.block blocks 4), \
			#("class_id", o.cid (classOf r)), \
			#("class_name", o.str ((classOf r) as string)), \
			#("operators", o.block (operatorsJson r acc) 4) \
		) 2
	)
)

MaxDropOracleSettings = MaxDropOracleSettingsStruct()
