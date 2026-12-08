# MSI Thermal Driver

## Description

Intel laptops forget their package power limits (PL1, PL2) on every reboot
and often on resume, and MSI laptops keep their fans in a mode that lets the
CPU sit at its thermal limit under sustained load. This role installs the
[`msi-thermal`](../../README.md) tool and two systemd units that set the
limits at boot and after every resume and switch the MSI Cooler Boost by
temperature.

## Overview

- `msi-thermal-limits.service`: PL1 and PL2 on every RAPL `package-0` zone.
- `msi-thermal-guard.service`: Cooler Boost on at `boost_on_c`, off at
  `boost_off_c`; starts only where the `msi-ec` kernel module exposes
  `/sys/devices/platform/msi-ec/cooler_boost`.

## Configuration

`meta/services.yml`, service `msi-thermal`:

| Key | Default | Meaning |
| --- | --- | --- |
| `pl1_watt` | 45 | long-term package power limit |
| `pl2_watt` | 80 | short-term package power limit |
| `boost_on_c` | 90 | package temperature that switches Cooler Boost on |
| `boost_off_c` | 80 | package temperature that switches it off |

## Credits

Developed by Kevin Veen-Birkenbach, <https://www.veen.world>. All rights
reserved, see the repository's [LICENSE](../../LICENSE); deploying this role
needs the copyright holder's written permission.
