#!/usr/bin/env python3
"""Args:
    --config FILE: the YAML settings, the `msi-thermal` service of the role's
        meta/services.yml. Keys: pl1_watt, pl2_watt, boost_on_c, boost_off_c,
        throttle_on_pct, window_s, interval_s.
    --root DIR: the file system root holding sys/ and run/.
    limits: write PL1 and PL2 to every Intel RAPL package-0 zone and read
        them back.
    guard: drive the MSI Cooler Boost from the mode in run/msi-thermal/mode
        ("on", "off" or "auto", "auto" when missing or unknown). In auto it
        switches on at boost_on_c or at throttle_on_pct percent throttling
        over the last window_s seconds, and off at boost_off_c without that
        throttling. Every interval_s seconds it writes {mode, boost, celsius,
        throttle} to run/msi-thermal/state.json; runs until stopped.
    config --services FILE: print the `msi-thermal` service of FILE as the
        YAML settings file.

Returns:
    exit 0 done, 1 a limit did not stick or a sensor or switch is missing,
    2 bad settings.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import deque
from pathlib import Path
from typing import NoReturn

import yaml

SERVICE = "msi-thermal"
KEYS = ("pl1_watt", "pl2_watt", "boost_on_c", "boost_off_c", "throttle_on_pct", "window_s", "interval_s")
ZONES = ("sys/class/powercap/intel-rapl:0", "sys/class/powercap/intel-rapl-mmio:0")
PACKAGE = "package-0"
LIMIT = "constraint_{}_power_limit_uw"
BOOST = "sys/devices/platform/msi-ec/cooler_boost"
SENSOR = "x86_pkg_temp"
THROTTLE = "sys/devices/system/cpu/cpu0/thermal_throttle/package_throttle_total_time_ms"
MODE = "run/msi-thermal/mode"
STATE = "run/msi-thermal/state.json"
MODES = ("on", "off", "auto")
MICRO = 1_000_000
DESCRIPTION = "Keep an Intel laptop's package power limits and an MSI laptop's Cooler Boost in line."


def fail(message: str, code: int) -> NoReturn:
    print(f"msi-thermal: {message}", file=sys.stderr)
    sys.exit(code)


def load(path: Path) -> object:
    try:
        return yaml.safe_load(path.read_text())
    except OSError as error:
        fail(f"{path}: {error.strerror}", 2)


def validate(loaded: object, source: Path) -> dict:
    """Args:
        loaded: the parsed settings mapping.
        source: the file it came from, named in every error.

    Returns:
        its KEYS as numbers; no mapping, a missing key, a non-number, PL1
        above PL2 or boost_off_c not below boost_on_c stops with exit 2.
    """
    if not isinstance(loaded, dict):
        fail(f"{source}: not a YAML mapping", 2)
    missing = [key for key in KEYS if not isinstance(loaded.get(key), (int, float))]
    if missing:
        fail(f"{source}: missing or non-numeric {', '.join(missing)}", 2)
    found = {key: loaded[key] for key in KEYS}
    if not 0 < found["pl1_watt"] <= found["pl2_watt"]:
        fail(f"{source}: pl1_watt must be above 0 and at most pl2_watt", 2)
    if not found["boost_off_c"] < found["boost_on_c"]:
        fail(f"{source}: boost_off_c must be below boost_on_c", 2)
    return found


def zones(root: Path) -> list[Path]:
    """Args:
        root: the file system root.

    Returns:
        the RAPL zones named package-0 that exist under root.
    """
    found = [root / zone for zone in ZONES if (root / zone / "name").is_file()]
    return [zone for zone in found if (zone / "name").read_text().strip() == PACKAGE]


def limits(args: argparse.Namespace) -> None:
    wanted = [args.settings["pl1_watt"], args.settings["pl2_watt"]]
    found = zones(args.root)
    if not found:
        fail("no Intel RAPL package-0 zone", 1)
    for zone in found:
        for index, watt in enumerate(wanted):
            (zone / LIMIT.format(index)).write_text(f"{int(watt * MICRO)}\n")
        read = [int((zone / LIMIT.format(index)).read_text()) / MICRO for index in (0, 1)]
        print(f"{zone.name}: PL1 {read[0]:g} W, PL2 {read[1]:g} W")
        if read != wanted:
            fail(f"{zone.name} kept PL1 {read[0]:g} W, PL2 {read[1]:g} W", 1)


def sensor(root: Path) -> Path:
    for kind in sorted((root / "sys/class/thermal").glob("thermal_zone*/type")):
        if kind.read_text().strip() == SENSOR:
            return kind.parent / "temp"
    fail(f"no {SENSOR} thermal zone", 1)


def decide(mode: str, celsius: float, throttle: float, boosted: bool, tuning: dict) -> bool:
    """Args:
        mode: "on", "off" or "auto".
        celsius: the package temperature.
        throttle: the percent of the window the package spent throttled.
        boosted: whether Cooler Boost is on now.
        tuning: the settings with boost_on_c, boost_off_c and throttle_on_pct.

    Returns:
        whether Cooler Boost should be on; in auto between the switch
        points it stays as it is.
    """
    if mode != "auto":
        return mode == "on"
    if celsius >= tuning["boost_on_c"] or throttle >= tuning["throttle_on_pct"]:
        return True
    if celsius <= tuning["boost_off_c"]:
        return False
    return boosted


def read_mode(path: Path) -> str:
    try:
        mode = path.read_text().strip()
    except OSError:
        return "auto"
    return mode if mode in MODES else "auto"


def write_state(path: Path, state: dict) -> None:
    staged = path.with_name(f".{path.name}.tmp")
    staged.unlink(missing_ok=True)
    with staged.open("x") as handle:
        handle.write(json.dumps(state) + "\n")
        os.fchmod(handle.fileno(), 0o644)
    os.replace(staged, path)


class Throttle:
    def __init__(self, counter: Path, window: float):
        self.counter, self.window, self.samples = counter, window, deque()

    def share(self) -> float:
        """Returns:
            the percent of the last window the package spent throttled,
            0 until two samples exist.
        """
        now = time.monotonic()
        self.samples.append((now, int(self.counter.read_text()) if self.counter.is_file() else 0))
        while now - self.samples[0][0] > self.window and len(self.samples) > 2:
            self.samples.popleft()
        span = (self.samples[-1][0] - self.samples[0][0]) * 1000
        return 100 * (self.samples[-1][1] - self.samples[0][1]) / span if span else 0.0


def guard(args: argparse.Namespace) -> None:
    switch = args.root / BOOST
    if not switch.is_file():
        fail(f"no {switch}: load the msi-ec module", 1)
    temp, throttled = sensor(args.root), Throttle(args.root / THROTTLE, args.settings["window_s"])
    while True:
        throttle, mode = throttled.share(), read_mode(args.root / MODE)
        boosted, celsius = switch.read_text().strip() == "on", int(temp.read_text()) / 1000
        wanted = decide(mode, celsius, throttle, boosted, args.settings)
        if wanted != boosted:
            switch.write_text("on\n" if wanted else "off\n")
            print(f"cooler boost {'on' if wanted else 'off'} ({mode}, {celsius:.0f} C, {throttle:.0f} % throttled)", flush=True)
        write_state(args.root / STATE, {"mode": mode, "boost": wanted, "celsius": celsius, "throttle": round(throttle, 1)})
        if args.once:
            return
        time.sleep(args.settings["interval_s"])


def config(args: argparse.Namespace) -> None:
    services = load(args.services)
    section = services.get(SERVICE) if isinstance(services, dict) else None
    print(yaml.safe_dump(validate(section, args.services), sort_keys=False), end="")


def main() -> None:
    parser = argparse.ArgumentParser(description=DESCRIPTION)
    commands = parser.add_subparsers(dest="command", required=True)
    host = argparse.ArgumentParser(add_help=False)
    host.add_argument("--root", type=Path, required=True)
    host.add_argument("--config", type=Path, required=True)
    commands.add_parser("limits", parents=[host]).set_defaults(run=limits)
    boost = commands.add_parser("guard", parents=[host])
    boost.add_argument("--once", action="store_true", help=argparse.SUPPRESS)
    boost.set_defaults(run=guard)
    render = commands.add_parser("config")
    render.add_argument("--services", type=Path, required=True)
    render.set_defaults(run=config)
    args = parser.parse_args()
    if args.run is not config:
        args.settings = validate(load(args.config), args.config)
    args.run(args)


if __name__ == "__main__":
    main()
