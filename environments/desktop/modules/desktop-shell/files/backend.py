"""Desktop actions and search data. No GUI imports, shell interpolation or host setup."""

import fcntl
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import time
import urllib.parse
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
BRIGHTNESS_MIN = 5


def run(*args, data=None):
    return subprocess.run(
        args, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        check=True, timeout=5,
    ).stdout


def spawn(*args):
    # Applications belong to independent UWSM units, not the panel's cgroup.
    return subprocess.Popen(("uwsm", "app", "-t", "service", "--", *args), start_new_session=True)


def hypr_json(what):
    return json.loads(run("hyprctl", "-j", what))


def dispatch(expression):
    result = run("hyprctl", "dispatch", expression).decode()
    if result.strip() != "ok":
        raise RuntimeError(result.strip())


def workspace_action(action, value=None, address=None, follow=False):
    """Call the compositor-owned controller; never maintain a second mutable order."""
    if address is not None:
        selector(address)
    expression = "moi.action(" + ",".join((json.dumps(action),
        "nil" if value is None else json.dumps(value),
        "nil" if address is None else json.dumps(address), str(bool(follow)).lower())) + ")"
    result = run("hyprctl", "eval", expression).decode().strip()
    if result != "ok":
        raise RuntimeError(result)


def workspace_state():
    instance = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "default")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", instance):
        raise ValueError("Invalid compositor instance")
    directory = os.environ.get("XDG_RUNTIME_DIR")
    if not directory:
        return None
    try:
        return json.loads((Path(directory) / ("moi-workspaces-" + instance + ".json")).read_text())
    except FileNotFoundError:
        return None


def scoped_windows(windows, workspace=None):
    """None searches ordinary workspaces and the scratchpad workspace."""
    return [w for w in windows if
            (w.get("workspace", {}).get("id", 0) > 0 and
             (workspace is None or w["workspace"]["id"] == workspace)) or
            (workspace is None and w.get("workspace", {}).get("name") == "special:moi-scratch")]


def shortcut_rows():
    """Read active bindings so local overrides and generated chords stay visible."""
    rows = []
    for binding in hypr_json("binds"):
        mask = binding.get("modmask", 0)
        key = binding.get("key") or f"code:{binding.get('keycode', 0)}"
        if not mask & 64 and key not in ("Super_L", "Super_R"):
            continue
        modifiers = [name for bit, name in ((64, "Super"), (4, "Ctrl"), (8, "Alt"),
                                          (1, "Shift"), (32, "Mod3"), (128, "Mod5"))
                     if mask & bit]
        chord = " + ".join([*modifiers, key])
        if binding.get("release"):
            chord += " (release)"
        description = binding.get("description") or " ".join(
            str(binding.get(field, "")) for field in ("dispatcher", "arg")).strip() or "Custom action"
        if binding.get("submap"):
            description += " · " + binding["submap"]
        rows.append({"keys": chord, "description": description})
    return sorted(rows, key=lambda row: (row["keys"].casefold(), row["description"].casefold()))


def selector(address):
    if not re.fullmatch(r"0x[0-9a-fA-F]+", address):
        raise ValueError("Invalid window address")
    return json.dumps("address:" + address)


def close_zen(address):
    target = selector(address)
    # The confirmation layer can take focus; never close the new active window.
    if any(window.get("address") == address and window.get("class") in ("zen", "zen-browser")
           for window in hypr_json("clients")):
        dispatch("hl.dsp.window.close({window=" + target + "})")


def application_name(class_name):
    if class_name == "kitty":
        return "Terminal"
    if class_name == "moi-scratchpad" or class_name.startswith("moi-scratchpad-"):
        return "Scratchpad"
    if class_name in ("zen", "zen-browser"):
        return "Zen"
    return class_name or "Application"


def window_detail(window):
    name = application_name(window.get("class", ""))
    state = workspace_state() or {}
    if window.get("workspace", {}).get("name") == "special:moi-scratch":
        return name + " · Scratchpad"
    source = window.get("workspace", {})
    workspace = source.get("name", "")
    for item in state.get("workspaces", []):
        if item["id"] == source.get("id"):
            workspace = str(item["position"]) + (" · " + workspace if workspace and workspace != str(item["id"]) else "")
            break
    return name if not workspace or workspace.startswith("special:") else name + " · " + workspace


