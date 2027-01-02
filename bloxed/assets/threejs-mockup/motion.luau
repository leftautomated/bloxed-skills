--!strict
--[[
	Moves and changes in the game what moved and changed in the mockup. This is a ModuleScript. HANDOFF.md has the few lines of a client script that run it.

	It takes the imported model, with what build.luau made still in it, and gives back a function. Call that for every picture with the seconds on any clock. It starts over by itself.
]]

--[[
	`motion` has rows of where a thing is and how far it has turned since 0 s. For a light they say what it points at, or how it is turned when it is a panel. `strength` has shares of its strongest moment.
	There is a row every so many seconds, and when it `loops`, the last one leads back to the first.
	`shown` says from when to when it is there, and `begins` when it plays once. Everything is in seconds, and in studs from the mockup's 0, 0, 0.
]]
local DATA: any = { name = "Mockup", seconds = 1, parts = {}, pieces = {} } --[[DATA]]

--[[ The two rows on either side of a moment, and how far it is from one to the other. What ends somewhere else than it began stays there until it starts over. ]]
local function between(track: any, now: number): (any, any, number)
	local rows, every = track.rows, track.every
	local i = math.min(math.floor(now / every), #rows - 1)
	local after = rows[i + 2] or if track.loops then rows[1] else rows[i + 1]
	return rows[i + 1], after, (now - i * every) / math.min(every, DATA.seconds - i * every)
end

--[[ A row as a place. When it says what it points at, its front faces that way, as build.luau has it. ]]
local function place(row: any): CFrame
	if #row ~= 6 then
		return CFrame.new(table.unpack(row))
	end
	local at, toward = Vector3.new(row[1], row[2], row[3]), Vector3.new(row[4], row[5], row[6])
	local along = (toward - at).Unit
	local near = if math.abs(along.Y) > 0.999 then Vector3.zAxis else Vector3.yAxis
	return CFrame.fromMatrix(at, along, (near - along * near:Dot(along)).Unit) * CFrame.Angles(0, -math.pi / 2, 0)
end

return function(model: Instance): (seconds: number) -> ()
	local kit: any, parts: any = nil, {}
	local function look(each: Instance)
		if each:GetAttribute("Mockup") == DATA.name then
			kit = each
		end
		local name: any = each:GetAttribute("MockupPart")
		if name then
			parts[name] = each
		end
	end
	look(model)
	for _, each in model:GetDescendants() do
		look(each)
	end
	assert(
		kit,
		`{model.Name} has nothing in it that build.luau made. Run that first, and give this the model it ran on.`
	)
	local origin: any = kit:FindFirstChild(`{DATA.name} origin`)
	local steps: { (now: number) -> () } = {}

	--[[ A light has its own place in every row. Anything else goes from where it is now as far as the rows go from the first one. ]]
	local function moves(thing: any, track: any, light: boolean)
		local loose = thing:IsA("BasePart") --[[ An attachment has its place in the origin, and a part has it in the world. ]]
		local rest = if loose then origin.CFrame:Inverse() * thing.CFrame else thing.CFrame
		local back = if light then CFrame.new() else place(track.rows[1]):Inverse() * rest
		local rows = {}
		for i, row in track.rows do
			rows[i] = place(row) * back
		end
		local whole = { rows = rows, every = track.every, loops = track.loops }
		table.insert(steps, function(now: number)
			local from, to, share = between(whole, now)
			local here = from:Lerp(to, share)
			thing.CFrame = if loose then origin.CFrame * here else here
		end)
	end

	--[[ What build.luau gave it is its strongest. A light and smoke have a number for that, and particles, beams and decals are more or less clear. ]]
	local function swells(thing: any, track: any)
		if thing:IsA("Decal") then
			local clear = thing.Transparency
			table.insert(steps, function(now: number)
				local from, to, share = between(track, now)
				thing.Transparency = 1 - (1 - clear) * (from + (to - from) * share)
			end)
			return
		end
		local number = if thing:IsA("Light") then "Brightness" elseif thing:IsA("Smoke") then "Opacity" else nil
		local most, keys = if number then thing[number] else 0, if number then {} else thing.Transparency.Keypoints
		table.insert(steps, function(now: number)
			local from, to, share = between(track, now)
			local much = from + (to - from) * share
			if number then
				thing[number] = most * much
				return
			end
			local clear = {}
			for i, key in keys do
				clear[i] = NumberSequenceKeypoint.new(key.Time, 1 - (1 - key.Value) * much, key.Envelope * much)
			end
			thing.Transparency = NumberSequence.new(clear)
		end)
	end

	local function comes(thing: any, shown: any)
		local property, off: any = "Enabled", false
		if thing:IsA("BasePart") or thing:IsA("Decal") then
			property, off = "Transparency", 1
		end
		local on, was: boolean? = thing[property], nil
		table.insert(steps, function(now: number)
			local there = false
			for _, span in shown do
				there = there or (now >= span[1] and now < span[2])
			end
			if there == was then
				return
			end
			was = there
			thing[property] = if there then on else off
			if thing:IsA("ParticleEmitter") then
				--[[ Its Rate may be one particle in a few seconds, and what is in the air stays there for its whole life. ]]
				if there then
					thing:Emit(1)
				else
					thing:Clear()
				end
			end
		end)
	end

	local function plays(thing: any, begins: number)
		local before: number? = nil
		table.insert(steps, function(now: number)
			local last = before or now - 0.1 --[[ Whoever comes later does not see what is over. ]]
			local passed = if now < last then begins > last or begins <= now else begins > last and begins <= now
			if passed then
				thing:Emit(1)
			end
			before = now
		end)
	end

	local function start(thing: any, does: any, holders: any)
		if does.motion then
			for _, holder in holders do
				moves(holder, does.motion, thing:IsA("Light"))
			end
		end
		if does.strength then
			swells(thing, does.strength)
		end
		if does.shown then
			comes(thing, does.shown)
		end
		if does.begins then
			plays(thing, does.begins)
		end
	end

	for name, does in DATA.parts do
		if parts[name] then
			start(parts[name], does, { parts[name] })
		else
			warn(`{name} is not in {model.Name}, so it stays as it is.`)
		end
	end
	for name, does in DATA.pieces do
		local found: any = nil
		for _, each in kit:GetDescendants() do
			if each.Name == name and each.ClassName == does.as then
				found = each
			end
		end
		if not found then
			warn(`{name} is not in {model.Name}, so it stays as it is.`)
		elseif found:IsA("Beam") then
			start(found, does, { found.Attachment0, found.Attachment1 })
		else
			start(found, does, { found.Parent })
		end
	end

	return function(seconds: number)
		local now = seconds % DATA.seconds
		for _, step in steps do
			step(now)
		end
	end
end
