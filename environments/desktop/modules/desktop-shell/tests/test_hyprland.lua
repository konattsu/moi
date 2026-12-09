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

local real_dofile, real_getenv, real_loadfile = dofile, os.getenv, loadfile
local actions = {}
loadfile = function(path)
    if path:match("workspaces%.lua$") then
        return function() return { action = function(...) actions[#actions + 1] = {...} end } end
    end
    return real_loadfile(path)
end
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
dofile, os.getenv, loadfile = real_dofile, real_getenv, real_loadfile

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
for key, command in pairs({ ["SUPER + U"] = "toggle", ["SUPER + SHIFT + U"] = "tile", ["SUPER + CTRL + U"] = "adopt" }) do
    assert(binds[key].action.args[1]:match("desktop%.py' " .. command .. "$"))
end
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
for _, key in ipairs({ "SUPER + Return", "SUPER + T", "SUPER + SHIFT + T", "SUPER + SHIFT + Z", "SUPER + I" }) do
    assert(not binds[key], "Replaced shortcuts must be removed")
end
assert(binds["SUPER + O"].action.args[1]:match(" workspaces$"))
assert(binds["SUPER + SHIFT + O"].action.args[1]:match(" window%-search all$"))
for _, animation in ipairs(animations) do
    assert(animation.enabled == false, "Reduced motion must disable every animation branch")
end
assert(animations[2].leaf == "workspaces" and animations[2].style == "slidevert")
assert(animations[3].leaf == "specialWorkspace" and animations[3].style == "slidevert")
assert(rules[1].match.class == "^kitty$" and rules[1].tile, "Regular terminals must start tiled")

assert(not hooks["input.keyboard.key"], "Releasing a Super chord must leave the bar visible")

assert(not hooks["window.open"], "Native focus policy must not be overridden for newly mapped kitty windows")

for key, name in pairs({ H = "left", J = "next", K = "previous", L = "right" }) do
    binds["SUPER + " .. key].action()
    assert(actions[#actions][1] == name)
end
binds["SUPER + Z"].action(); assert(actions[#actions][1] == "back")
binds["SUPER + CTRL + SHIFT + 1"].action()
assert(actions[#actions][1] == "send" and actions[#actions][2] == 1)
binds["SUPER + SHIFT + 2"].action()
assert(actions[#actions][1] == "follow" and actions[#actions][2] == 2)
binds["SUPER + N"].action(); assert(actions[#actions][1] == "create")
binds["SUPER + CTRL + T"].action(); assert(actions[#actions][1] == "fit-next")
assert(binds["SUPER + F"].action.args[1]:match(" window%-search current$"))
binds["SUPER + Y"].action()
assert(dispatches[#dispatches - 1].path == "hl.dsp.window.fullscreen_state")
assert(dispatches[#dispatches].path == "hl.dsp.window.float")
assert(binds["SUPER + CTRL + H"].flags.repeating)
for _, rule in ipairs(rules) do
    assert(not rule.match.tag or rule.match.tag ~= "moi-shared", "No second scratchpad rule set")
    assert(not rule.match.class or not rule.match.class:find("scratchpad"), "Scratchpad must not depend on app class")
    assert(not (rule.match.class == "^(zen|zen-browser)$" and rule.workspace), "Browser must not have a fixed concern")
end
print("PASS: shortcuts, Zen confirmation/browser gestures, ring/workspace actions, obsolete bindings removed")