def search_rows(text, apps, windows, clips, search_url):
    text = text.lstrip()
    prefixes = {"@": "app", "%": "window", "$": "clip", "&": "web"}
    kind = prefixes.get(text[:1])
    query = (text[1:] if kind else text).strip()
    needle = query.casefold()
    if not query and kind is None:
        return []
    rows = []
    for app in apps:
        if kind in (None, "app") and needle in app["search"].casefold():
            rows.append({"kind": "app", "label": app["name"], "detail": "", "value": app["id"]})
    for window in windows:
        title = window.get("title", "")
        app_name = application_name(window.get("class", ""))
        if kind in (None, "window") and needle in (title + " " + window.get("class", "") + " " + app_name).casefold():
            rows.append({"kind": "window", "label": title or window.get("class", "Window"),
                         "detail": window_detail(window),
                         "value": window["address"]})
    for clip in clips:
        if kind in (None, "clip") and needle in clip.casefold():
            rows.append({"kind": "clip", "label": clip.partition("\t")[2], "detail": "", "value": clip})
    if kind == "web" or (query and kind is None):
        url = search_url.replace("{query}", urllib.parse.quote(query, safe=""))
        rows.append({"kind": "web", "label": query or urllib.parse.urlparse(search_url).hostname or "Web", "detail": "", "value": url})
    # Limit each category so a large application list cannot hide windows or history.
    result = []
    for group in ("window", "app", "clip", "web"):
        result.extend([row for row in rows if row["kind"] == group][:25])
    return result


def activate(row, app_lookup):
    if row["kind"] == "app":
        if row["value"] not in app_lookup:
            raise ValueError("Application is no longer available")
        spawn(row["value"])
    elif row["kind"] == "window":
        pad = configured_scratchpad()
        current = pad.current()
        if current and current["address"] == row["value"]:
            pad.execute("show")
        else:
            hide_scratchpad()
            workspace_action("focus", address=row["value"])
    elif row["kind"] == "workspace":
        focus_workspace(row["value"])
    elif row["kind"] == "clip":
        data = run("cliphist", "decode", data=row["value"].encode())
        run("wl-copy", data=data)
        # Explicitly promote it even if the watcher has not received the event yet.
        run("cliphist", "store", data=data)
    elif row["kind"] == "web":
        spawn("xdg-open", row["value"])


class BarState:
    """A pinned bar and a temporary OSD share visibility without stealing focus."""

    def __init__(self, pinned=False):
        self.pinned = pinned
        self.open = self.bar = pinned
        self.generation = 0

    def show(self):
        self.open = self.bar = True
        self.generation += 1

    def toggle(self):
        self.pinned = not self.bar
        self.open = self.bar = self.pinned
        self.generation += 1

    def close(self):
        self.open = self.bar = self.pinned
        self.generation += 1

    def flash(self):
        self.bar = True
        self.generation += 1
        return self.generation

    def expire(self, generation):
        if generation == self.generation and not self.open:
            self.bar = False


def workspace_selector(workspace):
    if not isinstance(workspace, int) or isinstance(workspace, bool) or workspace < 1:
        raise ValueError("Invalid workspace ID")
    return str(workspace)


def focus_workspace(workspace):
    workspace_selector(workspace)
    hide_scratchpad()
    workspace_action("visit", workspace)


def move_to_workspace(address, workspace, follow=True):
    workspace_selector(workspace)
    workspace_action("move", workspace, address, follow)


def workspace_snapshot():
    source = hypr_json("activewindow")
    address = source.get("address") if source.get("workspace", {}).get("id", 0) > 0 else None
    return workspace_cards(hypr_json("workspaces"), hypr_json("clients"),
                           hypr_json("activeworkspace")), address


