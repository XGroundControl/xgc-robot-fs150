# FS150 onboard software

These Focal packages support the FS150 companion computer and ROS Noetic.

| Package | Contents |
| --- | --- |
| `xgc-fs150-process-definitions` | The station process definition for physical PX4 links. Definition 2.0.0 requires `fcuUrl` from the bound aircraft and `rosMasterUri`. |
| `xgc-fs150` | Onboard resources in `/opt/xgc2/robots/fs150`, the matching process definition package and the MAVROS and Media Edge units. |
| `xgc-fs150-mavlink-router` | Router configuration, UART checks and the router unit. Requires `xgc-mavlink-router`. |

Installation and upgrade leave service activation to the operator.
The router uses `/dev/ttyS7` at 921600 baud. Keep this rate on both ends.
Local MAVROS uses unfiltered UDP on loopback port 14561. Ground clients use
filtered UDP port 14560 or TCP port 5760. The router handles forwarding.
MAVROS checks the controller heartbeat and system ID before startup.

## Diagnostic MAVROS

The optional diagnostic launcher uses `iproute2` to check the active
management address. On a host with multiple addresses, set
`FS150_MANAGEMENT_IP` to the assigned IPv4 address in the local service
environment. FS150 uses host numbers 11 through 254 on a /24. The system
ID equals the host number minus ten. An explicit `MAV_SYS_ID` must agree.
The launcher stops before MAVROS starts if the address is missing or
ambiguous or if the heartbeat, parameter and expected identity disagree.

## Build

Run `.xgc2/scripts/build_deb_in_docker.sh --output-dir "$PWD/debs"`
from a clean checkout with an empty output directory. The install check
requires the signed Focal package repository. For offline packaging with
Python 3, PyYAML and dpkg installed, run
`.xgc2/scripts/package_deb.sh --output-dir "$PWD/debs"` and
`python3 tests/check_package_control.py debs`.

## Documentation

- [Configuration upgrades](docs/configuration-upgrade-validation.md)
- [UART and time synchronization](docs/mavlink_timesync_rtt.md)
- [CPU governor](docs/rk356x_performance_mode.md)
- [Camera](onboard/CAMERA.md)

## License

See [NOTICE](NOTICE) for the exact FS150 installation files covered by the
[noncommercial research and education license](LICENSE). The catkin
workspace entry points retain their [BSD terms](LICENSES/catkin-BSD.txt).
Other materials keep their existing terms.
