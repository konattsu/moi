"""Real compositor regression test. Run in the hyprland-test devcontainer/DBus session.

Private headless Sway hosts a nested Hyprland; no host session or settings are used.
"""

import json
import os
import shlex
import sys
from unittest.mock import patch
from pathlib import Path
import subprocess
import tempfile
import time
import unittest


FILES = Path(__file__).resolve().parents[1] / "files"


def until(check, description, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = check()
        if result:
            return result
        time.sleep(.05)
    raise AssertionError("Timed out: " + description)


def main():
    if not list(Path("/dev/dri").glob("renderD*")):
        raise unittest.SkipTest("Hyprland requires a DRM render node; this container has no /dev/dri. Config and Lua tests remain runnable.")
    with tempfile.TemporaryDirectory(prefix="mh-") as directory:
        root = Path(directory)
        for name in ("r", "config", "cache", "data"):
            (root / name).mkdir(mode=0o700)
        env = {**os.environ, "XDG_RUNTIME_DIR": str(root / "r"),
               "XDG_CONFIG_HOME": str(root / "config"), "XDG_CACHE_HOME": str(root / "cache"),
               "XDG_DATA_HOME": str(root / "data"), "LIBGL_ALWAYS_SOFTWARE": "1",
               "HYPRLAND_NO_SD_VARS": "1", "NO_AT_BRIDGE": "1"}
        env.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
        env.pop("WAYLAND_DISPLAY", None)
        config = root / "sway.conf"
        config.write_text("output HEADLESS-1 mode 1400x900\nseat seat0 fallback true\n")
        processes = []
        with (root / "sway.log").open("w+") as sway_log, (root / "hypr.log").open("w+") as log:
            try:
                processes.append(subprocess.Popen(["sway", "-c", str(config)],
                    env={**env, "WLR_BACKENDS": "headless", "WLR_RENDERER": "gles2", "WLR_RENDERER_ALLOW_SOFTWARE": "1", "WLR_HEADLESS_OUTPUTS": "1"},
                    stdout=sway_log, stderr=sway_log))
                def socket():
                    if processes[0].poll() is not None:
                        sway_log.seek(0)
                        raise RuntimeError(sway_log.read())
                    return next((p.name for p in (root / "r").glob("wayland-*") if not p.name.endswith(".lock")), None)
                parent_socket = until(socket, "Sway socket")
                config = root / "hyprland.lua"
                config.write_text('''
hl.monitor({ output = "", mode = "1400x900@60", position = "auto", scale = 1 })
moi = assert(loadfile(%s))(%s, { confirm_delete = function(id) end })
hl.config({ general = { layout = "lua:moi-ring", gaps_in = 0, gaps_out = 0, border_size = 0 },
    input = { follow_mouse = 0 }, animations = { enabled = false },
    misc = { disable_hyprland_logo = true, force_default_wallpaper = 0 } })
hl.window_rule({ match = { class = "^kitty$" }, tile = true })
''' % (json.dumps(str(FILES / "workspaces.lua")), json.dumps(str(FILES) + "/")))
                processes.append(subprocess.Popen(["Hyprland", "-c", str(config)],
                    env={**env, "WAYLAND_DISPLAY": parent_socket}, stdout=log, stderr=log))
                def instance():
                    if processes[1].poll() is not None:
                        log.seek(0)
                        raise RuntimeError(log.read())
                    return next((p.name for p in (root / "r/hypr").glob("*") if (p / ".socket.sock").exists()), None)
                signature = until(instance, "Hyprland socket", 20)
                env["HYPRLAND_INSTANCE_SIGNATURE"] = signature

                def ctl(*args):
                    return subprocess.check_output(["hyprctl", "-i", signature, *args], env=env, text=True, stderr=subprocess.STDOUT)

                def query(name):
                    return json.loads(ctl("-j", name))

                def evaluate(code):
                    output = ctl("eval", code)
                    assert output.strip() == "ok", output

                until(lambda: query("monitors"), "nested monitor")
                assert not ctl("configerrors").strip(), ctl("configerrors")
                print("PASS: private Hyprland initialized", flush=True)
                for title in ("A", "B", "C", "D"):
                    evaluate('hl.exec_cmd(' + json.dumps("kitty --config NONE --class moi-ring-test --title " + title + " sh -c 'sleep 300'") + ')')
                    until(lambda: any(w["title"] == title for w in query("clients")), title)
                print("PASS: four real windows mapped", flush=True)
                # Further assertions below use the actual geometry reported by Hyprland.
                by_title = {w["title"]: w["address"] for w in query("clients")}
                def select(title):
                    evaluate('moi.action("focus", nil, ' + json.dumps(by_title[title]) + ')')
                    until(lambda: query("activewindow").get("address") == by_title[title], "focus " + title)
                    time.sleep(.08)
                def action(name):
                    evaluate('moi.action(' + json.dumps(name) + ')')
                    time.sleep(.08)
                for title in ("A", "C", "D"):
                    select(title)
                    action("half")
                select("B")
                action("full")
                select("C")
                action("right")
                assert query("activewindow")["title"] == "D"
                action("right")
                assert query("activewindow")["title"] == "A"
                geometry = {w["title"]: (w["at"], w["size"]) for w in query("clients")}
                assert geometry["D"][0][0] < geometry["A"][0][0], geometry
                assert geometry["D"][0][0] >= 0 and geometry["A"][0][0] + geometry["A"][1][0] <= 1400, geometry
                action("left")
                assert query("activewindow")["title"] == "D"
                assert geometry == {w["title"]: (w["at"], w["size"]) for w in query("clients")}
                print("PASS: cyclic D/A adjacency and stationary half-width focus", flush=True)
                # Exercise the production controller and PID handoff with real
                # mapped kitty windows. This private DBus session has no UWSM
                # user manager; only that service boundary is replaced here.
                sys.path.insert(0, str(FILES))
                import backend
                def run_backend(*args, data=None):
                    return subprocess.run(args, input=data, env=env, check=True,
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5).stdout
                pad = backend.Scratchpad(root / "r")
                kitty_cache = root / "kitty-cache"
                kitty_cache.mkdir()
                (root / "config/kitty").mkdir()
                # Only diagnostic windows bypass close confirmation.
                (root / "config/kitty/kitty.conf").write_text("confirm_os_window_close 0\n")
                def launch_dispatch(expression):
                    # The private test session has no UWSM service manager. Keep
                    # production rules/token handoff and replace only its wrapper.
                    if expression.startswith("hl.dsp.exec_cmd("):
                        command, length = json.JSONDecoder().raw_decode(expression[len("hl.dsp.exec_cmd("):])
                        command = command.replace("uwsm app -t service -- env ",
                            "env " + shlex.quote("KITTY_CACHE_DIRECTORY=" + str(kitty_cache)) + " ", 1)
                        expression = "hl.dsp.exec_cmd(" + json.dumps(command) + expression[len("hl.dsp.exec_cmd(") + length:]
                    output = ctl("dispatch", expression)
                    assert output.strip() == "ok", output
                with patch.object(backend, "run", side_effect=run_backend), patch.object(backend, "dispatch", side_effect=launch_dispatch):
                    previous = []
                    for _ in range(3):
                        # Regression: --start-as normal alone still restores this
                        # state in kitty and maximizes after the initial map.
                        (kitty_cache / "main.json").write_text(json.dumps({
                            "window-size": [1000, 600], "window-state": "maximized"}))
                        pad.execute("toggle")
                        current = pad.current()
                        assert current["class"] == "kitty", current
                        address = current["address"]
                        def correct_geometry():
                            window = next(w for w in query("clients") if w["address"] == address)
                            monitor = next(m for m in query("monitors") if m["focused"])
                            x, y, width, height = backend.scratch_geometry(monitor, pad.settings)
                            return window["floating"] and not window["fullscreen"] and all(
                                abs(a - b) <= 2 for a, b in zip(window["at"] + window["size"], [x, y, width, height]))
                        until(correct_geometry, "scratchpad geometry after startup")
                        # An immediate successful sample is insufficient: kitty's
                        # cached maximize request arrives after initial sizing.
                        for _ in range(15):
                            time.sleep(.075)
                            assert correct_geometry(), "Initial geometry was overwritten after mapping"
                        pad.execute("toggle")
                        pad.execute("toggle")
                        until(correct_geometry, "scratchpad geometry after hide/show")
                        pad.execute("tile")
                        # Initial fullscreen_state must not block later explicit
                        # fullscreen actions on the released ordinary window.
                        evaluate('hl.dispatch(hl.dsp.window.fullscreen_state({window="address:' + address + '",internal=2,client=2,action="set",layout_aware=false}))')
                        until(lambda: next(w for w in query("clients") if w["address"] == address)["fullscreen"] == 2,
                              "fullscreen on released window")
                        evaluate('hl.dispatch(hl.dsp.window.fullscreen_state({window="address:' + address + '",internal=0,client=0,action="set",layout_aware=false}))')
                        assert not pad.path.exists()
                        previous.append(address)
                        assert all(any(w["address"] == old and w["workspace"]["id"] > 0 for w in query("clients")) for old in previous)
                    pad.execute("adopt")
                    until(correct_geometry, "scratchpad geometry after adopting regular kitty")
                    pad.execute("tile")
                print("PASS: real scratchpad startup/release three times and regular-kitty adoption", flush=True)

            except Exception:
                log.seek(0)
                print(log.read()[-16000:], flush=True)
                raise
            finally:
                for process in reversed(processes):
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()


if __name__ == "__main__":
    try:
        main()
    except unittest.SkipTest as error:
        print("SKIP:", error)
