from base64 import b64decode
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
PNG = b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jB1cAAAAASUVORK5CYII=")


class WorkspaceTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.addCleanup(self.stop_windows)
        self.env = dict(os.environ, OMADESKTOP_TEST_STATE=directory.name,
                        XDG_DATA_HOME=str(self.directory / "data"),
                        PATH=f"{directory.name}:{os.environ['PATH']}")
        for token in ("HL_INITIAL_WORKSPACE_TOKEN", "XDG_ACTIVATION_TOKEN", "DESKTOP_STARTUP_ID"):
            self.env.pop(token, None)
        self.worker = os.environ.get("OMADESKTOP_BIN")
        fixture = ROOT / "tests/fixture_hyprland.py"
        for name in ("grim", "hyprctl"):
            path = self.directory / name
            path.write_text(f"#!{sys.executable}\n" + fixture.read_text())
            path.chmod(0o755)
        (self.directory / "sample.png").write_bytes(PNG)
        (self.directory / "active").write_text("3")
        self.open_window("editor", "12", "12", "476", "576")
        self.open_window("terminal", "512", "12", "476", "576")
        self.open_window("meter", "80", "100", "250", "150", "floating")

    def open_window(self, *args):
        process = subprocess.Popen([sys.executable, str(ROOT / "tests/fixture_hyprland.py"), *args],
                                   env=self.env, cwd=self.directory)
        self.addCleanup(process.wait, timeout=26)
        self.addCleanup(process.terminate)
        for _ in range(100):
            if (self.directory / f"window-{process.pid}.json").exists():
                return
            time.sleep(0.01)
        self.fail("Fixture window did not start")

    def stop_windows(self):
        for file in self.directory.glob("window-*.json"):
            pid = json.loads(file.read_text())["pid"]
            # Never signal a PID that is no longer running our test fixture.
            proc = Path("/proc") / str(pid) / "cmdline"
            try:
                if b"fixture_hyprland.py" in proc.read_bytes():
                    os.kill(pid, 15)
            except (FileNotFoundError, ProcessLookupError):
                pass

    def run_worker(self, *args, success=True):
        entry = [self.worker] if self.worker else [sys.executable, str(ROOT / "src/layouts.py")]
        result = subprocess.run([*entry, *args], env=self.env, capture_output=True, text=True, timeout=20)
        if not success:
            self.assertEqual(result.returncode, 1, result.stderr)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_capture_and_apply_preserves_source_and_uses_destination(self):
        saved = self.run_worker("capture", "--json", "--", "- Lavoro")
        self.assertEqual(saved["apps"], 3)
        self.assertEqual(Path(saved["preview"]).read_bytes(), PNG)
        self.assertEqual(self.run_worker("list", "--json"), [saved])
        self.env.update(HL_INITIAL_WORKSPACE_TOKEN="source", XDG_ACTIVATION_TOKEN="source",
                        DESKTOP_STARTUP_ID="source")
        self.assertEqual(self.run_worker("apply", "--json", saved["id"], "9"),
                         {"name": "- Lavoro", "desktop": 9})
        by_workspace = {}
        for path in self.directory.glob("window-*.json"):
            window = json.loads(path.read_text())
            by_workspace.setdefault(window["workspace"]["id"], []).append(window["class"])
        self.assertEqual({key: sorted(classes) for key, classes in by_workspace.items()},
                         {3: ["editor", "meter", "terminal"], 9: ["editor", "meter", "terminal"]})
        dispatches = (self.directory / "dispatches").read_text()
        self.assertIn('hl.dsp.layout("preselect r")', dispatches)
        self.assertIn('hl.dsp.layout("splitratio 1.00000000 exact")', dispatches)
        self.assertIn('hl.dsp.window.move({window=', dispatches)

    def test_occupied_destination_is_never_changed(self):
        saved = self.run_worker("capture", "Lavoro")
        self.assertIn("empty desktop", self.run_worker("apply", saved["id"], "3", success=False))
        self.assertFalse((self.directory / "dispatches").exists())

    def test_failed_screenshot_does_not_publish_layout(self):
        (self.directory / "disable-grim").touch()
        self.assertIn("screenshot failed", self.run_worker("capture", "Lavoro", success=False))
        self.assertEqual(self.run_worker("list", "--json"), [])

    def test_switch_before_capture_does_not_save_wrong_desktop(self):
        self.assertIn("changed while saving", self.run_worker("capture", "--desktop", "2",
                                                              "Lavoro", success=False))
        self.assertEqual(self.run_worker("list", "--json"), [])

    def test_gui_error_preserves_template_and_arguments(self):
        (self.directory / "disable-grim").touch()
        error = self.run_worker("capture", "--gui", "Writing", success=False)
        self.assertEqual(json.loads(error), {
            "message": "%1 reported an error. %2",
            "arguments": ["grim", "screenshot failed"],
        })


if __name__ == "__main__":
    unittest.main()
