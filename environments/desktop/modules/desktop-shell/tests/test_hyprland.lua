-- Exercise compositor callbacks without a running session or user configuration.
local source = "environments/desktop/modules/desktop-shell/files/config/hyprland.lua"
local hooks, binds, rules, animations, commands = {}, {}, {}, {}, {}
local active_workspace = { id = 2, special = false }
local dispatches = {}
local device_config, input_config
local fail_dispatch = false
local active_window = { address = "0xabc", class = "kitty" }
local gestures = {}
local function dispatcher(path)
    return setmetatable({}, {
        __index = function(_, name) return dispatcher(path .. "." .. name) end,
        __call = function(_, ...) return { path = path, args = {...} } end,
    })
end
hl = {
    dsp = dispatcher("hl.dsp"),
    monitor = function() end, config = function(value) input_config = value.input end, env = function() end,
    device = function(value) device_config = value end,
    layer_rule = function() end,
    workspace_rule = function() end,
    animation = function(value) table.insert(animations, value) end,
    window_rule = function(value) table.insert(rules, value) end,
    bind = function(key, action, flags) binds[key] = { action = action, flags = flags } end,
    gesture = function(value) gestures[value.direction] = value end,
    on = function(event, callback) hooks[event] = callback end,
    exec_cmd = function(command) table.insert(commands, command) end,
    get_active_workspace = function() return active_workspace end,
    get_active_window = function() return active_window end,
    dispatch = function(action)
        table.insert(dispatches, action)
        if fail_dispatch then return { ok = false } end
        if action.path == "hl.dsp.focus" and action.args[1].workspace then
            active_workspace = { id = action.args[1].workspace, special = false }
            hooks["workspace.active"](active_workspace)
            hooks["window.active"]({})
        end
        return { ok = true }
    end,
}

local real_dofile, real_getenv = dofile, os.getenv
os.getenv = function(key)
    if key == "XDG_CONFIG_HOME" then return "/tmp/moi-lua-check" end
    return real_getenv(key)
end
dofile = function(path)
    if path:match("generated/theme%.lua$") then
        return { accent = "rgb(9ABBF1)", background = "rgb(101216)", border = "rgb(343B47)" }
    elseif path:match("generated/settings%.lua$") then
        return { keyboard_layout = "us", scratch_width = .8, scratch_height = .8,
                 touchpad_name = "test-touchpad", touchpad_sensitivity = .15, touchpad_scroll_factor = .8,
                 scratch_top = 24, scratch_opacity = .88, reduced_motion = true }
    end
    return real_dofile(path)
end
real_dofile(source)
dofile, os.getenv = real_dofile, real_getenv

