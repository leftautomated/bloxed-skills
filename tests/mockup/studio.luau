--[[
	Runs a build.luau in a small made up place and prints what came of it as JSON: lune run studio.luau BUILD.luau CASE.json [MOTION.luau]
	With a motion.luau it then plays that, and also prints where everything was at each of the moments the case asks for.

	The instances, their properties and every type are lune's own, which it takes from Roblox. Only what needs a running Studio is stood in for here:
	what is selected, the undo recordings, whether the game runs, where a model's pivot is, the texture that a new emitter, beam or decal has, how a decal glows, and single particles.
	Its CFrame.lookAt faces the wrong way in 0.10.5, so do not trust a test that needs it.
]]
local fs = require("@lune/fs")
local luau = require("@lune/luau")
local process = require("@lune/process")
local roblox = require("@lune/roblox")
local serde = require("@lune/serde")

local case = serde.decode("json", fs.readFile(process.args[2]))
local game = roblox.Instance.new("DataModel")
local Workspace: any = game:GetService("Workspace")
local pivots, output, recordings = {}, {}, {}

local function frame(at: any): any
	return roblox.CFrame.new(at[1], at[2], at[3]) * roblox.CFrame.Angles(0, math.rad(at[4] or 0), 0)
end

local function place(each: any, parent: any)
	local thing: any = roblox.Instance.new(each.class)
	thing.Name = each.name or each.class
	for key, value in each.set or {} do
		thing[key] = if type(value) == "table" then roblox.Vector3.new(value[1], value[2], value[3]) else value
	end
	if each.texture then
		thing.TextureContent = roblox.Content.fromUri(each.texture)
	end
	if each.at then
		if each.class == "Model" then
			pivots[thing.Name] = frame(each.at)
		else
			thing.CFrame = frame(each.at)
		end
	end
	thing.Parent = parent
	for _, child in each.children or {} do
		place(child, thing)
	end
end

for _, each in case.place or {} do
	place(each, Workspace)
end

local function find(path: string): any
	local at: any = game
	for name in string.gmatch(path, "[^/]+") do
		at = at:FindFirstChild(name) or error(`{path}: there is no {name}`)
	end
	return at
end

local selected: any = {}
roblox.implementMethod("Selection", "Get", function()
	return selected
end)
roblox.implementMethod("RunService", "IsEdit", function()
	return case.edit ~= false
end)
roblox.implementMethod("ChangeHistoryService", "TryBeginRecording", function(_, name)
	table.insert(recordings, name)
	return if case.busy then nil else name
end)
roblox.implementMethod("ChangeHistoryService", "FinishRecording", function(_, _, how)
	table.insert(recordings, how.Name)
end)
roblox.implementMethod("ParticleEmitter", "Emit", function(self, count)
	table.insert(output, `{self.Name} emits {count}`)
end)
roblox.implementMethod("ParticleEmitter", "Clear", function(self)
	table.insert(output, `{self.Name} is cleared`)
end)
roblox.implementMethod("PVInstance", "GetPivot", function(self)
	return if self:IsA("BasePart") then self.CFrame else pivots[self.Name] or roblox.CFrame.new()
end)

--[[ lune 0.10.5 does not know that a decal can glow. Kept by name, because each look at an instance is another value. ]]
for property, default in
	{
		EmissiveMaskContent = roblox.Content.none,
		EmissiveStrength = 1,
		EmissiveTint = roblox.Color3.new(1, 1, 1),
	} :: { [string]: any }
do
	local glows: any = {}
	roblox.implementProperty("Decal", property, function(self)
		return if glows[self.Name] == nil then default else glows[self.Name]
	end, function(self, value)
		assert(typeof(value) == typeof(default), `{property} does not take a {typeof(value)}`)
		glows[self.Name] = value
	end)
end

local environment: any = { game = game, workspace = Workspace }
for _, name in
	{
		"CFrame",
		"Color3",
		"ColorSequence",
		"ColorSequenceKeypoint",
		"Content",
		"Enum",
		"NumberRange",
		"NumberSequence",
		"NumberSequenceKeypoint",
		"Vector2",
		"Vector3",
	}
