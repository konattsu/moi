"""Exercise setup without touching system configuration or starting keyd."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        files = Path(__file__).resolve().parent / "files"
        self.target = self.root / "installed.conf"
        self.source = self.root / "default.conf"
        self.source.write_bytes((files / "default.conf").read_bytes())
        self.script = self.root / "setup.sh"
        self.script.write_text((files / "setup.sh").read_text().replace(
            "target_config=/etc/keyd/default.conf",
            f"target_config={self.target}",
        ))
        self.state = self.root / "state"
        self.state.write_text("LoadState=loaded\nActiveState=active\nUnitFileState=enabled\n")
        self.log = self.root / "log"
        self.log.touch()
        self.command("sudo", 'exec "$@"')
        self.command("systemctl", '''
if [[ "$1" == show ]]; then
    [[ ! -f "$TEST_ROOT/bus-error" ]] || exit 1
    cat "$TEST_ROOT/state"
else
    echo "systemctl $*" >> "$TEST_ROOT/log"
fi
''')
        self.command("keyd", 'echo "keyd $*" >> "$TEST_ROOT/log"')
        self.env = dict(os.environ, PATH=f"{self.root}:/usr/bin:/bin", TEST_ROOT=str(self.root))

    def command(self, name, body):
        executable = self.root / name
        executable.write_text("#!/bin/bash\nset -euo pipefail\n" + body + "\n")
        executable.chmod(0o755)

    def run_setup(self, action):
        return subprocess.run(
            ["bash", str(self.script), action], env=self.env,
            capture_output=True, text=True,
        ).returncode

    def test_missing_config_needs_setup(self):
        self.assertEqual(self.run_setup("check"), 1)
        self.assertEqual(self.log.read_text(), "")

    def test_matching_active_enabled_skips(self):
        self.target.write_bytes(self.source.read_bytes())
        self.assertEqual(self.run_setup("check"), 0)
        self.assertEqual(self.log.read_text(), "")

    def test_disabled_or_inactive_needs_setup(self):
        self.target.write_bytes(self.source.read_bytes())
        for state in (
            "LoadState=loaded\nActiveState=inactive\nUnitFileState=enabled\n",
            "LoadState=loaded\nActiveState=active\nUnitFileState=disabled\n",
            "LoadState=not-found\nActiveState=inactive\nUnitFileState=\n",
        ):
            with self.subTest(state=state):
                self.state.write_text(state)
                self.assertEqual(self.run_setup("check"), 1)

    def test_bus_error_is_check_error(self):
        self.target.write_bytes(self.source.read_bytes())
        (self.root / "bus-error").touch()
        self.assertEqual(self.run_setup("check"), 2)

    def test_comparison_error_is_not_missing(self):
        self.target.write_bytes(self.source.read_bytes())
        self.command("cmp", "exit 2")
        for action in ("check", "apply"):
            self.assertEqual(self.run_setup(action), 2)
        self.assertEqual(self.log.read_text(), "")

    def test_apply_installs_config_then_enables_and_reloads(self):
        self.assertEqual(self.run_setup("apply"), 0)
        self.assertEqual(self.target.read_bytes(), self.source.read_bytes())
        self.assertEqual(self.log.read_text(), "systemctl enable --now keyd.service\nkeyd reload\n")
        self.assertEqual(self.run_setup("check"), 0)

    def test_service_repair_does_not_reinstall_matching_config(self):
        self.target.write_bytes(self.source.read_bytes())
        self.command("install", "exit 99")
        self.assertEqual(self.run_setup("apply"), 0)


if __name__ == "__main__":
    unittest.main()