assert(binds.Super_L.flags.release and binds.Super_R.flags.release)
assert(device_config.name == "test-touchpad" and device_config.sensitivity == .15)
assert(device_config.enabled == true)
assert(binds["SUPER + slash"].action.args[1]:match(" shortcuts$"))
binds["SUPER + B"].action()
assert(device_config.name == "test-touchpad" and device_config.enabled == false)
assert(commands[#commands]:match("'Disabled'$"))
binds["SUPER + B"].action()
assert(device_config.enabled == true)
binds.XF86TouchpadToggle.action()
assert(device_config.enabled == false)
for key, binding in pairs(binds) do
    if key:find("SUPER") or key == "Super_L" or key == "Super_R" then
        assert(binding.flags.description and #binding.flags.description > 0, "Missing help text: " .. key)
    end
end
commands = {}
assert(input_config.touchpad.scroll_factor == .8 and input_config.sensitivity == nil)
for _, key in ipairs({ "Super_L", "Super_R" }) do
    assert(binds[key].action.args[1]:match("desktop%.py' toggle%-search$"))
end
assert(binds["SUPER + Space"].action.args[1]:match(" bar$"))
assert(binds["SUPER + R"].action.args[1]:match(" lock$"))
assert(binds["SUPER + G"].action.args[1] == "uwsm app -t service -- kitty")
assert(binds["SUPER + E"].action.args[1] == "uwsm app -t service -- thunar")
binds["SUPER + C"].action()
assert(dispatches[#dispatches].path == "hl.dsp.window.close")
assert(dispatches[#dispatches].args[1].window == "address:0xabc")
for _, class in ipairs({ "zen", "zen-browser" }) do
    active_window = { address = "0xdef", class = class }
    local before = #dispatches
    binds["SUPER + C"].action()
    assert(#dispatches == before, "Zen must wait for confirmation")
    assert(commands[#commands]:match("confirm%-zen%-close '0xdef'$"))
    for direction, key in pairs({ left = "Left", right = "Right" }) do
        assert(gestures[direction].fingers == 3)
        gestures[direction].action()
        local action = dispatches[#dispatches]
        assert(action.path == "hl.dsp.send_shortcut")
        assert(action.args[1].mods == "ALT" and action.args[1].key == key)
        assert(action.args[1].window == "address:0xdef")
    end
end
for _, window in ipairs({ { address = "0xabc", class = "kitty" }, false }) do
    active_window = window or nil
    local before = #dispatches
    gestures.left.action(); gestures.right.action()
    assert(#dispatches == before, "Browser gestures must ignore other apps and empty focus")
end
binds["SUPER + C"].action()
active_window = { address = "0xabc", class = "kitty" }
commands = {}
for _, key in ipairs({ "SUPER + Return", "SUPER + N", "SUPER + I" }) do
    assert(not binds[key], "Replaced shortcuts must be removed")
end
assert(binds["SUPER + O"].action.args[1]:match(" workspaces$"))
assert(binds["SUPER + SHIFT + O"].action.args[1]:match(" overview$"))
assert(animations[1].enabled == false and animations[2].enabled == false, "Reduced motion must disable both animation branches")
assert(rules[1].match.class == "^kitty$" and rules[1].tile, "Regular terminals must start tiled")

assert(not hooks["input.keyboard.key"], "Releasing a Super chord must leave the bar visible")

hooks["window.open"]({ class = "zen", address = "0xdef" })
assert(#commands == 0)
hooks["window.open"]({ class = "kitty", address = "0xabc" })
assert(#commands == 1 and commands[1]:match("normal%-opened '0xabc'$"))

local function visit(id)
    active_workspace = { id = id, special = id < 0 }
    hooks["workspace.active"](active_workspace)
end
local function undo() binds["SUPER + Z"].action() end
local function redo() binds["SUPER + SHIFT + Z"].action() end
visit(1)
visit(4)
visit(4) -- Duplicate focus events must not create entries.
undo(); assert(active_workspace.id == 1)
undo(); assert(active_workspace.id == 2, "Initial workspace must be recorded")
undo(); assert(active_workspace.id == 2)
redo(); assert(active_workspace.id == 1)
redo(); assert(active_workspace.id == 4)
undo(); visit(7); redo(); assert(active_workspace.id == 7, "New navigation must truncate redo")
undo(); assert(active_workspace.id == 1)
fail_dispatch = true
undo(); assert(active_workspace.id == 1)
fail_dispatch = false
redo(); assert(active_workspace.id == 7, "Failed dispatch must preserve the cursor")
visit(-99)
visit(7)
undo(); assert(active_workspace.id == 1, "Scratchpad must not enter workspace history")
-- Another monitor can activate a workspace without becoming the focused monitor.
hooks["workspace.active"]({ id = 9 })
redo(); assert(active_workspace.id == 7)
for i = 11, 120 do visit(i) end
for _ = 1, 120 do undo() end
assert(active_workspace.id == 21, "History must retain only the latest 100 visits")

binds["SUPER + Y"].action()
assert(dispatches[#dispatches - 1].path == "hl.dsp.window.fullscreen_state")
assert(dispatches[#dispatches].path == "hl.dsp.window.float")
assert(binds["SUPER + CTRL + H"].flags.repeating)
assert(binds["SUPER + ALT + L"].action.path == "hl.dsp.window.swap")
assert(binds["SUPER + CTRL + SHIFT + 1"].action.args[1].follow == false)
assert(rules[#rules].workspace == "1", "Browser must start on workspace 1")
print("PASS: shortcuts, Zen close confirmation/browser gestures, workspace history/branching/bounds/failure, floating normalization, browser workspace")
