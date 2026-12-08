# msi-thermal

Keeps an Intel laptop's package power limits and an MSI laptop's Cooler Boost
in line across reboots and resume, as two systemd units:

- `msi-thermal-limits.service` writes PL1 (long term) and PL2 (short term) to
  every Intel RAPL `package-0` zone at boot and after every resume; firmware
  and a reboot otherwise reset them.
- `msi-thermal-guard.service` switches the MSI Cooler Boost on when the CPU
  package reaches the upper temperature and off when it falls to the lower
  one. It needs the [msi-ec](https://github.com/MControlSuite/msi-ec) kernel
  module and does not start without it.

Defaults: PL1 45 W, PL2 80 W, Cooler Boost on at 90 °C, off at 80 °C. On an
MSI Stealth GS66 12UE (i9-12900H) they took package throttling from 53 % to
0 % under a full build queue.

## Usage

```bash
msi-thermal limits --pl1 45 --pl2 80
msi-thermal guard --on 90 --off 80
```

## Deploy

The Infinito.Nexus driver role [`drv-msi-thermal`](roles/drv-msi-thermal/)
installs the tool and both units; its values live in
`roles/drv-msi-thermal/meta/services.yml` under `msi-thermal`. Without
Infinito.Nexus, `sudo make install` installs the tool alone.

## Tests

```bash
make test
```

## License

All rights reserved, see [LICENSE](LICENSE). The code is public to read; any
use needs the copyright holder's written permission.

## Author

Kevin Veen-Birkenbach, <https://www.veen.world>
