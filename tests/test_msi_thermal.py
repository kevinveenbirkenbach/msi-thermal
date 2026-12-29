from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "roles" / "drv-msi-thermal" / "files" / "msi_thermal.py"
SERVICES = REPO / "roles" / "drv-msi-thermal" / "meta" / "services.yml"
LOADER = SourceFileLoader("msi_thermal", str(SCRIPT))
TOOL = module_from_spec(spec_from_loader("msi_thermal", LOADER))
LOADER.exec_module(TOOL)
TUNING = {"boost_on_c": 90, "boost_off_c": 80, "throttle_on_pct": 10}


def run_tool(*args):
    return subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True, check=False)


class TestDecide(unittest.TestCase):
    def test_the_decision_table(self):
        table = [
            ("on", 50, 0, False, True),
            ("off", 99, 80, True, False),
            ("auto", 90, 0, False, True),
            ("auto", 85, 0, False, False),
            ("auto", 85, 0, True, True),
            ("auto", 80, 0, True, False),
            ("auto", 70, 10, False, True),
            ("auto", 80, 12, True, True),
        ]
        self.assertEqual([TOOL.decide(mode, celsius, throttle, boosted, TUNING) for mode, celsius, throttle, boosted, _ in table], [row[-1] for row in table])

    def test_an_unknown_or_missing_mode_reads_as_auto(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "mode"
            self.assertEqual(TOOL.read_mode(path), "auto")
            path.write_text("turbo\n")
            self.assertEqual(TOOL.read_mode(path), "auto")
            path.write_text("off\n")
            self.assertEqual(TOOL.read_mode(path), "off")


class TestSettings(unittest.TestCase):
    def test_config_renders_the_services_yml_values_and_only_them(self):
        done = run_tool("config", "--services", str(SERVICES))
        service = yaml.safe_load(SERVICES.read_text())[TOOL.SERVICE]
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(yaml.safe_load(done.stdout), {key: service[key] for key in TOOL.KEYS})

    def test_negative_control_a_missing_key_or_crossed_limits_stop_with_exit_2(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "settings.yml"
            base = {key: yaml.safe_load(SERVICES.read_text())[TOOL.SERVICE][key] for key in TOOL.KEYS}
            for broken, message in (
                ({**base, "window_s": None}, "window_s"),
                ({**base, "pl1_watt": 90, "pl2_watt": 80}, "pl1_watt must be above 0 and at most pl2_watt"),
                ({**base, "boost_off_c": 95}, "boost_off_c must be below boost_on_c"),
            ):
                with self.subTest(message=message):
                    path.write_text(yaml.safe_dump(broken))
                    done = run_tool("limits", "--root", scratch, "--config", str(path))
                    self.assertEqual(done.returncode, 2)
                    self.assertIn(message, done.stderr)

    def test_negative_control_a_missing_file_or_service_section_stops_with_exit_2(self):
        with tempfile.TemporaryDirectory() as scratch:
            other = Path(scratch) / "services.yml"
            other.write_text(yaml.safe_dump({"other": {"pl1_watt": 45}}))
            for args, message in (
                (("limits", "--root", scratch, "--config", str(Path(scratch) / "absent.yml")), "No such file"),
                (("config", "--services", str(other)), "not a YAML mapping"),
            ):
                with self.subTest(message=message):
                    done = run_tool(*args)
                    self.assertEqual(done.returncode, 2)
                    self.assertIn(message, done.stderr)


class TestTool(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config = self.root / "msi-thermal.yml"
        self.config.write_text(run_tool("config", "--services", str(SERVICES)).stdout)
        self.zones()
        self.sensors()
        self.switch = self.root / TOOL.BOOST
        self.switch.parent.mkdir(parents=True)
        self.switch.write_text("off\n")
        self.mode = self.root / TOOL.MODE
        self.mode.parent.mkdir(parents=True)

    def zones(self):
        for zone in TOOL.ZONES:
            folder = self.root / zone
            folder.mkdir(parents=True)
            (folder / "name").write_text("package-0\n")
            for index in (0, 1):
                (folder / TOOL.LIMIT.format(index)).write_text("200000000\n")

    def sensors(self):
        for number, kind in enumerate(("acpitz", TOOL.SENSOR)):
            folder = self.root / "sys/class/thermal" / f"thermal_zone{number}"
            folder.mkdir(parents=True)
            (folder / "type").write_text(f"{kind}\n")
            (folder / "temp").write_text("50000\n")

    def tool(self, command, *args):
        return run_tool(command, "--root", str(self.root), "--config", str(self.config), *args)

    def heat(self, celsius):
        (self.root / "sys/class/thermal/thermal_zone1/temp").write_text(f"{celsius * 1000}\n")

    def test_limits_from_the_settings_reach_both_package_zones(self):
        done = self.tool("limits")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(
            {(self.root / zone / TOOL.LIMIT.format(index)).read_text() for zone in TOOL.ZONES for index in (0, 1)},
            {"45000000\n", "80000000\n"},
        )

    def test_the_guard_follows_auto_and_the_mode_file_and_reports_its_state(self):
        seen = []
        for mode, celsius in (("auto", 85), ("auto", 90), ("auto", 85), ("auto", 80), ("on", 50), ("off", 95)):
            self.mode.write_text(f"{mode}\n")
            self.heat(celsius)
            self.assertEqual(self.tool("guard", "--once").returncode, 0)
            seen.append(self.switch.read_text().strip())
        self.assertEqual(seen, ["off", "on", "on", "off", "on", "off"])
        self.assertEqual(json.loads((self.root / TOOL.STATE).read_text()), {"mode": "off", "boost": False, "celsius": 95.0, "throttle": 0.0})

    def test_a_link_in_the_runtime_folder_never_redirects_the_state_write(self):
        victim = self.root / "victim"
        victim.write_text("keep\n")
        (self.mode.parent / ".state.json.tmp").symlink_to(victim)
        self.assertEqual(self.tool("guard", "--once").returncode, 0)
        self.assertEqual(victim.read_text(), "keep\n")

    def test_negative_control_the_guard_fails_loud_without_msi_ec(self):
        self.switch.unlink()
        done = self.tool("guard", "--once")
        self.assertEqual(done.returncode, 1)
        self.assertIn("load the msi-ec module", done.stderr)


@unittest.skipUnless(shutil.which("make") and shutil.which("install"), "make or install missing")
class TestMakeInstall(unittest.TestCase):
    def test_install_into_a_staging_root_places_every_file_with_the_services_yml_settings(self):
        with tempfile.TemporaryDirectory() as stage:
            done = subprocess.run(["make", "-s", "install", f"DESTDIR={stage}"], cwd=REPO, capture_output=True, text=True, check=False)
            self.assertEqual(done.returncode, 0, done.stderr)
            placed = sorted(str(path.relative_to(stage)) for path in Path(stage).rglob("*") if path.is_file())
            settings = yaml.safe_load((Path(stage) / "etc/msi-thermal.yml").read_text())
        self.assertEqual(placed, [
            "etc/msi-thermal.yml",
            "etc/systemd/system/msi-thermal-guard.service",
            "etc/systemd/system/msi-thermal-limits.service",
            "usr/lib/tmpfiles.d/msi-thermal.conf",
            "usr/local/bin/msi-thermal",
            "usr/share/gnome-shell/extensions/msi-thermal@veen.world/LICENSE",
            "usr/share/gnome-shell/extensions/msi-thermal@veen.world/extension.js",
            "usr/share/gnome-shell/extensions/msi-thermal@veen.world/metadata.json",
        ])
        self.assertEqual(settings, {key: yaml.safe_load(SERVICES.read_text())[TOOL.SERVICE][key] for key in TOOL.KEYS})


if __name__ == "__main__":
    unittest.main()
