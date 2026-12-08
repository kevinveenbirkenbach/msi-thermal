"""Exercise msi-thermal against a fake sys tree: limits on both RAPL zones, the Cooler Boost hysteresis."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "roles" / "drv-msi-thermal" / "files" / "msi-thermal"
LOADER = SourceFileLoader("msi_thermal", str(SCRIPT))
TOOL = module_from_spec(spec_from_loader("msi_thermal", LOADER))
LOADER.exec_module(TOOL)


class TestMsiThermal(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for zone in TOOL.ZONES:
            folder = self.root / zone
            folder.mkdir(parents=True)
            (folder / "name").write_text("package-0\n")
            for index in (0, 1):
                (folder / TOOL.LIMIT.format(index)).write_text("200000000\n")
        sensors = self.root / "sys/class/thermal"
        for number, kind in enumerate(("acpitz", TOOL.SENSOR)):
            (sensors / f"thermal_zone{number}").mkdir(parents=True)
            (sensors / f"thermal_zone{number}" / "type").write_text(f"{kind}\n")
            (sensors / f"thermal_zone{number}" / "temp").write_text("50000\n")
        self.switch = self.root / TOOL.BOOST
        self.switch.parent.mkdir(parents=True)
        self.switch.write_text("off\n")

    def run_tool(self, *args):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), "--root", str(self.root), *args], capture_output=True, text=True, check=False)

    def heat(self, celsius):
        (self.root / "sys/class/thermal/thermal_zone1/temp").write_text(f"{celsius * 1000}\n")

    def test_limits_reach_both_package_zones(self):
        done = self.run_tool("limits", "--pl1", "45", "--pl2", "80")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(
            {(self.root / zone / TOOL.LIMIT.format(index)).read_text() for zone in TOOL.ZONES for index in (0, 1)},
            {"45000000\n", "80000000\n"},
        )
        self.assertEqual(done.stdout.splitlines(), ["intel-rapl:0: PL1 45 W, PL2 80 W", "intel-rapl-mmio:0: PL1 45 W, PL2 80 W"])

    def test_negative_control_a_pl1_above_pl2_writes_nothing(self):
        done = self.run_tool("limits", "--pl1", "90", "--pl2", "80")
        self.assertEqual(done.returncode, 2)
        self.assertEqual((self.root / TOOL.ZONES[0] / TOOL.LIMIT.format(0)).read_text(), "200000000\n")

    def test_a_zone_that_is_no_package_is_left_alone(self):
        (self.root / TOOL.ZONES[1] / "name").write_text("psys\n")
        self.run_tool("limits", "--pl1", "45", "--pl2", "80")
        self.assertEqual((self.root / TOOL.ZONES[1] / TOOL.LIMIT.format(0)).read_text(), "200000000\n")

    def test_the_guard_switches_on_at_on_holds_between_and_off_at_off(self):
        seen = []
        for celsius in (85, 90, 85, 80, 85):
            self.heat(celsius)
            self.assertEqual(self.run_tool("guard", "--on", "90", "--off", "80", "--once").returncode, 0)
            seen.append(self.switch.read_text().strip())
        self.assertEqual(seen, ["off", "on", "on", "off", "off"])

    def test_negative_control_the_guard_fails_loud_without_msi_ec(self):
        self.switch.unlink()
        done = self.run_tool("guard", "--on", "90", "--off", "80", "--once")
        self.assertEqual(done.returncode, 1)
        self.assertIn("load the msi-ec module", done.stderr)


if __name__ == "__main__":
    unittest.main()
