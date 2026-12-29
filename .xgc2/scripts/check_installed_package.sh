#!/usr/bin/env bash
set -euo pipefail
dpkg -s xgc-fs150 xgc-fs150-process-definitions xgc-fs150-mavlink-router >/dev/null
for package in xgc-fs150 xgc-fs150-mavlink-router xgc-fs150-process-definitions; do
  notice="/usr/share/doc/$package/copyright"
  test -s "$notice" && test ! -L "$notice"
  case "$package" in
    xgc-fs150) expected=0c2ce51d67bcdcffba22f0028458e9b0952dcf159f0aa1bca82c9aa4c63f4530 ;;
    xgc-fs150-mavlink-router) expected=16211d5f14c537952983b28e6e4d324b909ecc24991fb98de1de8742242e07ce ;;
    xgc-fs150-process-definitions) expected=6bc5058db9fce67ac1dd09a4470cfaebcba075b4973f93aa5fbbeb69ac836f6d ;;
  esac
  printf '%s  %s\n' "$expected" "$notice" | sha256sum --check --status
done
definition=/usr/share/xgc2/process-definitions/mavros-px4-physical.json
test -s "$definition"
test "$(dpkg-query -S "$definition")" = "xgc-fs150-process-definitions: $definition"
test -f /etc/xgc2/fs150-mavlink-router/router.conf
test -f /etc/xgc2/fs150/onboard.env
test -x /usr/lib/xgc2/fs150/autostart/management-identity
test -x /usr/lib/xgc2/fs150/autostart/wait-device
test -x /usr/lib/xgc2/fs150/autostart/start-communication
test -f /lib/systemd/system/xgc2-fs150-mavlink-router.service
grep -q '^Device = /dev/ttyS7$' /etc/xgc2/fs150-mavlink-router/router.conf
grep -q '^Baud = 921600$' /etc/xgc2/fs150-mavlink-router/router.conf
for package in xgc-fs150 xgc-fs150-process-definitions xgc-fs150-mavlink-router; do
  copyright="/usr/share/doc/$package/copyright"
  test -s "$copyright"
  grep -Fxq 'SPDX-License-Identifier: LicenseRef-XGC-NonCommercial-1.0' "$copyright"
done
grep -q 'catkin/cmake/toplevel.cmake' /usr/share/doc/xgc-fs150/copyright
if grep -q 'catkin/cmake/toplevel.cmake' /usr/share/doc/xgc-fs150-mavlink-router/copyright; then exit 1; fi
if grep -q 'catkin/cmake/toplevel.cmake' /usr/share/doc/xgc-fs150-process-definitions/copyright; then exit 1; fi
if dpkg -L xgc-fs150-mavlink-router | grep -E 'mavros|mocap|media-edge|/opt/xgc2/robots'; then
  echo 'Router package must contain only router runtime files' >&2
  exit 1
fi
if grep -Eq 'MAV_SYS_ID|MOCAP_RIGID_BODY|VRPN_' /etc/xgc2/fs150/onboard.env; then exit 1; fi
if systemctl is-enabled xgc2-fs150-mavlink-router.service >/dev/null 2>&1; then exit 1; fi
echo 'Installed FS150 split package check passed'
