"""Parse the shipped configuration with real Hyprland, without opening a session."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


FILES = Path(__file__).resolve().parents[1] / "files"
sys.path.insert(0, str(FILES))
from render_theme import render


with tempfile.TemporaryDirectory(prefix="moi-verify-") as directory:
    root = Path(directory)
    config = root / "moi-desktop"
    shutil.copytree(FILES, config)
    render(config / "generated", root=config)
    runtime = root / "r"
    runtime.mkdir(mode=0o700)
    result = subprocess.run(["Hyprland", "--verify-config", "-c", str(config / "config/hyprland.lua")],
        env={**os.environ, "XDG_CONFIG_HOME": str(root), "XDG_RUNTIME_DIR": str(runtime)},
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=20)
    print(result.stdout)
    if result.returncode or "config ok" not in result.stdout.lower():
        raise SystemExit(result.returncode or 1)
