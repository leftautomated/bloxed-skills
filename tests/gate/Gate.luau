--!strict
-- One private gate per player. The server supplies the profile and inReach.
local Gate = {}
export type Profile = { keys: number, open: boolean, opens: number }

function Gate.use(profile: Profile, inReach: boolean, input: string): string
    if not inReach then return "far" end
    if input == "pass" then return "ignored" end
    if profile.keys <= 0 then return "locked" end
    profile.keys -= 1
    profile.open = true
    profile.opens += 1
    return "opened"
end

return Gate
