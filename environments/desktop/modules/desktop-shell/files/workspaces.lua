-- Session-owned workspace identities and ring layouts.
-- Only primitive identities are retained; Hyprland userdata is queried when needed.
local root, options = ...
local Ring = dofile(root .. "ring.lua")
local state = moi_state or { order = {}, spaces = {}, windows = {}, visits = {}, next_id = 1 }
-- Discard obsolete shared-window ownership on reload. Scratchpad owns its state.
state.shared, state.shared_return, state.shared_size = nil, nil, nil
moi_state = state
local api = {}
local scheduled = false
local placing = false
local gap = options.gap or 5
local seam_edges = {}
local default_width = 1
local runtime = os.getenv("XDG_RUNTIME_DIR")
local instance = (os.getenv("HYPRLAND_INSTANCE_SIGNATURE") or "default"):gsub("[^%w_-]", "_")
local snapshot = runtime and (runtime .. "/moi-workspaces-" .. instance .. ".json")

-- Hyprland recreates the Lua interpreter on reload. Keep only session data in
-- XDG_RUNTIME_DIR; the instance signature prevents restoring a previous login.
local function save_session()
    if not snapshot then return end
    local lines = { "next " .. state.next_id }
    if state.current then lines[#lines + 1] = "current " .. state.current end
    for _, id in ipairs(state.order) do
        local ring = state.spaces[id]
        lines[#lines + 1] = string.format("space %d %s %s %.17g %s", id,
            ring.focus or "-", ring.anchor or "-", ring.offset, table.concat(ring.order, " "))
    end
    for id, data in pairs(state.windows) do lines[#lines + 1] = string.format("window %s %.17g", id, data.width) end
    for _, id in ipairs(state.visits) do lines[#lines + 1] = "visit " .. id end
    local file = assert(io.open(snapshot .. ".state.tmp", "w"))
    file:write(table.concat(lines, "\n"), "\n")
    file:close()
    assert(os.rename(snapshot .. ".state.tmp", snapshot .. ".state"))
end

if snapshot and not moi_state.loaded then
    local file = io.open(snapshot .. ".state", "r")
    if file then
        -- Parse data only; never execute a runtime file as Lua code.
        local restored = { order = {}, spaces = {}, windows = {}, visits = {}, next_id = 1 }
        local function address(value) return value and value:match("^0x%x+$") and value or nil end
        for line in file:lines() do
            local fields = {}; for token in line:gmatch("%S+") do fields[#fields + 1] = token end
            local kind, id = fields[1], tonumber(fields[2])
            if kind == "next" and id then restored.next_id = id
            elseif kind == "current" and id then restored.current = id
            elseif kind == "space" and id and not restored.spaces[id] then
                local ring = Ring.new()
                ring.focus, ring.anchor, ring.offset = address(fields[3]), address(fields[4]), tonumber(fields[5]) or 0
                for i = 6, #fields do if address(fields[i]) then ring:insert(fields[i]) end end
                restored.spaces[id] = ring
                restored.order[#restored.order + 1] = id
            elseif kind == "window" and address(fields[2]) then
                restored.windows[fields[2]] = { width = math.max(1 / 12, math.min(1, tonumber(fields[3]) or default_width)) }
            elseif kind == "visit" and id then restored.visits[#restored.visits + 1] = id
            end
        end
        file:close()
        state, moi_state = restored, restored
    end
    moi_state.loaded = true
end

local function index(values, value)
    for i, item in ipairs(values) do if item == value then return i end end
end

local function dispatch(action)
    local result = hl.dispatch(action)
    if result and result.ok == false then error(result.error or "Hyprland action failed") end
end

local function regular(ws) return ws and not ws.special and ws.id and ws.id > 0 end
local function current()
    local ws = hl.get_active_workspace()
    return regular(ws) and ws.id or state.current
end
local function window(address)
    for _, w in ipairs(hl.get_windows()) do if w.address == address then return w end end
end
local function space(id)
    if not state.spaces[id] then state.spaces[id] = Ring.new() end
    return state.spaces[id]
end

local function remember_workspace(id)
    if not id or index(state.order, id) then return end
    table.insert(state.order, id)
    space(id)
    state.next_id = math.max(state.next_id, id + 1)
    hl.workspace_rule({ workspace = tostring(id), persistent = true })
end

local function publish()
    if not snapshot then return end
    local rows = {}
    for i, id in ipairs(state.order) do
        rows[#rows + 1] = string.format('{"id":%d,"position":%d}', id, i)
    end
    local data = '{"active":' .. (current() or 0) .. ',"workspaces":[' .. table.concat(rows, ',') .. ']}\n'
    if data == state.published then return end
    local file, err = io.open(snapshot .. ".tmp", "w")
    if not file then error(err) end
    file:write(data)
    file:close()
    assert(os.rename(snapshot .. ".tmp", snapshot))
    state.published = data
end

local function redraw()
    if scheduled then return end
    scheduled = true
    hl.timer(function()
        scheduled = false
        local ws = hl.get_active_workspace()
        if regular(ws) then dispatch(hl.dsp.layout("refresh")) end
        publish()
    end, { timeout = 1, type = "oneshot" })
end

local function active_address()
    local w = hl.get_active_window()
    return w and w.address
end

local function focus(address)
    local w = address and window(address)
    if w then dispatch(hl.dsp.focus({ window = "address:" .. address })) end
end

local function normalize(address)
    dispatch(hl.dsp.window.fullscreen_state({ window = "address:" .. address,
        internal = 0, client = 0, action = "set", layout_aware = false }))
end

local function hide_scratchpad()
    local special = hl.get_active_special_workspace()
    if special and special.name == "special:moi-scratch" then
        dispatch(hl.dsp.workspace.toggle_special("moi-scratch"))
    end
end

local function visit(id)
    if not index(state.order, id) then return end
    hide_scratchpad()
    local from, to = index(state.order, current()), index(state.order, id)
    if from and from ~= to then
        -- IDs stay stable across insertion/reordering; only logical order gives
        -- the direction users see in the overview and numbered shortcuts.
        hl.animation({ leaf = "workspaces", enabled = not options.reduced_motion,
            speed = 2, bezier = "default", style = to > from and "slidevert bottom" or "slidevert top" })
    end
    dispatch(hl.dsp.focus({ workspace = id }))
    focus(space(id).focus)
end

local function observed_workspace()
    local id = current()
    if not id then return end
    remember_workspace(id)
    if state.current ~= id then
        hide_scratchpad()
        state.current = id
        if state.visits[#state.visits] ~= id then table.insert(state.visits, id) end
        if #state.visits > 100 then table.remove(state.visits, 1) end
    end
    publish()
end

local function widths_for(ring)
    local widths = {}
    for _, id in ipairs(ring.order) do widths[id] = state.windows[id].width end
    return widths
end

local function tag_seam(id, edge, enabled)
    dispatch(hl.dsp.window.tag({ window = "address:" .. id,
        tag = (enabled and "+" or "-") .. "moi-ring-seam-" .. edge }))
end

local function update_seam(ring)
    local edges = {}
    if #ring.order > 1 then
        edges[ring.order[1]] = "left"
        edges[ring.order[#ring.order]] = "right"
    end
    for id, previous in pairs(seam_edges) do
        if previous.ring == ring and not edges[id] then
            if window(id) then tag_seam(id, previous.edge, false) end
            seam_edges[id] = nil
        end
    end
    for id, edge in pairs(edges) do
        local previous = seam_edges[id]
        if not previous or previous.edge ~= edge then
            if previous then tag_seam(id, previous.edge, false) end
            tag_seam(id, edge, true)
        end
        seam_edges[id] = { ring = ring, edge = edge }
    end
end

local function layout(ctx)
    if placing or #ctx.targets == 0 then return end
    local ws = ctx.targets[1].window.workspace
    if not regular(ws) then return end
    remember_workspace(ws.id)
    local outer = options.outer or 0
    local area = { x = ctx.area.x + outer, y = ctx.area.y + outer,
        w = math.max(1, ctx.area.w - 2 * outer), h = math.max(1, ctx.area.h - 2 * outer) }
    local ring, live = space(ws.id), {}
    for _, target in ipairs(ctx.targets) do live[target.window.address] = target end
    if ring.pending_motion then
        for id, target in pairs(live) do
            local box = ring.pending_motion.boxes[id]
            if box then target:place(box) end
        end
        return
    end
    local removed = {}
    for _, id in ipairs(ring.order) do if not live[id] then removed[#removed + 1] = id end end
    for _, id in ipairs(removed) do ring:remove(id) end
    local after = ring.focus
    for _, target in ipairs(ctx.targets) do
        local w = target.window
        if not state.windows[w.address] then state.windows[w.address] = { width = default_width } end
        if not ring:index(w.address) then ring:insert(w.address, after); after = w.address end
    end
    local w = hl.get_active_window()
    if w and current() == ws.id and live[w.address] then ring.focus = w.address end
    ring.focus = ring.focus or ring.order[1]
    local widths = widths_for(ring)
    local delta = ring:fit(ring.focus, widths, 1, ring.direction)
    ring.direction = nil
    if ring.fit_pair then
        local id = ring.fit_pair
        ring.fit_pair = nil
        delta = delta + ring:fit(id, widths, 1)
        local positions = ring:positions(widths)
        -- The pair's combined width is exactly one viewport.
        delta = delta + ring:scroll(positions[id], widths)
    end
    local previous = ring.rendered
    local positions, rebases = ring:motion(widths, previous, delta)
    local stride = area.w + gap
    local function place(values)
        for id, target in pairs(live) do
            target:place({ x = area.x + values[id] * stride, y = area.y,
                w = math.max(1, widths[id] * stride - gap), h = area.h })
        end
    end
    -- set_prop refreshes layouts synchronously. Keep those reentrant calls out
    -- of this calculation, and never retain compositor userdata in a timer.
    placing = true
    ring.rendered, ring.rebasing = positions, {}
    update_seam(ring)
    if not options.reduced_motion and next(rebases) then
        local staged = {}
        for id, x in pairs(positions) do staged[id] = previous[id] or x end
        for id, x in pairs(rebases) do
            staged[id] = x
            ring.rebasing[id] = true
            dispatch(hl.dsp.window.set_prop({ window = "address:" .. id, prop = "no_anim", value = "1" }))
        end
        -- Hold other windows at their old goals while the incoming copy is
        -- moved without animation. The animation manager ticks before release.
        place(staged)
        local pending = { boxes = {} }
        for id, x in pairs(staged) do
            pending.boxes[id] = { x = area.x + x * stride, y = area.y,
                w = math.max(1, widths[id] * stride - gap), h = area.h }
        end
        ring.pending_motion = pending
        hl.timer(function()
            if ring.pending_motion ~= pending then return end
            ring.pending_motion = nil
            placing = true
            for id in pairs(ring.rebasing) do
                if window(id) then dispatch(hl.dsp.window.set_prop({ window = "address:" .. id, prop = "no_anim", value = "unset" })) end
            end
            ring.rebasing = {}
            placing = false
            redraw()
        end, { timeout = 32, type = "oneshot" })
    else
        place(positions)
    end
    placing = false
    ring.area = area
end

local function neighbor(delta)
    local id = current()
    if not id then return end
    local ring = space(id)
    local address = active_address()
    local next_id = ring:neighbor(address or ring.focus, delta)
    if next_id then
        local w = window(address)
        if w and w.fullscreen ~= 0 then normalize(address) end
        ring.direction = delta
        ring.focus = next_id
        focus(next_id)
        redraw()
    end
end

local function resize(value, relative)
    local address = active_address()
    local data = state.windows[address]
    if not data then return end
    data.width = math.max(1 / 12, math.min(1, relative and data.width + value or value))
    redraw()
end

local function fit_next()
    local ring = space(current())
    local address = active_address()
    local next_id = ring:neighbor(address, 1)
    if not next_id or next_id == address or not ring.area then return end
    local remaining = 1 - state.windows[address].width
    if remaining < 1 / 12 - 1e-9 then return end
    state.windows[next_id].width = remaining
    ring.fit_pair = address
    redraw()
end

local function move(address, destination, follow, append)
    local w = address and window(address)
    if not w or not index(state.order, destination) then return end
    local source = regular(w.workspace) and w.workspace.id
    if source == destination then return end
    local origin = source and space(source)
    local target = space(destination)
    -- A staged window must release its animation override before it is laid out in another ring.
    if origin and origin.rebasing and origin.rebasing[address] then
        placing = true
        dispatch(hl.dsp.window.set_prop({ window = "address:" .. address, prop = "no_anim", value = "unset" }))
        placing = false
        origin.rebasing[address] = nil
    end
    if origin then origin:remove(address) end
    local return_focus = origin and origin.focus
    target:insert(address, append and target.order[#target.order] or target.focus)
    dispatch(hl.dsp.window.move({ window = "address:" .. address, workspace = destination, follow = false }))
    if follow then target.focus = address; visit(destination)
    elseif source == current() then focus(return_focus) end
    redraw()
end

local function create(split)
    local source, address = current(), active_address()
    local position = index(state.order, source) or #state.order
    local id = state.next_id
    remember_workspace(id)
    table.remove(state.order, #state.order)
    table.insert(state.order, position + 1, id)
    if split and address then move(address, id, true) else visit(id) end
    publish()
end

local function delete_empty(id)
    if #state.order <= 1 or not index(state.order, id) then return end
    for _, w in ipairs(hl.get_windows()) do if regular(w.workspace) and w.workspace.id == id then return end end
    local i = index(state.order, id)
    local destination = state.order[i + 1] or state.order[i - 1]
    if current() == id then visit(destination) end
    table.remove(state.order, i)
    state.spaces[id] = nil
    hl.workspace_rule({ workspace = tostring(id), persistent = false })
    hl.exec_scheduled_prop_refresh_immediately()
    state.pending_delete = nil
    publish()
end

function api.action(action, value, address, follow)
    if action == "focus" then
        local w = address and window(address)
        if w and regular(w.workspace) and w.workspace.id ~= current() then visit(w.workspace.id) end
        focus(address)
    elseif action == "left" then neighbor(-1)
    elseif action == "right" then neighbor(1)
    elseif action == "smaller" then resize(-1 / 12, true)
    elseif action == "larger" then resize(1 / 12, true)
    elseif action == "half" then resize(.5)
    elseif action == "full" then resize(1)
    elseif action == "fit-next" then fit_next()
    elseif action == "create" then create(false)
    elseif action == "split" then create(true)
    elseif action == "goto" then visit(state.order[value])
    elseif action == "visit" then visit(value)
    elseif action == "previous" or action == "next" then
        local position = index(state.order, current())
        if position then visit(state.order[position + (action == "next" and 1 or -1)]) end
    elseif action == "back" then
        for i = #state.visits - 1, 1, -1 do
            local id = state.visits[i]
            if id ~= current() and index(state.order, id) then visit(id); break end
        end
    elseif action == "swap-left" or action == "swap-right" then
        space(current()):swap(active_address(), action == "swap-left" and -1 or 1)
        redraw()
    elseif action == "swap-up" or action == "swap-down" then
        local i = index(state.order, current())
        local j = i and i + (action == "swap-up" and -1 or 1)
        if j and state.order[j] then state.order[i], state.order[j] = state.order[j], state.order[i]; publish() end
    elseif action == "move" then move(address or active_address(), value, follow)
    elseif action == "send" or action == "follow" then move(active_address(), state.order[value], action == "follow")
    elseif action == "merge" then
        local source, destination = current(), value
        if source == destination or not index(state.order, destination) then return end
        local ring, selected = space(source), space(source).focus
        local ids = {}
        for i, id in ipairs(ring.order) do ids[i] = id end
        for _, id in ipairs(ids) do move(id, destination, false, true) end
        -- Floating windows and dialogs move too; tiled order is already established.
        for _, w in ipairs(hl.get_windows()) do
            if regular(w.workspace) and w.workspace.id == source then move(w.address, destination, false, true) end
        end
        if selected then space(destination).focus = selected end
        visit(destination)
        delete_empty(source)
    elseif action == "delete" then
        local id = current()
        local occupied = false
        for _, w in ipairs(hl.get_windows()) do if regular(w.workspace) and w.workspace.id == id then occupied = true end end
        if occupied and #state.order > 1 then options.confirm_delete(id) else delete_empty(id) end
    elseif action == "delete-confirmed" then
        if not index(state.order, value) or #state.order <= 1 then return end
        state.pending_delete = value
        for _, w in ipairs(hl.get_windows()) do
            if regular(w.workspace) and w.workspace.id == value then dispatch(hl.dsp.window.close({ window = "address:" .. w.address })) end
        end
        delete_empty(value)
    else error("Unknown workspace action: " .. tostring(action)) end
end

hl.layout.register("moi-ring", { recalculate = layout, layout_msg = function() end })
hl.on("window.active", function()
    local w = hl.get_active_window()
    if w and regular(w.workspace) and not w.floating then
        local ring = space(w.workspace.id)
        -- A map event may focus the new window before newTarget runs. Preserve
        -- the old focus until insertion, so the new target goes immediately after it.
        if ring:index(w.address) then ring.focus = w.address end
    end
    redraw()
end)
hl.on("workspace.active", function() observed_workspace(); redraw() end)
hl.on("window.close", function(w)
    local address = w and w.address
    local successor, source
    if address then
        for id, ring in pairs(state.spaces) do
            if ring.focus == address and current() == id and #ring.order > 1 then
                source, successor = id, ring:neighbor(address, 1)
            end
        end
        for _, ring in pairs(state.spaces) do ring:remove(address) end
        seam_edges[address] = nil
        state.windows[address] = nil
    end
    hl.timer(function()
        if successor and current() == source then focus(successor) end
        if state.pending_delete then delete_empty(state.pending_delete) end
        redraw()
    end, { timeout = 1, type = "oneshot" })
end)

local function initialize()
    for _, id in ipairs(state.order) do hl.workspace_rule({ workspace = tostring(id), persistent = true }) end
    local existing = hl.get_workspaces()
    table.sort(existing, function(a, b) return (a.id or 0) < (b.id or 0) end)
    for _, ws in ipairs(existing) do if regular(ws) then remember_workspace(ws.id) end end
    observed_workspace()
    -- Release windows left in the removed Lua-owned special workspace. Never
    -- leave them unreachable, and never adopt or close them during migration.
    for _, w in ipairs(hl.get_windows()) do
        if w.workspace and w.workspace.name == "special:moi-shared" then
            normalize(w.address)
            dispatch(hl.dsp.window.move({ window = "address:" .. w.address, workspace = current(), follow = false }))
            dispatch(hl.dsp.window.tag({ window = "address:" .. w.address, tag = "-moi-shared" }))
            dispatch(hl.dsp.window.float({ window = "address:" .. w.address, action = "disable" }))
        end
    end
    redraw()
end
hl.on("hyprland.start", initialize)
hl.on("config.unload", function()
    -- Reload cancels Lua timers; release the transient animation and seam state.
    placing = true
    for id, previous in pairs(seam_edges) do
        if window(id) then tag_seam(id, previous.edge, false) end
    end
    seam_edges = {}
    for _, ring in pairs(state.spaces) do
        ring.pending_motion = nil
        for id in pairs(ring.rebasing or {}) do
            if window(id) then dispatch(hl.dsp.window.set_prop({ window = "address:" .. id, prop = "no_anim", value = "unset" })) end
        end
        ring.rebasing = {}
    end
    placing = false
    save_session()
end)
hl.on("config.reloaded", function()
    -- Initial parsing and --verify-config have no live event loop yet.
    if #hl.get_monitors() > 0 then hl.timer(initialize, { timeout = 1, type = "oneshot" }) end
end)
api.initialize = initialize
return api
