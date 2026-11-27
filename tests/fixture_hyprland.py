"""A disposable Hyprland command boundary for the capture/restore test."""
import json
import os
from pathlib import Path
import re
import sys
import time


state = Path(os.environ["OMADESKTOP_TEST_STATE"])
active_file = state / "active"
log_file = state / "dispatches"
command = Path(sys.argv[0]).name
args = sys.argv[1:]
active = int(active_file.read_text())

if command == "grim":
    if (state / "disable-grim").exists():
        sys.exit("screenshot failed")
    Path(args[-1]).write_bytes((state / "sample.png").read_bytes())
elif command == "hyprctl":
    if args[0] == "dispatch":
        expression = args[1]
        with log_file.open("a") as log:
            print(expression, file=log)
        match = re.fullmatch(r"hl.dsp.focus\(\{workspace=(\d+)\}\)", expression)
        if match:
            active_file.write_text(match[1])
        print("ok")
    elif args[1] == "activeworkspace":
        print(json.dumps({"id": active, "monitorID": 0, "tiledLayout": "dwindle"}))
    elif args[1] == "monitors":
        print(json.dumps([{"id": 0, "name": "TEST-1", "x": 0, "y": 0, "width": 1000,
                           "height": 600, "scale": 1, "transform": 0}]))
    elif args[1] == "clients":
        windows = []
        for window in state.glob("window-*.json"):
            windows.append(json.loads(window.read_text()))
        print(json.dumps(windows))
    elif args[1] == "getoption":
        print(json.dumps({"int": 2, "bool": True}))
    else:
        sys.exit(f"Unexpected call: {args}")
else:
    # The test relaunches this exact process using the recorded argv and cwd.
    if any(name in os.environ for name in ("HL_INITIAL_WORKSPACE_TOKEN", "XDG_ACTIVATION_TOKEN", "DESKTOP_STARTUP_ID")):
        sys.exit("Inherited a stale desktop activation token")
    name, x, y, width, height, *flags = args
    view = {"address": hex(os.getpid()), "pid": os.getpid(), "mapped": True,
            "initialClass": name, "class": name, "workspace": {"id": active},
            "floating": "floating" in flags, "at": [int(x), int(y)],
            "size": [int(width), int(height)]}
    pending = state / f"pending-{os.getpid()}"
    pending.write_text(json.dumps(view))
    pending.rename(state / f"window-{os.getpid()}.json")
    time.sleep(25)
