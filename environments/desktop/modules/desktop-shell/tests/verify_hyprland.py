"""Parse the shipped configuration with real Hyprland, without opening a session."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch


FILES = Path(__file__).resolve().parents[1] / "files"
sys.path.insert(0, str(FILES))
from render_theme import render
import backend


with tempfile.TemporaryDirectory(prefix="moi-verify-") as directory:
    root = Path(directory)
    config = root / "moi-desktop"
    shutil.copytree(FILES, config)
    render(config / "generated", root=config)
    runtime = root / "r"
    runtime.mkdir(mode=0o700)
    # Validate the exact rule table emitted by the launch path, without starting
    # a GUI process. Exec rules and window rules share Hyprland's effect parser.
    monitor = {"name": "TEST-1", "focused": True, "width": 2560, "height": 1600,
               "scale": 2, "x": 100, "y": 200, "reserved": [8, 32, 8, 8]}
    with patch.object(backend, "hypr_json", return_value=[monitor]), patch.object(backend, "dispatch") as dispatch:
        backend.Scratchpad(runtime).launch(runtime / "pid with spaces")
    expression = dispatch.call_args.args[0]
    _, length = backend.json.JSONDecoder().raw_decode(expression[len("hl.dsp.exec_cmd("):])
    rules = expression[len("hl.dsp.exec_cmd(") + length + 1:-1]
    path = config / "config/hyprland.lua"
    with path.open("a") as output:
        output.write('\nhl.window_rule({match={class="^moi-verify-unused$"},' + rules[1:] + ')\n')
    result = subprocess.run(["Hyprland", "--verify-config", "-c", str(config / "config/hyprland.lua")],
        env={**os.environ, "XDG_CONFIG_HOME": str(root), "XDG_RUNTIME_DIR": str(runtime)},
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=20)
    print(result.stdout)
    if result.returncode or "config ok" not in result.stdout.lower():
        raise SystemExit(result.returncode or 1)
