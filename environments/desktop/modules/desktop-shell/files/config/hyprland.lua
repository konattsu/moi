-- Hyprland Lua configuration. Personal overrides belong in hypr/local.lua.
local config = os.getenv("XDG_CONFIG_HOME") or (os.getenv("HOME") .. "/.config")
local root = config .. "/moi-desktop/"
local colors = dofile(root .. "generated/theme.lua")
local settings = dofile(root .. "generated/settings.lua")
local function quote(s) return "'" .. s:gsub("'", "'\\''") .. "'" end
local controller = "python3 " .. quote(root .. "desktop.py") .. " "
local function command(action) return hl.dsp.exec_cmd(controller .. action) end
local function bind(key, action, description, flags)
    flags = flags or {}
    flags.description = description
    hl.bind(key, action, flags)
end

hl.monitor({ output = "", mode = "preferred", position = "auto", scale = "auto" })
hl.config({
    general = {
        layout = "dwindle", gaps_in = 5, gaps_out = 10, border_size = 1,
        col = { active_border = colors.accent, inactive_border = colors.border },
    },
    decoration = {
        rounding = 10, active_opacity = 1, inactive_opacity = 1,
        blur = { enabled = false }, shadow = { enabled = false },
    },
    animations = { enabled = not settings.reduced_motion },
    dwindle = { preserve_split = true },
    input = {
        kb_layout = settings.keyboard_layout,
        -- A bindable non-locking keysym: no Caps state or root-level keyd needed.
        kb_options = "caps:menu",
        repeat_delay = 400,
        repeat_rate = 30,
        follow_mouse = 0,
        special_fallthrough = true,
        touchpad = { scroll_factor = settings.touchpad_scroll_factor },
    },
    misc = { disable_hyprland_logo = true, force_default_wallpaper = 0 },
})
local touchpad_enabled = true
hl.device({ name = settings.touchpad_name, sensitivity = settings.touchpad_sensitivity, enabled = touchpad_enabled })
local function toggle_touchpad()
    local enabled = not touchpad_enabled
    hl.device({ name = settings.touchpad_name, enabled = enabled })
    touchpad_enabled = enabled
    hl.exec_cmd("notify-send 'Touchpad' '" .. (enabled and "Enabled" or "Disabled") .. "'")
end
hl.animation({ leaf = "global", enabled = not settings.reduced_motion, speed = 1.6, bezier = "default" })
hl.animation({ leaf = "specialWorkspace", enabled = not settings.reduced_motion, speed = 2, bezier = "default", style = "slidevert" })
hl.layer_rule({ match = { namespace = "^moi-launcher$" }, no_anim = true })
hl.window_rule({ match = { class = "^kitty$" }, tile = true })
hl.window_rule({ match = { float = false }, rounding = 0 })
hl.window_rule({
    match = { class = "^moi-scratchpad(-.*)?$" },
    workspace = "special:moi-scratch silent", float = true,
    size = { "monitor_w*" .. settings.scratch_width, "monitor_h*" .. settings.scratch_height },
    move = { "(monitor_w-window_w)/2", settings.scratch_top },
    animation = "slide top",
    fullscreen_state = "0 0", suppress_event = "maximize fullscreen",
})
hl.window_rule({ match = { tag = "moi-scratch" }, opacity = string.format("%.2f override %.2f override", settings.scratch_opacity, settings.scratch_opacity) })
-- Browser gets a predictable home; other workspaces remain free.
hl.window_rule({ match = { class = "^(zen|zen-browser)$" }, workspace = "1" })
for i = 1, 5 do
    hl.workspace_rule({ workspace = tostring(i), persistent = true })
end

-- Snapshot IDs, never retain live Workspace objects. Observe all navigation paths,
-- including window search and Waybar, rather than only the numbered keybinds.
local visits, visit_index = {}, 0
local replaying = false
local function remember_workspace()
    local ws = hl.get_active_workspace()
    if replaying or not ws or ws.special or ws.id < 1 then return end
    if visits[visit_index] == ws.id then return end
    for i = #visits, visit_index + 1, -1 do visits[i] = nil end
    table.insert(visits, ws.id)
    if #visits > 100 then table.remove(visits, 1) end
    visit_index = #visits
end
local function travel_workspace(delta)
    remember_workspace()
    local next_index = visit_index + delta
    if not visits[next_index] then return end
    local previous_index = visit_index
    visit_index = next_index
    replaying = true
    local ok, result = pcall(hl.dispatch, hl.dsp.focus({ workspace = visits[visit_index] }))
    replaying = false
    if not ok or (result and result.ok == false) then visit_index = previous_index end
end
hl.on("workspace.active", remember_workspace)
hl.on("window.active", remember_workspace)
hl.on("config.reloaded", remember_workspace)
remember_workspace()
bind("SUPER + Z", function() travel_workspace(-1) end, "Previous workspace in history")
bind("SUPER + SHIFT + Z", function() travel_workspace(1) end, "Next workspace in history")

bind("SUPER + B", toggle_touchpad, "Toggle touchpad")
bind("XF86TouchpadToggle", toggle_touchpad, "Toggle touchpad")
bind("SUPER + slash", command("shortcuts"), "Keyboard shortcuts")

