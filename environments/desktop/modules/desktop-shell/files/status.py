"""Read the notification count without importing or starting a GUI."""

import json
import os
from pathlib import Path
import sys
import time


def badge():
    instance = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "default")
    path = Path(os.environ["XDG_RUNTIME_DIR"]) / ("moi-desktop-" + instance) / "notifications.json"
    try:
        count = max(0, int(json.loads(path.read_text())["count"]))
    except (OSError, ValueError, KeyError, TypeError):
        count = 0
    return {"text": str(count), "class": "pending" if count else "quiet"}


if __name__ == "__main__":
    if sys.argv[1:] == ["--workspaces"]:
        from backend import workspace_state
        previous = None
        while True:
            state = workspace_state() or {"workspaces": []}
            text = "  ".join("<b>" + str(w["position"]) + "</b>" if w["id"] == state.get("active")
                             else str(w["position"]) for w in state["workspaces"])
            output = json.dumps({"text": text})
            if output != previous:
                print(output, flush=True)
                previous = output
            time.sleep(.25)
    elif sys.argv[1:] in (["--next"], ["--previous"]):
        from backend import workspace_action
        workspace_action(sys.argv[1][2:])
    else:
        print(json.dumps(badge()))
