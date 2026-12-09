"""Real compositor regression test. Run in the hyprland-test devcontainer/DBus session.

Private headless Sway hosts a nested Hyprland; no host session or settings are used.
"""

import json
import os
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