-- Native modifier-only releases never open search after a shortcut chord.
bind("Super_L", command("toggle-search"), "Toggle search", { release = true })
bind("Super_R", command("toggle-search"), "Toggle search", { release = true })
bind("SUPER + Space", command("bar"), "Toggle bar")
bind("SUPER + O", command("workspaces"), "Workspace overview")
bind("SUPER + SHIFT + O", command("overview"), "Window overview")
bind("SUPER + P", command("search '$'"), "Clipboard history")
bind("SUPER + U", command("toggle"), "Toggle scratchpad")
bind("SUPER + SHIFT + U", command("tile"), "Tile scratchpad")
bind("SUPER + CTRL + U", command("adopt"), "Move terminal into scratchpad")
bind("SUPER + R", command("lock"), "Lock screen")
bind("SUPER + S", hl.dsp.exec_cmd("sh -c " .. quote([[
    dir="$HOME/Pictures/Screenshots"
    file="$dir/$(date +%Y-%m-%d_%H-%M-%S-%N).png"
    mkdir -p "$dir" && grim "$file" && notify-send "Screenshot saved" "$file"
]])), "Save screenshot")
bind("SUPER + G", hl.dsp.exec_cmd("uwsm app -t service -- kitty"), "Open terminal")
bind("SUPER + E", hl.dsp.exec_cmd("uwsm app -t service -- thunar"), "Open file manager")
local function is_zen(window)
    return window and (window.class == "zen" or window.class == "zen-browser")
end
bind("SUPER + C", function()
    local window = hl.get_active_window()
    if not window then return end
    if is_zen(window) then
        hl.exec_cmd(controller .. "confirm-zen-close " .. quote(window.address))
    else
        hl.dispatch(hl.dsp.window.close({ window = "address:" .. window.address }))
    end
end, "Close window (confirm for Zen)")
-- Browser history, independent of workspace history. One action per swipe.
for direction, key in pairs({ left = "Left", right = "Right" }) do
    hl.gesture({ fingers = 3, direction = direction, action = function()
        local window = hl.get_active_window()
        if not is_zen(window) then return end
        hl.dispatch(hl.dsp.send_shortcut({ mods = "ALT", key = key, window = "address:" .. window.address }))
    end })
end
bind("SUPER + M", hl.dsp.window.fullscreen(), "Toggle fullscreen")
bind("SUPER + T", hl.dsp.layout("togglesplit"), "Toggle split direction")
bind("SUPER + SHIFT + T", hl.dsp.layout("swapsplit"), "Swap split regions")
bind("SUPER + CTRL + T", hl.dsp.layout("splitratio 1.0 exact"), "Reset split to 50:50")
bind("SUPER + Y", function()
    if not hl.get_active_window() then return end
    hl.dispatch(hl.dsp.window.fullscreen_state({ internal = 0, client = 0, action = "set", layout_aware = false }))
    hl.dispatch(hl.dsp.window.float())
end, "Toggle floating (exit fullscreen)")
for key, direction in pairs({ H = "left", J = "down", K = "up", L = "right" }) do
    bind("SUPER + " .. key, hl.dsp.focus({ direction = direction }), "Focus " .. direction)
    bind("SUPER + SHIFT + " .. key, hl.dsp.window.move({ direction = direction }), "Move window " .. direction)
    bind("SUPER + ALT + " .. key, hl.dsp.window.swap({ direction = direction }), "Swap window " .. direction)
    local x = (direction == "left" and -40) or (direction == "right" and 40) or 0
    local y = (direction == "up" and -40) or (direction == "down" and 40) or 0
    bind("SUPER + CTRL + " .. key, hl.dsp.window.resize({ x = x, y = y, relative = true }), "Resize window " .. direction, { repeating = true })
end
for i = 1, 10 do
    bind("SUPER + " .. (i % 10), hl.dsp.focus({ workspace = i }), "Go to workspace " .. i)
    bind("SUPER + SHIFT + " .. (i % 10), hl.dsp.window.move({ workspace = i }), "Move window to workspace " .. i)
    bind("SUPER + CTRL + SHIFT + " .. (i % 10), hl.dsp.window.move({ workspace = i, follow = false }), "Send window to workspace " .. i .. " without following")
end
hl.bind("Menu", hl.dsp.exec_cmd("fcitx5-remote -t"))
for key, action in pairs({
    XF86AudioRaiseVolume = "volume-up", XF86AudioLowerVolume = "volume-down",
    XF86AudioMute = "mute", XF86MonBrightnessUp = "brightness-up",
    XF86MonBrightnessDown = "brightness-down",
}) do
    hl.bind(key, command(action), { repeating = true })
end

hl.env("XMODIFIERS", "@im=fcitx")
hl.env("QT_IM_MODULE", "fcitx")
hl.env("GTK_IM_MODULE", "fcitx")
hl.env("LC_MESSAGES", "C.UTF-8")
hl.on("window.open", function(window)
    if window.class == "kitty" then
        hl.exec_cmd(controller .. "normal-opened " .. quote(window.address))
    end
end)
hl.on("hyprland.start", function()
    remember_workspace()
    hl.exec_cmd("systemctl --user start moi-desktop.service")
    hl.exec_cmd("systemctl --user start hyprpolkitagent.service")
end)
local override = config .. "/hypr/local.lua"
local file = io.open(override, "r")
if file then file:close(); dofile(override) end
