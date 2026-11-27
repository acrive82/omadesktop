"""Capture and restore Hyprland workspaces."""
import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid


class LayoutError(Exception):
    def __init__(self, message, *arguments):
        super().__init__(message, *arguments)
        self.message = message
        self.arguments = arguments

    def __str__(self):
        return re.sub(r"%([12])", lambda match: self.arguments[int(match[1]) - 1], self.message)

    def diagnostic(self):
        return {"message": self.message, "arguments": self.arguments}


def split_tree(boxes, bounds):
    """Recover the binary Dwindle cuts from the visible tile rectangles."""
    if not boxes:
        return None
    if len(boxes) == 1:
        return next(iter(boxes))
    for axis in (0, 1):
        ordered = sorted(boxes, key=lambda key: boxes[key][axis])
        edge = bounds[axis]
        span = bounds[axis + 2] - edge
        if span <= 0:
            continue
        for index in range(1, len(ordered)):
            first, second = ordered[:index], ordered[index:]
            end = max(boxes[key][axis] + boxes[key][axis + 2] for key in first)
            start = boxes[second[0]][axis]
            if end > start:
                continue
            cut = (end + start) / 2
            ratio = 2 * (cut - edge) / span
            if not 0.09 <= ratio <= 1.91:
                continue
            left, right = list(bounds), list(bounds)
            left[axis + 2] = right[axis] = cut
            try:
                return {
                    "axis": axis, "ratio": max(0.1, min(1.9, ratio)),
                    "first": split_tree({key: boxes[key] for key in first}, left),
                    "second": split_tree({key: boxes[key] for key in second}, right),
                }
            except LayoutError:
                continue
    raise LayoutError("The tiled windows do not form a supported Dwindle layout.")


def command(argv, timeout=5):
    result = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        if detail:
            raise LayoutError("%1 reported an error. %2", argv[0], detail)
        raise LayoutError("Command failed.")
    return result.stdout.strip()


def hypr(query, *args):
    try:
        return json.loads(command(["hyprctl", "-j", query, *args]))
    except json.JSONDecodeError as error:
        raise LayoutError("Could not read the Hyprland session.") from error


def dispatch(expression):
    result = command(["hyprctl", "dispatch", expression])
    if result != "ok":
        raise LayoutError("%1 reported an error. %2", "Hyprland", result)


def selector(window):
    address = window["address"]
    if not re.fullmatch(r"0x[0-9a-fA-F]+", address):
        raise LayoutError("Invalid Hyprland window address.")
    return json.dumps("address:" + address)


def focus(window):
    dispatch(f"hl.dsp.focus({{window={selector(window)}}})")


def clients(workspace):
    return [view for view in hypr("clients")
            if view["workspace"]["id"] == workspace and view["mapped"]]


def window_geometry(views):
    return sorted((view["address"], view["at"], view["size"]) for view in views)


def workspace_monitor(workspace):
    return next((monitor for monitor in hypr("monitors") if monitor["id"] == workspace["monitorID"]), None)


def monitor_box(monitor):
    width, height = monitor["width"] / monitor["scale"], monitor["height"] / monitor["scale"]
    if monitor["transform"] % 2:
        width, height = height, width
    return monitor["x"], monitor["y"], width, height


def tiled_bounds(tiles):
    border = hypr("getoption", "general:border_size")["int"]
    return (min(box[0] for box in tiles.values()) - border,
            min(box[1] for box in tiles.values()) - border,
            max(box[0] + box[2] for box in tiles.values()) + border,
            max(box[1] + box[3] for box in tiles.values()) + border)


def app_description(view, monitor):
    pid = view["pid"]
    name = view["initialClass"] or view["class"]
    try:
        proc = Path("/proc") / str(int(pid))
        argv = [os.fsdecode(arg) for arg in (proc / "cmdline").read_bytes().rstrip(b"\0").split(b"\0")]
        cwd = os.readlink(proc / "cwd")
    except OSError as error:
        raise LayoutError("Could not read the launch command for %1.", name) from error
    executable = argv[0]
    if not os.path.isabs(executable) and "/" in executable:
        executable = str(Path(cwd) / executable)
    executable = shutil.which(executable)
    if not name or not executable:
        raise LayoutError("Could not find an executable for %1.", name)
    argv[0] = os.path.abspath(executable)
    # These browsers hand a launch back to the running instance. Request a
    # window explicitly so restoring leaves the source workspace intact.
    if name.lower() in {"chromium", "google-chrome", "google-chrome-stable", "firefox",
                         "brave-browser", "brave-browser-beta", "vivaldi-stable", "zen"}:
        flag = "-new-window" if name.lower() in {"firefox", "zen"} else "--new-window"
        if flag not in argv[1:]:
            argv.insert(1, flag)
            if flag == "-new-window":
                argv.insert(2, "about:blank")
    x, y, width, height = monitor_box(monitor)
    return {
        "class": name, "argv": argv, "cwd": cwd, "floating": bool(view["floating"]),
        "rect": [(view["at"][0] - x) / width, (view["at"][1] - y) / height,
                 view["size"][0] / width, view["size"][1] / height],
    }


