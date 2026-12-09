# MSI Thermal Driver

## Description

Intel laptops forget their package power limits (PL1, PL2) on every reboot
and often on resume, and MSI laptops keep their fans in a mode that lets the
CPU sit at its thermal limit under sustained load. This role installs the
[`msi-thermal`](../../README.md) tool, two systemd units and a GNOME Quick
Settings tile that switches the MSI Cooler Boost between On, Off and Auto.

## Overview

- `msi-thermal-limits.service`: PL1 and PL2 on every RAPL `package-0` zone.
- `msi-thermal-guard.service`: Cooler Boost by the mode in
  `/run/msi-thermal/mode`; starts only where the `msi-ec` kernel module
  exposes `/sys/devices/platform/msi-ec/cooler_boost`.
- GNOME extension `msi-thermal@veen.world`, installed system-wide; each user
  enables it with `gnome-extensions enable msi-thermal@veen.world`.

## Configuration

Every value lives in `meta/services.yml`, service `msi-thermal`; the role
renders that section into `/etc/msi-thermal.yml`, and the tool refuses to
start when a key is missing:

| Key | Meaning |
| --- | --- |
| `pl1_watt` | long-term package power limit |
| `pl2_watt` | short-term package power limit |
| `boost_on_c` | package temperature that switches Cooler Boost on in auto |
| `boost_off_c` | package temperature that switches it off in auto |
| `throttle_on_pct` | throttled share of the window that switches it on in auto |
| `window_s` | length of the throttle window in seconds |
| `interval_s` | seconds between two guard checks |

## Credits

Developed by Kevin Veen-Birkenbach, <https://www.veen.world>. All rights
reserved, see the repository's [LICENSE](../../LICENSE); deploying this role
needs the copyright holder's written permission.
