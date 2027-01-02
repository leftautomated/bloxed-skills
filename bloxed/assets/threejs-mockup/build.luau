--[[
	Sets up in Studio what model.glb cannot hold: the settings of its parts, the particles, the lights and the beams. HANDOFF.md has the steps around it.

	1. Import model.glb with Scale Unit set to Studs. Skip this when there is no model.glb.
	2. Stop the game, select the imported model, and run all of this in the Command Bar or through a Studio tool. The Output says which pictures it still needs.
	3. Upload those, put their asset IDs below, and run it again.

	To change a number, change it here and run it again: it replaces what it made before, so keep your own things out of its model. Undo takes a run back.
]]

--[[ The asset ID of each picture. A picture that was uploaded as a Decal has two: the one of its Image counts. ]]
local PICTURES: any = {} --[[PICTURES]]

--[[ Set this to true to also change what the whole place shares, such as Lighting and Bloom. ]]
local WHOLE_PLACE = false

--[[ How far the import turned the model: 0, 90, 180 or 270 degrees. It is worked out, unless you say it here because the effects are on the wrong side. ]]
local TURN: number? = nil

--[[ Places are in studs from the mockup's 0, 0, 0. A color is "#rrggbb". What changes over time is a list of { time, value }. ]]
local DATA: any = { name = "Mockup", parts = {}, pieces = {} } --[[DATA]]

local History = game:GetService("ChangeHistoryService")
local Lighting = game:GetService("Lighting")
local RunService = game:GetService("RunService")
local Selection = game:GetService("Selection")

local MADE = {
	ParticleEmitter = true,
	Fire = true,
	Smoke = true,
	Sparkles = true,
	PointLight = true,
	SpotLight = true,
	SurfaceLight = true,
	Beam = true,
	Decal = true,
}
local SHARED = {
	Lighting = true,
	Atmosphere = true,
	Sky = true,
	Clouds = true,
	BloomEffect = true,
	BlurEffect = true,
	ColorCorrectionEffect = true,
	ColorGradingEffect = true,
	DepthOfFieldEffect = true,
	SunRaysEffect = true,
}

local said: { string }, missing: any = {}, {}
local function say(words: string)
	table.insert(said, words)
end

local function vector(list: any): Vector3
	return Vector3.new(list[1], list[2], list[3])
end

local function color(value: any): Color3
	return if type(value) == "string" then Color3.fromHex(value) else Color3.fromRGB(value[1], value[2], value[3])
end

--[[ A plain value as the type a property takes. What the property holds now says which that is. ]]
local function convert(now: any, value: any): any
	local kind = typeof(now)
	if kind == "Color3" then
		return color(value)
	elseif kind == "ColorSequence" then
		if type(value) == "string" or type(value[1]) == "number" then
			return ColorSequence.new(color(value))
		end
		local keys = {}
		for i, key in value do
			keys[i] = ColorSequenceKeypoint.new(key[1], color(key[2]))
		end
		return ColorSequence.new(keys)
	elseif kind == "NumberSequence" then
		if type(value) == "number" then
			return NumberSequence.new(value)
		elseif type(value[1]) == "number" then
			return NumberSequence.new(value[1], value[2])
		end
		local keys = {}
		for i, key in value do
			keys[i] = NumberSequenceKeypoint.new(key[1], key[2], key[3] or 0)
		end
		return NumberSequence.new(keys)
	elseif kind == "NumberRange" then
		return if type(value) == "number" then NumberRange.new(value) else NumberRange.new(value[1], value[2])
	elseif kind == "Vector2" then
		return if type(value) == "number" then Vector2.new(value, value) else Vector2.new(value[1], value[2])
	elseif kind == "Vector3" then
		return vector(value)
	elseif kind == "EnumItem" then
		return now.EnumType[value]
	elseif kind == "Content" then
		return Content.fromUri(value)
	end
	return value
end

--[[ Give a thing its properties, and say which it does not take. A picture that has no asset ID yet is left out. ]]
local function put(thing: any, set: any, name: string)
	for property, value in set do
		local id = tonumber(string.match(tostring(PICTURES[value]), "%d+"))
		if id == 0 then
			missing[value] = true
			continue
		end
		local ok, why = pcall(function()
			thing[property] = convert(thing[property], if id then `rbxassetid://{id}` else value)
		end)
		if not ok then
			say(`{name}: {property} could not be set. {why}`)
		end
	end
end

--[[ The middle one of some numbers. One that is far off does not change it, as it would an average. ]]
local function middle(values: { number }): number
	table.sort(values)
	return (values[math.ceil(#values / 2)] + values[math.floor(#values / 2) + 1]) / 2
end

--[[ Where the mockup's 0, 0, 0 ended up, worked out from the parts. All four ways round are tried, because an import may turn a model. ]]
local function originOf(model: Model, found: any): CFrame
	local pivot, best, least, nearest, turned = model:GetPivot(), CFrame.new(), math.huge, math.huge, 0
	for quarter = 0, if TURN then 0 else 3 do
		local turn = pivot.Rotation * CFrame.Angles(0, math.rad((TURN or 0) + quarter * 90), 0)
		local xs, ys, zs = {}, {}, {}
		for i, each in found do
			local at = each.part.CFrame.Position - turn * vector(each.wanted.center)
			xs[i], ys[i], zs[i] = at.X, at.Y, at.Z
		end
		local origin, far, askew, apart = turn + Vector3.new(middle(xs), middle(ys), middle(zs)), 0, 0, 0
		for _, each in found do
			--[[ A part that somebody moved is far off whichever way round it is, so it counts for no more than a stud. ]]
			far += math.min(1, (origin * vector(each.wanted.center) - each.part.CFrame.Position).Magnitude)
			--[[ How the part and its box lie to the mockup, if this is the way round. ]]
			local lies, size = turn:Inverse() * each.part.CFrame.Rotation, each.part.Size
			local box = lies.XVector:Abs() * size.X + lies.YVector:Abs() * size.Y + lies.ZVector:Abs() * size.Z
			askew += (box.Unit - vector(each.wanted.size).Unit).Magnitude / #found
			apart += (1 - lies.XVector.X) / #found
		end
		--[[ Where the parts are and how they lie decide. When they fit more than one way round, the pivot does, because an import puts it at the file's 0, 0, 0. ]]
		local fit, away = far + askew, (origin.Position - pivot.Position).Magnitude + apart / 50
		if fit < least - 0.01 or (fit < least + 0.01 and away < nearest - 0.01) then
			best, least, nearest, turned = origin, fit, away, quarter * 90
		end
	end
	if turned > 0 then
		say(`The import turned the model by {turned} degrees, so the rest is turned with it.`)
	end
	local moved, most = {}, 0
	for _, each in found do
		local off = (best * vector(each.wanted.center) - each.part.CFrame.Position).Magnitude
		if off > 0.1 then
			table.insert(moved, each.wanted.name)
			most = math.max(most, off)
		end
	end
	local studs = string.format("%.1f studs from where the mockup has", most)
	if #moved == 1 then
		say(`{moved[1]} is {studs} it: was it moved or resized?`)
	elseif #moved > 1 then
		local last = if #moved > 4 then `{#moved - 3} more` else moved[#moved]
		local names = table.concat(moved, ", ", 1, math.min(3, #moved - 1))
		say(`{names} and {last} are up to {studs} them: were they moved or resized?`)
	end
	return best
end

local function setPart(part: any, wanted: any)
	local size = vector(wanted.size)
	local times = math.max(part.Size.X, part.Size.Y, part.Size.Z) / math.max(size.X, size.Y, size.Z)
	if math.abs(times - 1) > 0.02 then
		local much = string.format("%.3g", times)
		say(`{wanted.name} is {much} times as large as in the mockup: import it again with Scale Unit set to Studs.`)
	end
	put(part, wanted.set, wanted.name)
	part:SetAttribute("MockupPart", wanted.name) --[[ This is how motion.luau finds it, whatever the import called it. ]]
	local surface: any = part:FindFirstChildOfClass("SurfaceAppearance")
	if not surface and (next(wanted.maps) or next(wanted.surface)) then
		surface = Instance.new("SurfaceAppearance")
		surface.ColorMapContent = part.TextureContent
		surface.Parent = part
	end
	for property, file in wanted.maps do
		--[[ A map that came in with the model stays, unless there is an ID for it. ]]
		if PICTURES[file] ~= 0 or surface[property].SourceType == Enum.ContentSourceType.None then
			put(surface, { [property] = file }, wanted.name)
		end
	end
	put(surface, wanted.surface, wanted.name)
end

local function invisible(name: string, size: Vector3, at: CFrame, parent: Instance): Part
	local part = Instance.new("Part")
	part.Name = name
	part.Size = Vector3.new(math.max(size.X, 0.05), math.max(size.Y, 0.05), math.max(size.Z, 0.05))
	part.CFrame = at
	part.Anchored = true
	part.CanCollide = false
	part.CanQuery = false
	part.CanTouch = false
	part.CastShadow = false
	part.Transparency = 1
	part.Parent = parent
	return part
end

local function attach(name: string, at: CFrame, parent: Instance): Attachment
	local attachment = Instance.new("Attachment")
	attachment.Name = name
	attachment.CFrame = at
	attachment.Parent = parent
	return attachment
end

--[[ Something at `at` whose X axis runs along one direction, with its Y axis as near to another as it can be. ]]
local function standing(at: Vector3, along: Vector3, up: Vector3?): CFrame
	local near = up or if math.abs(along.Y) > 0.999 then Vector3.zAxis else Vector3.yAxis
	return CFrame.fromMatrix(at, along, (near - along * near:Dot(along)).Unit)
end

--[[ One effect, light or beam. It goes in an Attachment that has the mockup's own numbers, or in an invisible part when it fills a space. ]]
local function make(piece: any, holder: Part, kit: Model): boolean
	if piece.as == "Decal" and not piece.size then
		say(`{piece.name} is a Decal that is not a flat sheet facing its own Z: make it by hand.`)
		return false
	end
	local thing: any, parent: Instance = Instance.new(piece.as), holder
	thing.Name = piece.name
	if piece.as == "Beam" then
		if not piece.from then
			say(`{piece.name} is a Beam that does not say where it runs from and to: make it by hand.`)
			return false
		end
		--[[ A beam runs along the X axis of its attachments, and its width along their Y axis. ]]
		local from, to = vector(piece.from), vector(piece.to)
		local along, across = (to - from).Unit, if piece.across then vector(piece.across) else nil
		thing.Attachment0 = attach(`{piece.name} from`, standing(from, along, across), holder)
		thing.Attachment1 = attach(`{piece.name} to`, standing(to, along, across), holder)
	else
		local at, size = vector(piece.at or { 0, 0, 0 }), vector(piece.size or { 0, 0, 0 })
		local turn = piece.turn or { 0, 0, 0, 1 } --[[ A panel says how it is turned, and shines from its front, as a part does. ]]
		local stands = CFrame.new(at.X, at.Y, at.Z, turn[1], turn[2], turn[3], turn[4])
		if piece.look_at and piece.as ~= "PointLight" then
			--[[ Its front looks down the Z axis, a quarter turn from where the X axis points. ]]
			stands = standing(at, (vector(piece.look_at) - at).Unit) * CFrame.Angles(0, -math.pi / 2, 0)
			thing.Face = Enum.NormalId.Front
		end
		if piece.as == "Decal" then
			--[[ It lies on an invisible part, because one shows there too. A sheet in Three.js faces +Z, and that is the back of a part. ]]
			local degrees = vector(piece.orientation or { 0, 0, 0 })
			stands *= CFrame.fromEulerAnglesYXZ(math.rad(degrees.X), math.rad(degrees.Y), math.rad(degrees.Z))
			thing.Face = Enum.NormalId.Back
		end
		if size.Magnitude > 0 or piece.as == "SurfaceLight" then
			parent = invisible(piece.name, size, holder.CFrame * stands, kit)
		else
			parent = attach(piece.name, stands, holder)
		end
		if not piece.at then
			say(`{piece.name} does not say where it is, so it stands at the mockup's 0, 0, 0.`)
		end
	end
	put(thing, piece.set, piece.name)
	if piece.as == "ParticleEmitter" then
		--[[ This one runs along the axes of the world, so it turns with the model. ]]
		thing.Acceleration = holder.CFrame:VectorToWorldSpace(thing.Acceleration)
	end
	thing.Parent = parent
	return true
end

--[[ Something the whole place shares. One that is there already is changed, and the Output says what it was. ]]
local function share(piece: any)
	local thing: any = Lighting
	if piece.as ~= "Lighting" then
		local parent: Instance = if piece.as == "Clouds" then workspace.Terrain else Lighting
		thing = parent:FindFirstChildOfClass(piece.as)
		if not thing then
			thing = Instance.new(piece.as)
			thing.Name = piece.name
			thing.Parent = parent
			say(`{parent.Name} has a new {piece.as}.`)
			put(thing, piece.set, piece.name)
			return
		end
	end
	local before = {}
	for property in piece.set do
		pcall(function()
			before[property] = thing[property]
		end)
	end
	put(thing, piece.set, piece.name)
	for property, was in before do
		if thing[property] ~= was then
			say(`{piece.as}.{property} was {was}.`)
		end
	end
end

--[[ What an earlier run made, for a new one to take its place: the one that is selected, or the only one there is. ]]
local function earlier(picked: any, home: Instance): any
	local up = picked
	while up do
		if up:GetAttribute("Mockup") == DATA.name then
			return up
		end
		up = up.Parent
	end
	local all = {}
	for _, each in home:GetDescendants() do
		if each:GetAttribute("Mockup") == DATA.name then
			table.insert(all, each)
		end
	end
	assert(#all < 2, `There are {#all} copies of this already. Select the one to replace.`)
	return all[1]
end

--[[ The parts of the mockup that a model has. A name can be on the MeshPart or on a Model around it, and an import may add _Node to one of them. ]]
local function match(model: Model): any
	local all, named: any, found: any = {}, {}, {}
	for _, each in model:GetDescendants() do
		if each:IsA("MeshPart") then
			table.insert(all, each)
			local up: any = each
			while up and up ~= model do
				named[up.Name] = named[up.Name] or each
				up = up.Parent
			end
		end
	end
	for _, wanted in DATA.parts do
		local alone = if #all == 1 and #DATA.parts == 1 then all[1] else nil
		local part = named[wanted.name] or named[`{wanted.name}_Node`] or alone
		if part then
			table.insert(found, { part = part, wanted = wanted })
		end
	end
	return found
end

local function build(): string
	local picked: any = Selection:Get()[1]
	local home: any, origin, found: any = workspace, CFrame.new(), {}
	if #DATA.parts > 0 then
		assert(picked, "Select the imported model first, then run it again.")
		--[[ Something inside the model may be selected, so this goes up to the smallest model that has the most of the parts. ]]
		local up = picked
		while up and up ~= workspace do
			local here = if up:IsA("Model") then match(up) else {}
			if #here > #found then
				home, found = up, here
			end
			up = up.Parent
		end
		assert(#found > 0, "What you selected has none of the mockup's parts. Select the imported model.")
		for _, wanted in DATA.parts do
			local there = false
			for _, each in found do
				there = there or each.wanted == wanted
			end
			if not there then
				say(`{wanted.name} is not in the model you selected.`)
			end
		end
		origin = originOf(home, found)
	end
	local old = earlier(picked, home)
	if #found == 0 then
		local inside = old and picked and (picked == old or picked:IsDescendantOf(old))
		if picked and not inside and picked ~= workspace and picked:IsA("PVInstance") then
			origin = picked:GetPivot()
		elseif old then
			origin = old:FindFirstChild(`{DATA.name} origin`).CFrame
		end
	end

	for _, each in found do
		setPart(each.part, each.wanted)
	end
	local kit = Instance.new("Model")
	kit.Name = DATA.name
	kit:SetAttribute("Mockup", DATA.name)
	local holder = invisible(`{DATA.name} origin`, Vector3.zero, origin, kit)
	local made, waiting: any = 0, {}
	for _, piece in DATA.pieces do
		if MADE[piece.as] then
			made += if make(piece, holder, kit) then 1 else 0
		elseif not SHARED[piece.as] then
			say(`{piece.name} is a {piece.as}, which this does not make: do it by hand.`)
		elseif WHOLE_PLACE then
			share(piece)
		elseif not table.find(waiting, piece.as) then
			table.insert(waiting, piece.as)
		end
	end
	if old then
		home = old.Parent
		old.Parent = nil
	end
	kit.Parent = home

	if #waiting > 0 then
		say(
			`The whole place shares these, so they were left alone: {table.concat(waiting, ", ")}. Set WHOLE_PLACE to true for them.`
		)
	end
	local files = {}
	for file in missing do
		table.insert(files, file)
	end
	if #files > 0 then
		table.sort(files)
		say(`Still without an asset ID, so what shows them looks wrong: {table.concat(files, ", ")}`)
	end
	return `{DATA.name}: {#found} parts set up, {made} effects and lights made.`
end

if RunService:IsEdit() then
	local recording = History:TryBeginRecording(`Set up {DATA.name}`)
	local ok, words = pcall(build)
	if recording then
		local how = Enum.FinishRecordingOperation
		History:FinishRecording(recording, if ok then how.Commit else how.Cancel)
	end
	if ok then
		print(words)
		for _, each in said do
			print(`  {each}`)
		end
	else
		warn(`It stopped before it was done. {words}`)
	end
else
	warn("Stop the game first: what is made while it runs is gone when it stops.")
end
