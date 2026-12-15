"""Desktop actions and search data. No GUI imports, shell interpolation or host setup."""

import itertools
import json
import os
from pathlib import Path
import re
import subprocess
import urllib.parse
import sys


ROOT = Path(__file__).resolve().parent
BRIGHTNESS_MIN = 5
SCRATCHPAD_APP_ID = "moi-scratchpad"
SCRATCHPAD_WORKSPACE = "scratchpad"


def run(*args, data=None):
    return subprocess.run(
        args, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        check=True, timeout=5,
    ).stdout


def spawn(*args):
    # Applications belong to independent UWSM units, not the panel's cgroup.
    return subprocess.Popen(("uwsm", "app", "-t", "service", "--", *args), start_new_session=True)


def runtime_directory():
    return Path(os.environ["XDG_RUNTIME_DIR"]) / "moi-desktop"


def niri_json(what):
    return json.loads(run("niri", "msg", "--json", what))


def search_workspace():
    return next((ws for ws in niri_json("workspaces") if ws["is_focused"]), {})


def search_windows():
    workspaces = {ws["id"]: ws["name"] or str(ws["idx"]) for ws in niri_json("workspaces")}
    return [
        {**window, "workspace_name": workspaces.get(window["workspace_id"], "")}
        for window in niri_json("windows")
        if window["app_id"] != SCRATCHPAD_APP_ID
    ]


def shortcut_rows():
    return json.loads((ROOT / "config/shortcuts.json").read_text())


def application_name(app_id):
    if app_id == "kitty":
        return "Terminal"
    if app_id in ("zen", "zen-browser"):
        return "Zen"
    return app_id or "Application"


def search_rows(text, apps, windows, clips, search_url, *, kind=None):
    query = text.strip()
    needle = query.casefold()
    if not query and kind in (None, "web"):
        return []
    rows = []
    if kind in (None, "window"):
        for window in itertools.islice((item for item in windows if needle in " ".join((
                item["title"] or "", item["app_id"] or "", application_name(item["app_id"]),
        )).casefold()), 25):
            app = application_name(window["app_id"])
            workspace = window["workspace_name"]
            rows.append({"kind": "window", "label": window["title"] or app,
                         "detail": f"{app} · {workspace}" if workspace else app, "value": window["id"]})
    if kind in (None, "app"):
        matching = (app for app in apps if needle in app["search"].casefold())
        for app in itertools.islice(matching, 25):
            rows.append({"kind": "app", "label": app["name"], "detail": "", "value": app["id"]})
    if kind in (None, "clip"):
        matching = (clip for clip in clips if needle in clip.casefold())
        for clip in itertools.islice(matching, 25):
            rows.append({"kind": "clip", "label": clip.partition("\t")[2], "detail": "", "value": clip})
    if kind in (None, "web"):
        url = search_url.replace("{query}", urllib.parse.quote(query, safe=""))
        rows.append({"kind": "web", "label": query, "detail": "", "value": url})
    return rows


def activate(row, app_lookup):
    if row["kind"] == "app":
        if row["value"] not in app_lookup:
            raise ValueError("Application is no longer available")
        spawn(row["value"])
    elif row["kind"] == "window":
        run("niri", "msg", "action", "focus-window", "--id", str(row["value"]))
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
    render_theme(destination, profile_destination, ROOT)


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4) or sys.argv[1] != "render":
        raise SystemExit("Usage: backend.py render OUTPUT_DIRECTORY [FCITX_PROFILE]")
    render(*sys.argv[2:])