def workspace_cards(workspaces, windows, active):
    """Use the controller's stable IDs and dynamic positions, including empty spaces."""
    # Hyprland can omit the numeric ID of a special workspace.
    regular_workspaces = [w for w in workspaces if w.get("id", 0) > 0]
    state = workspace_state()
    order = state["workspaces"] if state else [
        {"id": w["id"], "position": i + 1} for i, w in enumerate(
            sorted(regular_workspaces, key=lambda w: w["id"]))]
    cards = {w["id"]: {"id": w["id"], "position": w["position"], "name": str(w["position"]),
                       "windows": [], "active": w["id"] == active.get("id")} for w in order}
    for workspace in regular_workspaces:
        identity = workspace["id"]
        if identity in cards:
            name = workspace.get("name", str(identity))
            if name != str(identity):
                cards[identity]["name"] += " · " + name
    for window in windows:
        identity = window.get("workspace", {}).get("id", 0)
        if identity in cards:
            cards[identity]["windows"].append(window)
    return sorted(cards.values(), key=lambda c: c["position"])


def window_tiles(windows, width, height):
    """Fit the window arrangement into a workspace thumbnail, including floats."""
    if not windows:
        return []
    rectangles = []
    for index, window in enumerate(windows):
        x, y = window.get("at", [index * 200, 0])
        w, h = window.get("size", [200, 160])
        rectangles.append((window, x, y, max(1, w), max(1, h)))
    left = min(r[1] for r in rectangles)
    top = min(r[2] for r in rectangles)
    span_x = max(r[1] + r[3] for r in rectangles) - left
    span_y = max(r[2] + r[4] for r in rectangles) - top
    scale = min(width / span_x, height / span_y)
    offset_x, offset_y = (width - span_x * scale) / 2, (height - span_y * scale) / 2
    return [(window, round(offset_x + (x - left) * scale), round(offset_y + (y - top) * scale),
             max(1, int(w * scale) - 2), max(1, int(h * scale) - 2))
            for window, x, y, w, h in rectangles]


def configured_scratchpad():
    instance = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "default")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", instance):
        raise ValueError("Invalid compositor instance")
    runtime = Path(os.environ["XDG_RUNTIME_DIR"]) / ("moi-desktop-" + instance)
    runtime.mkdir(mode=0o700, exist_ok=True)
    settings = json.loads((ROOT / "config/settings.json").read_text())["scratchpad"]
    return Scratchpad(runtime, settings)


def launch_kitty(identity):
    # exec preserves this PID; unlike the UWSM launcher PID it identifies the client.
    Path(identity).write_text(str(os.getpid()))
    # kitty treats --start-as normal as unspecified and otherwise restores a
    # cached maximized state after mapping. Geometry belongs to the compositor.
    os.execvp("kitty", ("kitty", "--start-as", "normal", "--override", "remember_window_size=no"))


