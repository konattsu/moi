-- Exercise compositor callbacks without a running session or user configuration.
local source = "environments/desktop/modules/desktop-shell/files/config/hyprland.lua"
local hooks, binds, rules, animations, commands = {}, {}, {}, {}, {}
local function dispatcher(path)
    return setmetatable({}, {
        __index = function(_, name) return dispatcher(path .. "." .. name) end,
        __call = function(_, ...) return { path = path, args = {...} } end,
    })
end
hl = {
    dsp = dispatcher("hl.dsp"),
    monitor = function() end, config = function() end, env = function() end,
    layer_rule = function() end,
    animation = function(value) table.insert(animations, value) end,
    window_rule = function(value) table.insert(rules, value) end,
    bind = function(key, action, flags) binds[key] = { action = action, flags = flags } end,
    on = function(event, callback) hooks[event] = callback end,
    exec_cmd = function(command) table.insert(commands, command) end,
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
                 scratch_top = 24, scratch_opacity = .88, reduced_motion = true }
    end
    return real_dofile(path)
end
real_dofile(source)
dofile, os.getenv = real_dofile, real_getenv

assert(binds.Super_L.flags.release and binds.Super_R.flags.release)
for _, key in ipairs({ "Super_L", "Super_R" }) do
    assert(binds[key].action.args[1]:match("desktop%.py' toggle%-search$"))
end
assert(binds["SUPER + Space"].action.args[1]:match(" bar$"))
assert(binds["SUPER + R"].action.args[1]:match(" lock$"))
assert(binds["SUPER + G"].action.args[1] == "uwsm app -t service -- kitty")
assert(binds["SUPER + E"].action.args[1] == "uwsm app -t service -- thunar")
assert(binds["SUPER + C"].action.path == "hl.dsp.window.close")
for _, key in ipairs({ "SUPER + Return", "SUPER + N", "SUPER + I" }) do
    assert(not binds[key], "Replaced shortcuts must be removed")
end
assert(binds["SUPER + O"].action.args[1]:match(" overview$"))
assert(not binds["SUPER + Y"], "The old floating shortcut must be removed")
assert(animations[1].enabled == false and animations[2].enabled == false, "Reduced motion must disable both animation branches")
assert(rules[1].match.class == "^kitty$" and rules[1].tile, "Regular terminals must start tiled")

assert(not hooks["input.keyboard.key"], "Releasing a Super chord must leave the bar visible")

hooks["window.open"]({ class = "zen", address = "0xdef" })
assert(#commands == 0)
hooks["window.open"]({ class = "kitty", address = "0xabc" })
assert(#commands == 1 and commands[1]:match("normal%-opened '0xabc'$"))
print("PASS: search and bar binds, application shortcuts, both Super keys, terminal mapping, reduced motion")