do
	environment[name] = (roblox :: any)[name]
end
environment.Instance = {
	new = function(class: string, parent: any)
		local thing: any = roblox.Instance.new(class, parent)
		if class == "ParticleEmitter" or class == "Beam" or class == "Decal" then
			thing.Texture = if class == "ParticleEmitter" then "rbxasset://textures/particles/sparkles_main.dds" else ""
		end
		return thing
	end,
}
environment.print = function(words)
	table.insert(output, words)
end
environment.warn = function(words)
	table.insert(output, `WARNING {words}`)
end

local function plain(value: any): any
	local kind = typeof(value)
	if kind == "Vector3" then
		return { value.X, value.Y, value.Z }
	elseif kind == "Vector2" then
		return { value.X, value.Y }
	elseif kind == "Color3" then
		return `#{string.lower(value:ToHex())}`
	elseif kind == "NumberRange" then
		return { value.Min, value.Max }
	elseif kind == "NumberSequence" then
		local keys = {}
		for i, key in value.Keypoints do
			keys[i] = { key.Time, key.Value, key.Envelope }
		end
		return keys
	elseif kind == "ColorSequence" then
		local keys = {}
		for i, key in value.Keypoints do
			keys[i] = { key.Time, plain(key.Value) }
		end
		return keys
	elseif kind == "EnumItem" then
		return value.Name
	elseif kind == "Content" then
		return value.Uri or value.SourceType.Name
	elseif kind == "Instance" then
		return value:GetFullName()
	end
	return value
end

local function world(thing: any): any
	return if thing:IsA("Attachment")
		then thing.Parent.CFrame * thing.CFrame
		elseif thing:IsA("BasePart") then thing.CFrame
		else nil
end

local rows = {}
local function look(at: any)
	for _, thing in at:GetChildren() do
		local row: any =
			{ path = thing:GetFullName(), class = thing.ClassName, name = thing.Name, parent = at.Name, set = {} }
		local stands = world(thing)
		if stands then
			row.at, row.ahead, row.up, row.right =
				plain(stands.Position), plain(stands.LookVector), plain(stands.UpVector), plain(stands.RightVector)
		end
		for _, property in case.read[thing.ClassName] or {} do
			local ok, value = pcall(function()
				return thing[property]
			end)
			row.set[property] = if ok then plain(value) else nil
		end
		table.insert(rows, row)
		look(thing)
	end
end

local source = fs.readFile(process.args[1])
for _, run in case.runs or { {} } do
	selected = {}
	for _, path in run.select or {} do
		table.insert(selected, find(path))
	end
	for path, to in run.move or {} do
		find(path).CFrame = frame(to)
	end
	for from, to in run.replace or {} do
		local first, last = string.find(source, from, 1, true)
		assert(first, `build.luau has no {from}`)
		source = string.sub(source, 1, first - 1) .. to .. string.sub(source, (last :: number) + 1)
	end
	luau.load(source, { debugName = "build.luau", environment = environment, injectGlobals = true })()
end
look(Workspace)
look(game:GetService("Lighting"))
local lighting: any = { class = "Lighting", name = "Lighting", path = "Lighting", parent = "", set = {} }
for _, property in case.read.Lighting or {} do
	lighting.set[property] = plain((game:GetService("Lighting") :: any)[property])
end
table.insert(rows, lighting)
local made, played = rows, {}
if case.play then
	local motion = fs.readFile(process.args[3])
	local start = luau.load(motion, { debugName = "motion.luau", environment = environment, injectGlobals = true })()
	local ok, play = pcall(start, find(case.play.model))
	if not ok then
		table.insert(output, tostring(play))
	end
	for i, seconds in if ok then case.play.at else {} do
		local before = #output
		play(seconds)
		rows = {}
		look(Workspace)
		played[i] = { made = rows, output = table.move(output, before + 1, #output, 1, {}) }
	end
end
print(serde.encode("json", { output = output, recordings = recordings, made = made, played = played }))