class Scratchpad:
    """A single runtime-owned window; tiling releases ownership, adoption replaces it."""

    def __init__(self, runtime, settings=None):
        self.runtime = Path(runtime)
        self.path = self.runtime / "scratch.json"
        self.settings = settings or {"width": .8, "height": .8, "top": 24}

    def current(self):
        try:
            saved = json.loads(self.path.read_text())
        except (FileNotFoundError, ValueError):
            return None
        return next((w for w in hypr_json("clients")
                     if w["address"] == saved["address"] and w["pid"] == saved["pid"]), None)

    def remember(self, window):
        self.path.write_text(json.dumps({"address": window["address"], "pid": window["pid"]}))

    def forget(self):
        self.path.unlink(missing_ok=True)

    def floating(self, window):
        target = selector(window["address"])
        monitor = next(m for m in hypr_json("monitors") if m["focused"])
        x, y, width, height = scratch_geometry(monitor, self.settings)
        normalize_window(target)
        dispatch("hl.dsp.window.float({window=" + target + ',action="enable"})')
        dispatch("hl.dsp.window.resize({window=" + target + f",x={width},y={height}" + "})")
        dispatch("hl.dsp.window.move({window=" + target + f",x={x},y={y}" + "})")
        dispatch("hl.dsp.window.tag({window=" + target + ',tag="+moi-scratch"})')
        dispatch("hl.dsp.focus({window=" + target + "})")
        dispatch("hl.dsp.window.alter_zorder({window=" + target + ',mode="top"})')

    def launch(self, identity):
        monitor = next(m for m in hypr_json("monitors") if m["focused"])
        x, y, width, height = scratch_geometry(monitor, self.settings)
        # Exec rules apply to this launch at mapping, after ordinary class rules.
        # The token must cross UWSM's service boundary; app class stays "kitty".
        command = ('uwsm app -t service -- env HL_EXEC_RULE_TOKEN="$HL_EXEC_RULE_TOKEN" ' +
                   shlex.join((sys.executable, str(ROOT / "backend.py"), "launch-kitty", str(identity))))
        rules = ('{workspace="special:moi-scratch silent",float=true,no_initial_focus=true,' +
                 'fullscreen_state="0 0",monitor=' + json.dumps(monitor["name"]) +
                 f',size={{{width},{height}}},move={{{x - monitor["x"]},{y - monitor["y"]}}}' + '}')
        dispatch("hl.dsp.exec_cmd(" + json.dumps(command) + "," + rules + ")")

    def execute(self, action):
        # Also serialize separate command invocations and double taps during startup.
        with (self.runtime / "scratch.lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            current = self.current()
            if action == "tile":
                if not current:
                    return
                target = selector(current["address"])
                normalize_window(target)
                workspace = hypr_json("activeworkspace")["id"]
                dispatch("hl.dsp.window.move({window=" + target + f",workspace={workspace}" + "})")
                dispatch("hl.dsp.window.tag({window=" + target + ',tag="-moi-scratch"})')
                dispatch("hl.dsp.window.float({window=" + target + ',action="disable"})')
                self.forget()
                return
            if action == "adopt":
                active = hypr_json("activewindow")
                if active.get("class") not in ("kitty", "moi-scratchpad") and not active.get("class", "").startswith("moi-scratchpad-"):
                    raise RuntimeError("Focus a kitty window before moving it to the scratchpad.")
                if current and current["address"] != active["address"]:
                    dispatch("hl.dsp.window.close({window=" + selector(current["address"]) + "})")
                    # Do not orphan an old scratchpad when a close request is refused.
                    for _ in range(30):
                        if not self.current():
                            break
                        time.sleep(.05)
                    else:
                        raise RuntimeError("The current scratchpad did not close. Adoption was cancelled.")
                current = active
                normalize_window(selector(current["address"]))
                dispatch("hl.dsp.window.move({window=" + selector(current["address"]) +
                         ',workspace="special:moi-scratch"})')
                self.remember(current)
                self.show(current)
                return
            if current:
                if current["workspace"]["name"] != "special:moi-scratch":
                    dispatch("hl.dsp.window.move({window=" + selector(current["address"]) +
                             ',workspace="special:moi-scratch"})')
                monitor = next(m for m in hypr_json("monitors") if m["focused"])
                if action != "show" and monitor.get("specialWorkspace", {}).get("name") == "special:moi-scratch":
                    dispatch('hl.dsp.workspace.toggle_special("moi-scratch")')
                else:
                    self.show(current)
                return
            self.forget()
            # UWSM owns the process. A tiny exec wrapper reports the actual kitty
            # PID, so startup does not require a different app class or title.
            with tempfile.TemporaryDirectory(prefix="scratch-launch-", dir=self.runtime) as directory:
                identity = Path(directory) / "pid"
                self.launch(identity)
                for _ in range(100):
                    try:
                        pid = int(identity.read_text())
                    except (FileNotFoundError, ValueError):
                        pid = None
                    window = next((w for w in hypr_json("clients") if w.get("pid") == pid), None) if pid else None
                    if (window and window.get("floating") and
                            window.get("workspace", {}).get("name") == "special:moi-scratch" and
                            not window.get("fullscreen", 0) and not window.get("fullscreenClient", 0)):
                        # Keep ownership if a later focus/display action fails;
                        # retrying must not launch a second terminal.
                        self.remember(window)
                        self.show(window)
                        return
                    time.sleep(.05)
            raise RuntimeError("The scratchpad terminal did not reach its initial floating state.")

    def show(self, window):
        monitor = next(m for m in hypr_json("monitors") if m["focused"])
        if monitor.get("specialWorkspace", {}).get("name") != "special:moi-scratch":
            dispatch('hl.dsp.workspace.toggle_special("moi-scratch")')
        # Apply logical geometry only after the special workspace is visible.
        self.floating(window)


def scratch_geometry(monitor, settings):
    width, height = monitor["width"], monitor["height"]
    if monitor.get("transform", 0) % 2:
        width, height = height, width
    width, height = width / monitor["scale"], height / monitor["scale"]
    left, top, right, bottom = monitor.get("reserved", [0, 0, 0, 0])
    usable_w, usable_h = width - left - right, height - top - bottom
    w = round(usable_w * settings["width"])
    h = round(min(usable_h * settings["height"], usable_h - settings["top"]))
    x = round(monitor.get("x", 0) + left + (usable_w - w) / 2)
    y = round(monitor.get("y", 0) + top + settings["top"])
    return x, y, w, h


def hide_scratchpad():
    monitor = next(m for m in hypr_json("monitors") if m["focused"])
    if monitor.get("specialWorkspace", {}).get("name") == "special:moi-scratch":
        dispatch('hl.dsp.workspace.toggle_special("moi-scratch")')


def normalize_window(target):
    # Hyprland rejects float/resize while either fullscreen state is active.
    # Maximized (1) is a fullscreen state too, not only fullscreen (2).
    dispatch("hl.dsp.window.fullscreen_state({window=" + target +
             ',internal=0,client=0,action="set",layout_aware=false})')


def capture_preview(window):
    """Capture the toplevel, never a screen crop that could show another app."""
    identifier = str(window.get("stableId", ""))
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", identifier):
        return None
    try:
        result = subprocess.run(("grim", "-T", identifier, "-t", "png", "-l", "0", "-"),
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode == 0 and result.stdout.startswith(b"\x89PNG\r\n\x1a\n"):
        return result.stdout
    return None


def control(action):
    if action in ("brightness-up", "brightness-down"):
        run("brightnessctl", "--class=backlight", "--min-value=" + str(brightness_minimum()),
            "set", "5%+" if action == "brightness-up" else "5%-")
        return
    commands = {
        "volume-up": ("wpctl", "set-volume", "-l", "1", "@DEFAULT_AUDIO_SINK@", "5%+"),
        "volume-down": ("wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "5%-"),
        "mute": ("wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"),
    }
    run(*commands[action])


def get_level(kind):
    if kind == "audio":
        match = re.search(r"Volume:\s*([0-9.]+)", run("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@").decode())
        if not match:
            raise ValueError("The audio device did not report its volume.")
        return min(100, round(float(match[1]) * 100))
    current = int(run("brightnessctl", "--class=backlight", "get"))
    maximum = int(run("brightnessctl", "--class=backlight", "max"))
    return round(current / maximum * 100)


def brightness_minimum():
    # brightnessctl's --min-value is a raw device value, not a percentage.
    import math
    maximum = int(run("brightnessctl", "--class=backlight", "max"))
    return max(1, math.ceil(maximum * BRIGHTNESS_MIN / 100))


def set_level(kind, value):
    value = max(0 if kind == "audio" else BRIGHTNESS_MIN, min(100, round(value)))
    if kind == "audio":
        run("wpctl", "set-volume", "-l", "1", "@DEFAULT_AUDIO_SINK@", str(value) + "%")
    else:
        run("brightnessctl", "--class=backlight", "--min-value=" + str(brightness_minimum()), "set", str(value) + "%")


def write_output(path, content):
    path = Path(path)
    if path.is_symlink():
        raise ValueError("Refusing to replace generated symlink: " + str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_text() != content:
        # mkstemp avoids following a pre-existing temporary symlink.
        import tempfile
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as temporary:
            temporary.write(content)
        Path(temporary.name).chmod(0o644)
        Path(temporary.name).replace(path)


def render(destination, profile_destination=None):
    from render_theme import render as render_theme
    render_theme(destination, profile_destination, root=ROOT)


if __name__ == "__main__":
    import sys
    if len(sys.argv) in (3, 4) and sys.argv[1] == "render":
        render(sys.argv[2], sys.argv[3] if len(sys.argv) == 4 else None)
    elif len(sys.argv) == 3 and sys.argv[1] == "launch-kitty":
        launch_kitty(sys.argv[2])
    else:
        raise SystemExit("Usage: backend.py render OUTPUT_DIRECTORY [FCITX_PROFILE] | launch-kitty PID_FILE")
