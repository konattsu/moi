-- Controller regression tests with compositor events and deferred reflows.
local root = "environments/desktop/modules/desktop-shell/files/"
local real_getenv = os.getenv
local temporary = os.tmpname()
local signature = "unit-" .. temporary:match("[^/]+$")
os.remove(temporary)
os.getenv = function(key)
    if key == "XDG_RUNTIME_DIR" then return "/tmp" end
    if key == "HYPRLAND_INSTANCE_SIGNATURE" then return signature end
    return real_getenv(key)
end
local hooks, timers, provider = {}, {}, nil
local windows, workspaces = {}, { [1] = { id = 1, name = "1", special = false } }
local active, current, special, calls = nil, 1, nil, {}
local animation, no_anim, seam_tags = nil, {}, {}
local rebase_count = 0
local function emit(event, ...)
    for _, fn in ipairs(hooks[event] or {}) do fn(...) end
end
local function reflow(id)
    local targets = {}
    for _, w in ipairs(windows) do
        if w.mapped and not w.floating and w.workspace.id == id then
            targets[#targets + 1] = { window = w, place = function(_, box)
                if no_anim["address:" .. w.address] then
                    assert(box.x + box.w <= .01 or box.x >= 1200 - .01,
                        string.format("Rebase must stay offscreen: %s x=%.3f w=%.3f", w.address, box.x, box.w))
                    rebase_count = rebase_count + 1
                end
                w.box = box
            end }
        end
    end
    if #targets > 0 then provider.recalculate({ area = { x = 0, y = 0, w = 1200, h = 800 }, targets = targets }) end
end
local function flush()
    local n = 0
    while #timers > 0 do
        n = n + 1
        assert(n < 100, "reflow loop")
        local queue = timers; timers = {}
        for _, fn in ipairs(queue) do fn() end
    end
end
local function find(address)
    address = address and address:gsub("^address:", "")
    for _, w in ipairs(windows) do if w.address == address and w.mapped then return w end end
end
local function dsp(path)
    return setmetatable({}, {
        __index = function(_, name) return dsp(path .. "." .. name) end,
        __call = function(_, args) return { path = path, args = args } end,
    })
