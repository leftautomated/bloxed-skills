local gate = require("./Gate")
local p = { keys = 1, open = false, opens = 0 }
assert(gate.use(p, true, "activate") == "opened")
assert(p.open and p.keys == 0 and p.opens == 1)
