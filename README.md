# msi-thermal

> **This project moved to
> [`i8-role-drv-msi-thermal`](https://github.com/kevinveenbirkenbach/i8-role-drv-msi-thermal).**
> The role `drv-msi-thermal`, its tool and its GNOME extension are developed
> there, and only there the Quick Settings have the tile "Turbo". The code here
> stays as it was at the move and gets no new features.

Keeps an Intel laptop's package power limits and an MSI laptop's Cooler Boost
in line across reboots and resume, with a GNOME Quick Settings tile to switch
the boost between On, Off and Auto:

- `msi-thermal-limits.service` writes PL1 (long term) and PL2 (short term) to
  every Intel RAPL `package-0` zone at boot and after every resume; firmware
  and a reboot otherwise reset them.
- `msi-thermal-guard.service` drives the MSI Cooler Boost from the mode in
  `/run/msi-thermal/mode`. In `auto` it switches on when the CPU package
  reaches `boost_on_c` or throttles at least `throttle_on_pct` percent of the
  last `window_s` seconds, and off when it falls to `boost_off_c` without that
  throttling. It needs the [msi-ec](https://github.com/MControlSuite/msi-ec)
  kernel module and does not start without it.
- The GNOME extension `msi-thermal@veen.world` adds a "Cooler Boost" tile to
  Quick Settings (On, Off, Auto, with the package temperature) and a top-bar
  icon while the boost runs. Members of the `wheel` group switch the mode
  without a password.

Every value has one source,
[`roles/drv-msi-thermal/meta/services.yml`](roles/drv-msi-thermal/meta/services.yml),
section `msi-thermal`. `make install` and the role render it into
`/etc/msi-thermal.yml`, which the tool reads; it needs PyYAML. On an MSI
Stealth GS66 12UE (i9-12900H) the shipped values took package throttling from
53 % to 0 % under a full build queue.

## Install

```bash
sudo make install
gnome-extensions enable msi-thermal@veen.world
```

`make install` keeps an existing `/etc/msi-thermal.yml`; `sudo make
uninstall` removes everything but it. The Infinito.Nexus driver role
[`drv-msi-thermal`](roles/drv-msi-thermal/) installs the same files and
rewrites the settings on every deploy.

## Usage

```bash
msi-thermal limits --root / --config /etc/msi-thermal.yml
echo off > /run/msi-thermal/mode
cat /run/msi-thermal/state.json
```

## Tests

```bash
make test
```

## License

All rights reserved, see [LICENSE](LICENSE). The code is public to read; any
use needs the copyright holder's written permission. The GNOME Shell
extension is the exception: it is licensed under GPL-2.0-or-later, see
[its LICENSE](roles/drv-msi-thermal/files/gnome/msi-thermal@veen.world/LICENSE).

## Author

Kevin Veen-Birkenbach, <https://www.veen.world>