def root_path():
    data_dir = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local/share")
    return Path(data_dir) / "omadesktop" / "layouts"


@contextmanager
def operation():
    root = root_path()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (root / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise LayoutError("Another layout operation is in progress.") from error
        yield root


def snapshot_summary(path, snapshot):
    return {"id": path.name, "name": snapshot["name"], "apps": len(snapshot["apps"]),
            "preview": str(path / "preview.png")}


def capture(name, expected_desktop=None):
    name = name.strip()
    if not name or len(name) > 80:
        raise LayoutError("Enter a layout name of up to 80 characters.")
    with operation() as root:
        workspace = hypr("activeworkspace")
        if expected_desktop is not None and workspace["id"] != expected_desktop:
            raise LayoutError("The desktop changed while saving. Try again.")
        monitor = workspace_monitor(workspace)
        if workspace["id"] <= 0 or monitor is None or monitor.get("specialWorkspace", {}).get("id", 0):
            raise LayoutError("Open a regular Hyprland desktop first.")
        all_windows = clients(workspace["id"])
        if any(view["initialClass"] == "omadesktop" for view in all_windows):
            raise LayoutError("Omadesktop is still visible on this desktop.")
        windows = [view for view in all_windows if not view.get("hidden")]
        if not windows:
            raise LayoutError("This desktop has no windows to save.")
        if any(view.get("fullscreen") or view.get("pinned") or view.get("grouped") for view in windows):
            raise LayoutError("Exit fullscreen and unpin or ungroup the windows before saving.")
        tiles = {index: (*view["at"], *view["size"]) for index, view in enumerate(windows)
                 if not view["floating"]}
        if tiles and workspace["tiledLayout"] != "dwindle":
            raise LayoutError("This desktop must use the Dwindle tiling layout.")
        tree = split_tree(tiles, tiled_bounds(tiles)) if tiles else None
        snapshot = {
            "version": 1, "name": name, "saved": time.time(), "tree": tree,
            "apps": [app_description(view, monitor) for view in windows],
        }
        destination = root / uuid.uuid4().hex
        with tempfile.TemporaryDirectory(prefix=".capture-", dir=root) as temporary:
            stage = Path(temporary) / "layout"
            stage.mkdir(mode=0o700)
            command(["grim", "-o", monitor["name"], str(stage / "preview.png")], timeout=10)
            current = clients(workspace["id"])
            if (hypr("activeworkspace")["id"] != workspace["id"]
                    or window_geometry(current) != window_geometry(all_windows)):
                raise LayoutError("The desktop changed while saving. Try again.")
            with (stage / "layout.json").open("x", encoding="utf-8") as metadata:
                json.dump(snapshot, metadata, ensure_ascii=True)
            stage.rename(destination)
        return snapshot_summary(destination, snapshot)


def read_snapshot(path):
    snapshot = json.loads((path / "layout.json").read_text(encoding="utf-8"))
    if snapshot["version"] != 1:
        raise LayoutError("This layout was saved with an unsupported version.")
    return snapshot


def list_layouts():
    entries = [(path, read_snapshot(path)) for path in sorted(root_path().glob("[0-9a-f]*"))
               if re.fullmatch(r"[0-9a-f]{32}", path.name) and (path / "layout.json").is_file()]
    entries.sort(key=lambda entry: entry[1]["saved"], reverse=True)
    return [snapshot_summary(path, snapshot) for path, snapshot in entries]


def require_active(destination):
    workspace = hypr("activeworkspace")
    if workspace["id"] != destination:
        raise LayoutError("The active desktop changed during restore.")
    return workspace


def launch(app, destination, known, sibling=None, axis=None):
    require_active(destination)
    if {view["address"] for view in clients(destination)} != known:
        raise LayoutError("The destination desktop changed during restore.")
    if sibling:
        focus(sibling)
        dispatch(f'hl.dsp.layout("preselect {"r" if axis == 0 else "d"}")')
    try:
        env = os.environ.copy()
        # A launcher token belongs to Omadesktop's original workspace.
        for token in ("HL_INITIAL_WORKSPACE_TOKEN", "XDG_ACTIVATION_TOKEN", "DESKTOP_STARTUP_ID"):
            env.pop(token, None)
        process = subprocess.Popen(app["argv"], cwd=app["cwd"], env=env, start_new_session=True,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            require_active(destination)
            added = [view for view in clients(destination) if view["address"] not in known]
            if added:
                if len(added) != 1 or (added[0]["initialClass"] or added[0]["class"]) != app["class"]:
                    raise LayoutError("An unexpected window opened while waiting for %1.", app["class"])
                view = added[0]
                known.add(view["address"])
                return view
            if process.poll() not in (None, 0):
                break
            time.sleep(0.15)
        raise LayoutError("%1 did not open a new window on this desktop.", app["class"])
    finally:
        if sibling:
            dispatch('hl.dsp.layout("preselect reset")')


def first_tile(tree):
    while isinstance(tree, dict):
        tree = tree["first"]
    return tree


def restore_tiles(tree, apps, destination, known, representative):
    if isinstance(tree, int):
        return
    secondary = launch(apps[first_tile(tree["second"])], destination, known, representative, tree["axis"])
    if secondary["floating"]:
        raise LayoutError("%1 opened as a floating window.", secondary["initialClass"])
    focus(representative)
    dispatch(f'hl.dsp.layout("splitratio {tree["ratio"]:.8f} exact")')
    restore_tiles(tree["first"], apps, destination, known, representative)
    restore_tiles(tree["second"], apps, destination, known, secondary)


def restore_floating(app, destination, known, monitor):
    view = launch(app, destination, known)
    match = selector(view)
    if not view["floating"]:
        dispatch(f'hl.dsp.window.float({{window={match}, action="on"}})')
    origin_x, origin_y, width, height = monitor_box(monitor)
    x, y, w, h = (round(value * size) for value, size in zip(app["rect"], (width, height, width, height)))
    dispatch(f"hl.dsp.window.resize({{window={match}, x={w}, y={h}, relative=false}})")
    dispatch(f"hl.dsp.window.move({{window={match}, x={origin_x + x}, y={origin_y + y}, relative=false}})")


@contextmanager
def restore_workspace(destination):
    source = hypr("activeworkspace")["id"]
    dispatch(f"hl.dsp.focus({{workspace={destination}}})")
    try:
        yield require_active(destination)
    except Exception:
        # Bring the app's error back into view when the user has not switched
        # to another workspace in the meantime.
        try:
            if source > 0 and source != destination and hypr("activeworkspace")["id"] == destination:
                dispatch(f"hl.dsp.focus({{workspace={source}}})")
        except (LayoutError, OSError, subprocess.SubprocessError):
            pass
        raise


def apply(identifier, destination):
    if not re.fullmatch(r"[0-9a-f]{32}", identifier) or not 1 <= destination <= 9999:
        raise LayoutError("Choose a valid layout and desktop number.")
    with operation() as root:
        snapshot = read_snapshot(root / identifier)
        apps, tree = snapshot["apps"], snapshot["tree"]
        if clients(destination):
            raise LayoutError("Choose an empty desktop. There are already windows on this one.")
        for app in apps:
            if not Path(app["cwd"]).is_dir() or not shutil.which(app["argv"][0]):
                raise LayoutError("The launch command or working folder for %1 is unavailable.", app["class"])
        with restore_workspace(destination) as workspace:
            monitor = workspace_monitor(workspace)
            if monitor is None or monitor.get("specialWorkspace", {}).get("id", 0):
                raise LayoutError("Close the special workspace before applying the layout.")
            if tree is not None and workspace["tiledLayout"] != "dwindle":
                raise LayoutError("The destination desktop must use the Dwindle tiling layout.")
            if isinstance(tree, dict) and not hypr("getoption", "dwindle:use_active_for_splits")["bool"]:
                raise LayoutError("Enable Dwindle’s use_active_for_splits to restore this layout.")
            if isinstance(tree, dict) and not hypr("getoption", "dwindle:preserve_split")["bool"]:
                raise LayoutError("Enable Dwindle’s preserve_split to restore this layout.")
            known = set()
            if tree is not None:
                first = launch(apps[first_tile(tree)], destination, known)
                if first["floating"]:
                    raise LayoutError("%1 opened as a floating window.", first["initialClass"])
                restore_tiles(tree, apps, destination, known, first)
            for app in apps:
                if app["floating"]:
                    restore_floating(app, destination, known, monitor)
    return {"name": snapshot["name"], "desktop": destination}


def main():
    parser = argparse.ArgumentParser(prog="omadesktop")
    subparsers = parser.add_subparsers(dest="action", required=True)
    for action in ("list", "capture", "apply"):
        entry = subparsers.add_parser(action)
        entry.add_argument("--json", action="store_true", help="Print compact JSON.")
        entry.add_argument("--gui", action="store_true", help=argparse.SUPPRESS)
        if action == "capture":
            entry.add_argument("--desktop", type=int, help="Require this desktop to still be active.")
            entry.add_argument("name")
        if action == "apply":
            entry.add_argument("layout")
            entry.add_argument("desktop", type=int)
    args = parser.parse_args()
    try:
        if args.action == "list":
            result = list_layouts()
        elif args.action == "capture":
            result = capture(args.name, args.desktop)
        else:
            result = apply(args.layout, args.desktop)
    except LayoutError as error:
        print(json.dumps(error.diagnostic()) if args.gui else error, file=sys.stderr)
        return 1
    except (OSError, KeyError, ValueError, TypeError, subprocess.SubprocessError) as error:
        diagnostic = LayoutError("The layout operation failed. %1", str(error))
        print(json.dumps(diagnostic.diagnostic()) if args.gui else error, file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=None if args.json else 2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
