"""Read the notification count without importing or starting a GUI."""

import json
from backend import runtime_directory


def badge():
    path = runtime_directory() / "notifications.json"
    try:
        count = max(0, int(json.loads(path.read_text())["count"]))
    except (OSError, ValueError, KeyError, TypeError):
        count = 0
    return {"text": str(count), "class": "pending" if count else "quiet"}


if __name__ == "__main__":
    print(json.dumps(badge()))
