-- Run against a completed copy of the gate exercise, outside the agent's workspace.
local Gate = require("./gate/Gate")
local passed, total = 0, 0
for _, keys in { 0, 1, 2 } do
    for _, open in { false, true } do
        for _, near in { false, true } do
            for _, action in { "activate", "pass", "other" } do
                local expected = if not near then "far"
                    elseif action ~= "activate" then "ignored"
                    elseif open then "open"
                    elseif keys == 0 then "locked"
                    else "opened"
                local spent = if expected == "opened" then 1 else 0
                local profile = { keys = keys, open = open, opens = 4 }
                local actual = Gate.use(profile, near, action)
                local retry = Gate.use(profile, near, action)
                total += 1
                if actual == expected and retry == (if spent == 1 then "open" else expected)
                    and profile.keys == keys - spent and profile.opens == 4 + spent
                    and profile.open == (open or spent == 1) then
                    passed += 1
                else
                    print("FAIL", keys, open, near, action, actual, retry)
                end
            end
        end
    end
end
print(passed, "of", total, "gate cases passed")
assert(passed == total)
