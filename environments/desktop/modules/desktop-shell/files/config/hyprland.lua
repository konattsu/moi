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

-- The controller owns logical workspace order; compositor IDs remain stable.
moi = assert(loadfile(root .. "workspaces.lua"))(root, {
    outer = 10,
    reduced_motion = settings.reduced_motion,
    confirm_delete = function(id)
        hl.exec_cmd(controller .. "confirm-workspace-delete " .. tostring(id))
    end,
})
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = "auto" })
hl.config({
    general = {
        -- The ring owns gaps so moving across a screen edge never changes width.
        layout = "lua:moi-ring", gaps_in = 0, gaps_out = 0, border_size = 1,
        col = { active_border = colors.accent, inactive_border = colors.border },
    },
    decoration = {
        rounding = 10, active_opacity = 1, inactive_opacity = 1,
        blur = { enabled = false }, shadow = { enabled = false },
    },
    animations = { enabled = not settings.reduced_motion },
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
hl.animation({ leaf = "workspaces", enabled = not settings.reduced_motion, speed = 2, bezier = "default", style = "slidevert" })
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
hl.window_rule({ match = { tag = "moi-shared" }, float = true,
    size = { "monitor_w*" .. settings.scratch_width, "monitor_h*" .. settings.scratch_height } })
local function action(name, value)
    return function() moi.action(name, value) end
end
bind("SUPER + Z", action("back"), "Return to previous concern")

bind("SUPER + B", toggle_touchpad, "Toggle touchpad")
bind("XF86TouchpadToggle", toggle_touchpad, "Toggle touchpad")
bind("SUPER + slash", command("shortcuts"), "Keyboard shortcuts")

-- Native modifier-only releases never open search after a shortcut chord.
bind("Super_L", command("toggle-search"), "Toggle search", { release = true })
bind("Super_R", command("toggle-search"), "Toggle search", { release = true })
bind("SUPER + Space", command("bar"), "Toggle bar")
bind("SUPER + O", command("workspaces"), "Workspace overview")
bind("SUPER + SHIFT + O", command("window-search all"), "Search all workspace windows")
bind("SUPER + P", command("search '$'"), "Clipboard history")
bind("SUPER + F", command("window-search current"), "Search current workspace windows")
bind("SUPER + U", action("share", "toggle"), "Toggle shared window")
bind("SUPER + SHIFT + U", action("share", "release"), "Return shared window to current workspace")
bind("SUPER + CTRL + U", action("share", "adopt"), "Share current window")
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
bind("SUPER + N", action("create"), "Create concern after current")
bind("SUPER + SHIFT + N", action("split"), "Split current window into new concern")
bind("SUPER + CTRL + N", action("delete"), "Delete current concern")
bind("SUPER + CTRL + M", command("workspace-merge"), "Merge current concern into another")
bind("SUPER + CTRL + H", action("smaller"), "Decrease window width", { repeating = true })
bind("SUPER + CTRL + L", action("larger"), "Increase window width", { repeating = true })
bind("SUPER + CTRL + J", action("half"), "Set window to half width")
bind("SUPER + CTRL + K", action("full"), "Set window to full width")
bind("SUPER + CTRL + T", action("fit-next"), "Fit next window into remaining width")
bind("SUPER + Y", function()
    if not hl.get_active_window() then return end
    hl.dispatch(hl.dsp.window.fullscreen_state({ internal = 0, client = 0, action = "set", layout_aware = false }))
    hl.dispatch(hl.dsp.window.float())
end, "Toggle floating (exit fullscreen)")
for key, name in pairs({ H = "left", J = "next", K = "previous", L = "right" }) do
    bind("SUPER + " .. key, action(name), "Focus " .. name)
end
for key, name in pairs({ H = "swap-left", J = "swap-down", K = "swap-up", L = "swap-right" }) do
    bind("SUPER + ALT + " .. key, action(name), "Reorder " .. name)
end
for i = 1, 10 do
    bind("SUPER + " .. (i % 10), action("goto", i), "Go to concern " .. i)
    bind("SUPER + SHIFT + " .. (i % 10), action("follow", i), "Move window to concern " .. i .. " and follow")
    bind("SUPER + CTRL + SHIFT + " .. (i % 10), action("send", i), "Send window to concern " .. i)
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
hl.on("hyprland.start", function()
    hl.exec_cmd("systemctl --user start moi-desktop.service")
    hl.exec_cmd("systemctl --user start hyprpolkitagent.service")
end)
local override = config .. "/hypr/local.lua"
local file = io.open(override, "r")
if file then file:close(); dofile(override) end