end
hl = {
    animation = function(value) animation = value end,
    dsp = dsp("dsp"), layout = { register = function(_, value) provider = value end },
    on = function(event, fn) hooks[event] = hooks[event] or {}; table.insert(hooks[event], fn) end,
    timer = function(fn) timers[#timers + 1] = fn end,
    workspace_rule = function(rule)
        if rule.persistent == false then workspaces[tonumber(rule.workspace)] = nil end
    end,
    exec_scheduled_prop_refresh_immediately = function() end,
    get_monitors = function() return { {} } end,
    get_windows = function()
        local result = {}; for _, w in ipairs(windows) do if w.mapped then result[#result + 1] = w end end
        return result
    end,
    get_workspaces = function()
        local result = {}; for _, w in pairs(workspaces) do result[#result + 1] = w end; return result
    end,
    get_active_workspace = function() return workspaces[current] end,
    get_active_window = function() return active end,
    get_active_monitor = function() return { special_workspace = special and { name = "special:" .. special } } end,
    get_active_special_workspace = function() return special and { name = "special:" .. special } end,
    dispatch = function(action)
        calls[#calls + 1] = action
        local args = action.args
        if action.path == "dsp.focus" then
            if args.workspace then
                current = args.workspace
                workspaces[current] = workspaces[current] or { id = current, name = tostring(current), special = false }
                active = nil
                emit("workspace.active", workspaces[current])
            elseif args.window then
                active = find(args.window)
                if active and not active.workspace.special and active.workspace.id ~= current then
                    current = active.workspace.id; emit("workspace.active", active.workspace)
                end
                emit("window.active", active)
            end
        elseif action.path == "dsp.layout" then reflow(current)
        elseif action.path == "dsp.window.set_prop" then
            assert(args.prop == "no_anim")
            no_anim[args.window] = args.value == "1" or nil
            -- The actual API refreshes every visible layout synchronously.
            reflow(current)
        elseif action.path == "dsp.window.tag" and args.tag:match("moi%-ring%-seam%-") then
            local sign, edge = args.tag:match("^([+-])moi%-ring%-seam%-(%a+)$")
            if sign == "+" then
                assert(not seam_tags[args.window], "A window should have only one seam edge")
                seam_tags[args.window] = edge
            else
                assert(seam_tags[args.window] == edge)
                seam_tags[args.window] = nil
            end
            reflow(current)
        elseif action.path == "dsp.window.move" then
            local w = assert(find(args.window))
            if not args.workspace then return { ok = true } end
            local origin = w.workspace.id
            if type(args.workspace) == "string" then
                w.workspace = { name = args.workspace, id = -99, special = true }
            else
                workspaces[args.workspace] = workspaces[args.workspace] or { id = args.workspace, name = tostring(args.workspace), special = false }
                w.workspace = workspaces[args.workspace]
            end
            reflow(origin); reflow(w.workspace.id)
        elseif action.path == "dsp.window.float" then
            local w = assert(find(args.window)); w.floating = args.action == "enable"; reflow(w.workspace.id)
        elseif action.path == "dsp.workspace.toggle_special" then
            if special == args then special = nil else special = args end
        elseif action.path == "dsp.window.close" then
            local w = assert(find(args.window)); w.mapped = false
            seam_tags[args.window] = nil
            emit("window.close", w); reflow(w.workspace.id)
        elseif action.path == "dsp.window.fullscreen_state" then
            local w = assert(find(args.window)); w.fullscreen = 0
        end
        return { ok = true }
    end,
}
local confirm
moi_state = nil
local moi = assert(loadfile(root .. "workspaces.lua"))(root, { outer = 5, confirm_delete = function(id) confirm = id end })
moi.initialize(); flush()
local function action(name, value, address, follow)
    moi.action(name, value, address, follow); flush()
end
local function near(a, b) assert(math.abs(a - b) < .01, tostring(a) .. " ~= " .. tostring(b)) end
local function open(name, width_action)
    local w = { address = "0x" .. name, title = name, mapped = true, floating = false,
        fullscreen = 0, workspace = workspaces[current] }
    windows[#windows + 1] = w
    active = w
    reflow(current); emit("window.active", w); flush()
    near(w.box.w, 1190)
    near(w.box.y, 5); near(w.box.h, 790)
    if width_action then action(width_action) end
    return w
end
local function select(w) action("focus", nil, w.address) end
local A = open("a", "half")
assert(not next(seam_tags), "A single window has no seam")
local B, C, D = open("b"), open("c", "half"), open("d", "half")
select(C); action("right")
assert(active == D)
local cx, dx = C.box.x, D.box.x
select(C); near(C.box.x, cx); near(D.box.x, dx)
action("right"); action("right")
assert(active == A); near(D.box.x, 5); near(A.box.x - D.box.x - D.box.w, 5)
assert(seam_tags["address:" .. D.address] == "right" and seam_tags["address:" .. A.address] == "left")
action("left"); assert(active == D); near(D.box.x, 5); near(A.box.x, 602.5)
assert(seam_tags["address:" .. D.address] == "right" and seam_tags["address:" .. A.address] == "left")
select(B); near(B.box.x, 5); near(B.box.w, 1190)
action("left"); assert(active == A); near(A.box.x, 5); near(B.box.x, 602.5)
action("fit-next"); near(B.box.w, 592.5); near(A.box.w, 592.5)
action("right"); near(A.box.x, 5); near(B.box.x, 602.5)
local smaller_width = 1195 * (1 / 2 - 1 / 12) - 5
action("smaller"); near(B.box.w, smaller_width)
select(D); action("swap-right")
assert(seam_tags["address:" .. A.address] == "right" and seam_tags["address:" .. D.address] == "left")
action("swap-left")
assert(seam_tags["address:" .. D.address] == "right" and seam_tags["address:" .. A.address] == "left")
print("PASS: stationary focus, ring seam, clipping, widths and fitting the next window")

for _, name in ipairs({ "left", "right" }) do
    for step = 1, 12 do action(name) end
end
assert(rebase_count > 0, "Controller must stage cyclic window animation offscreen")
assert(not next(no_anim), "Staging must restore native animation after every move")
print("PASS: compositor reentrant reflows and offscreen animation staging")

local staged_reload = false
for step = 1, 12 do
    moi.action("left")
    reflow(current)
    if moi_state.spaces[current].pending_motion then staged_reload = true; break end
    flush()
end
assert(staged_reload)
emit("config.unload")
assert(not next(no_anim), "Reload must release overrides even before the staging timer fires")
assert(not next(seam_tags), "Reload must remove the transient seam tags")
flush()

select(A)
local inserted = { address = "0xff", title = "inserted", mapped = true, floating = false,
    fullscreen = 0, workspace = workspaces[current] }
windows[#windows + 1] = inserted
active = inserted
emit("window.active", inserted)
reflow(current); flush()
assert(moi_state.spaces[current]:neighbor(A.address, 1) == inserted.address)
hl.dispatch(hl.dsp.window.close({ window = "address:" .. inserted.address })); flush()
select(B)

action("split")
assert(current == 2 and B.workspace.id == 2)
assert(animation.style == "slidevert bottom")
near(B.box.w, smaller_width)
action("back"); assert(current == 1)
assert(animation.style == "slidevert top")
action("back"); assert(current == 2)
assert(animation.style == "slidevert bottom")
action("visit", 1); action("create")
assert(current == 3 and moi_state.order[2] == 3 and moi_state.order[3] == 2)
action("back"); assert(current == 1)
select(B); assert(current == 2 and animation.style == "slidevert bottom")
select(A); assert(current == 1 and animation.style == "slidevert top")
action("goto", 3); assert(current == 2)
assert(animation.style == "slidevert bottom", "Logical order must override decreasing compositor IDs")
action("swap-up"); assert(moi_state.order[2] == 2)
action("goto", 99); assert(current == 2)
action("move", 1, B.address, false)
assert(current == 2 and B.workspace.id == 1)
action("delete"); assert(#moi_state.order == 2 and current == 3)
assert(animation.style == "slidevert bottom", "Deletion must keep the source position until the switch")
action("visit", 1); select(A); action("merge", 3)
assert(#moi_state.order == 1 and current == 3 and active == A)
action("create"); action("visit", 3)
action("delete"); assert(confirm == 3 and #moi_state.order == 2)
action("delete-confirmed", 3)
assert(#moi_state.order == 1)
print("PASS: split/insert/reorder, stable identity, back toggle, send, merge and confirmed deletion")

special = "moi-scratch"
action("visit", current)
assert(not special, "Workspace navigation must hide the single scratchpad workspace")
local shared, normal = open("e"), open("f")
select(shared)
assert(not pcall(action, "share", "adopt"), "Scratchpad ownership must not be duplicated in Lua")

local next_window = open("aa")
select(shared)
hl.dispatch(hl.dsp.window.close({ window = "address:" .. shared.address }))
flush()
assert(active == next_window, "Closing a focused window must choose its cyclic successor")
shared = next_window

action("smaller")
local saved_width = moi_state.windows[shared.address].width
action("create"); action("swap-up")
local saved_id = current
local obsolete = open("bb")
obsolete.workspace = { id = -99, name = "special:moi-shared", special = true }
obsolete.floating = true
emit("config.unload")
moi_state = nil
hooks, timers = {}, {}
moi = assert(loadfile(root .. "workspaces.lua"))(root, { reduced_motion = true, confirm_delete = function() end })
moi.initialize(); flush()
assert(obsolete.workspace.id == current and not obsolete.floating and obsolete.mapped,
    "Obsolete shared windows must return to an ordinary workspace on reload")
assert(moi_state.order[1] == saved_id)
assert(#moi_state.order == 2, "Reload must not resurrect deleted workspaces")
near(moi_state.windows[shared.address].width, saved_width)
action("next")
assert(animation.enabled == false, "Runtime workspace directions must respect reduced motion")
local before_rebase = rebase_count
action("left"); action("right")
assert(rebase_count == before_rebase, "Reduced motion must place windows without staging")
print("PASS: config reload restores session-owned identities, width and ring state")
assert(not next(no_anim), "Offscreen rebases must release every animation override")
local prefix = "/tmp/moi-workspaces-" .. signature .. ".json"
os.remove(prefix); os.remove(prefix .. ".state")
os.getenv = real_getenv
