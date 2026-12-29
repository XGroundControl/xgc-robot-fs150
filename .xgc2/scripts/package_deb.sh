#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

OUTPUT_DIR=""
PROFILE_PACKAGE="xgc-fs150"
ROUTER_PACKAGE="xgc-fs150-mavlink-router"
PROCESS_DEF_PACKAGE="xgc-fs150-process-definitions"
INSTALL_PREFIX="/opt/xgc2/robots/fs150"
ROUTER_ETC_DIR="/etc/xgc2/fs150-mavlink-router"

product_version() {
  awk -F': *' '/^version:[[:space:]]*/ {print $2; exit}' "${REPO_ROOT}/.xgc2/product.yml"
}

VERSION="$(product_version)"
if [[ "${PACKAGE_VERSION:-$VERSION}" != "$VERSION" ]]; then
  echo 'Package version must match the product descriptor' >&2
  exit 2
fi

while [[ $# -gt 0 ]]; do
  case "$1" in
    --output-dir)
      OUTPUT_DIR="$2"
      shift 2
      ;;
    --install-root)
      # Accepted for compatibility with other XGC2 package scripts.  This
      # repository packages source-owned data directly.
      shift 2
      ;;
    *)
      echo "unknown argument: $1" >&2
      exit 1
      ;;
  esac
done

if [[ -z "${OUTPUT_DIR}" ]]; then
  echo "--output-dir is required" >&2
  exit 1
fi

if [[ -z "${VERSION}" ]]; then
  echo "package version is missing" >&2
  exit 1
fi

BUILD_DIR="$(mktemp -d)"

cleanup() {
  rm -rf "${BUILD_DIR}"
}
trap cleanup EXIT

mkdir -p "${OUTPUT_DIR}"
for package in "$PROFILE_PACKAGE" "$ROUTER_PACKAGE" "$PROCESS_DEF_PACKAGE"; do
  if compgen -G "$OUTPUT_DIR/${package}_*.deb" >/dev/null; then
    echo "Use a fresh output directory for $package" >&2
    exit 2
  fi
done

pack_deb() {
  local root="$1" output="$2"
  # cp -a preserves checkout times, which may differ even for the same tree.
  if [[ -n "${SOURCE_DATE_EPOCH:-}" ]]; then
    [[ "$SOURCE_DATE_EPOCH" =~ ^[0-9]+$ ]] || exit 2
    find "$root" -exec touch -h -d "@$SOURCE_DATE_EPOCH" {} +
  fi
  local artifact="$BUILD_DIR/$(basename "$output")"
  dpkg-deb --root-owner-group --build "$root" "$artifact"
  (set -o noclobber; cat "$artifact" > "$output")
}

build_profile_package() {
  local pkg_root="${BUILD_DIR}/${PROFILE_PACKAGE}"
  local target_root="${pkg_root}${INSTALL_PREFIX}"
  local recommends
  # The full profile owns the product's optional tooling and camera stack.
  recommends="$(python3 - "${REPO_ROOT}/.xgc2/product.yml" <<'PYTHON'
import sys
import yaml

with open(sys.argv[1], encoding="utf-8") as stream:
    recommendations = yaml.safe_load(stream)["apt"]["recommends"]
if not isinstance(recommendations, list) or not recommendations or any(
        not isinstance(item, str) or not item.strip() or "\n" in item or "\r" in item
        for item in recommendations):
    raise SystemExit("Invalid FS150 apt.recommends")
print(", ".join(recommendations))
PYTHON
)"

  mkdir -p \
    "${pkg_root}/DEBIAN" \
    "${pkg_root}/usr/share/doc/${PROFILE_PACKAGE}" \
    "${target_root}"

  local path
  while IFS= read -r path; do
    case "$path" in
      README.md|docs/*|onboard/*|px4/*) ;;
      *) echo "Invalid profile path: $path" >&2; exit 2 ;;
    esac
    [[ "$path" != *..* && -f "$REPO_ROOT/$path" && "$(realpath "$REPO_ROOT/$path")" == "$REPO_ROOT/$path" ]]
    install -Dm0644 "$REPO_ROOT/$path" "$target_root/$path"
  done < "$REPO_ROOT/.xgc2/profile-files.txt"

  # mavros-px4-physical.json is owned by xgc-fs150-process-definitions (pulled via Depends).

  # Runtime resources belong to the full profile; installation never starts them.
  local autostart_src="${REPO_ROOT}/onboard/autostart/src/fs150_onboard_autostart"
  for service in mavros media-edge; do
    install -Dm0755 "${autostart_src}/scripts/start-${service}" "${pkg_root}/usr/lib/xgc2/fs150/autostart/start-${service}"
    install -Dm0644 "${autostart_src}/systemd/xgc2-fs150-${service}.service" "${pkg_root}/lib/systemd/system/xgc2-fs150-${service}.service"
  done
  install -Dm0755 "${autostart_src}/scripts/management-identity" "${pkg_root}/usr/lib/xgc2/fs150/autostart/management-identity"
  install -Dm0755 "${autostart_src}/scripts/read-fcu-identity" "${pkg_root}/usr/lib/xgc2/fs150/autostart/read-fcu-identity"
  cat > "${pkg_root}/DEBIAN/postinst" <<'POSTINST'
#!/bin/sh
set -e
if [ "$1" = configure ] && command -v systemctl >/dev/null 2>&1; then
  systemctl daemon-reload >/dev/null 2>&1 || true
fi
POSTINST
  cat > "${pkg_root}/DEBIAN/prerm" <<'PRERM'
#!/bin/sh
set -e
if [ "$1" = remove ] && [ -d /run/systemd/system ] && command -v systemctl >/dev/null 2>&1; then
  for service in mavros media-edge; do
    systemctl stop "xgc2-fs150-${service}.service" >/dev/null 2>&1 || true
  done
fi
PRERM
  cat > "${pkg_root}/DEBIAN/postrm" <<'POSTRM'
#!/bin/sh
set -e
if command -v systemctl >/dev/null 2>&1; then
  systemctl daemon-reload >/dev/null 2>&1 || true
  if [ "$1" = purge ]; then
    for service in mavros media-edge; do
      unit="xgc2-fs150-${service}.service"
      if [ ! -e "/lib/systemd/system/${unit}" ] && ! dpkg-query -S "/lib/systemd/system/${unit}" >/dev/null 2>&1; then
        systemctl disable "${unit}" >/dev/null 2>&1 || true
      fi
    done
  fi
fi
POSTRM

  cat > "${pkg_root}/DEBIAN/control" <<EOF
Package: ${PROFILE_PACKAGE}
Version: ${VERSION}
Section: metapackages
Priority: optional
Architecture: all
Maintainer: XGroundControl Maintainers <apt@xgroundcontrol.com>
Depends: ${PROCESS_DEF_PACKAGE} (= ${VERSION}), python3, ros-noetic-ros-base, ros-noetic-mavros, ros-noetic-mavros-extras, ros-noetic-vrpn-client-ros, xgc-mavlink-router (>= 3.0.0-14+focal)
Recommends: ${recommends}
Conflicts: xgc2-fs150
Replaces: xgc2-fs150
Description: XGC2 FS150 real-vehicle profile
 Real FS150 robot/onboard aggregation package for XGC2.
 It installs FS150 vehicle resources under /opt/xgc2/robots/fs150 and pulls
 the ROS Noetic, MAVROS, VRPN client, and MAVLink router
 dependencies expected on the FS150 onboard computer. It does not pull Linux host-utils.
EOF

  install -m 0644 \
    "${REPO_ROOT}/.xgc2/copyright/${PROFILE_PACKAGE}" \
    "${pkg_root}/usr/share/doc/${PROFILE_PACKAGE}/copyright"

  cat > "${pkg_root}/usr/share/doc/${PROFILE_PACKAGE}/README" <<EOF
XGC2 FS150 Robot

Installed resources:
  ${INSTALL_PREFIX}

This package does not enable or start flight-runtime services automatically.
Install ${ROUTER_PACKAGE} to install the FS150 MAVLink router unit. Enable
it yourself if this aircraft should start the router on boot.
EOF

  find "${pkg_root}" -type d -exec chmod 0755 {} +
  find "${pkg_root}" -type f -exec chmod 0644 {} +
  find "${pkg_root}${INSTALL_PREFIX}/onboard/autostart" -type f \( -name 'start-*' -o -name 'wait-device' \) -exec chmod 0755 {} +
  chmod 0755 "${pkg_root}/DEBIAN" "${pkg_root}/DEBIAN/postinst" "${pkg_root}/DEBIAN/prerm" "${pkg_root}/DEBIAN/postrm"
  find "${pkg_root}/usr/lib/xgc2/fs150/autostart" -type f -exec chmod 0755 {} +

  pack_deb \
    "${pkg_root}" \
    "${OUTPUT_DIR}/${PROFILE_PACKAGE}_${VERSION}_all.deb" >/dev/null
}

build_router_package() {
  local pkg_root="${BUILD_DIR}/${ROUTER_PACKAGE}"
  local autostart_src="${REPO_ROOT}/onboard/autostart/src/fs150_onboard_autostart"
  local autostart_lib="/usr/lib/xgc2/fs150/autostart"

  mkdir -p \
    "${pkg_root}/DEBIAN" \
    "${pkg_root}/lib/systemd/system" \
    "${pkg_root}/usr/share/doc/${ROUTER_PACKAGE}" \
    "${pkg_root}${ROUTER_ETC_DIR}/config.d" \
    "${pkg_root}/etc/xgc2/fs150" \
    "${pkg_root}${autostart_lib}" \
    "${pkg_root}/usr/lib/xgc2/fs150" \
    "${pkg_root}/usr/share/xgc2/fs150"

  install -m 0644 \
    "${REPO_ROOT}/onboard/communication/mavlink-router/router.conf" \
    "${pkg_root}${ROUTER_ETC_DIR}/router.conf"
  install -m 0644 \
    "${autostart_src}/config/onboard.env" \
    "${pkg_root}/etc/xgc2/fs150/onboard.env"
  install -m 0755 \
    "${autostart_src}/scripts/wait-device" \
    "${autostart_src}/scripts/start-communication" \
    "${pkg_root}${autostart_lib}/"
  install -m 0644 \
    "${autostart_src}/systemd/xgc2-fs150-mavlink-router.service" \
    "${pkg_root}/lib/systemd/system/xgc2-fs150-mavlink-router.service"
  # dpkg-deb does not infer conffiles merely from an /etc install path.
  install -m 0644 \
    "${REPO_ROOT}/.xgc2/debian/xgc2-fs150-mavlink-router/conffiles" \
    "${pkg_root}/DEBIAN/conffiles"

  for script in postinst prerm postrm; do
    install -m 0755 \
      "${REPO_ROOT}/.xgc2/debian/xgc2-fs150-mavlink-router/${script}" \
      "${pkg_root}/DEBIAN/${script}"
  done

  cat > "${pkg_root}/DEBIAN/control" <<EOF
Package: ${ROUTER_PACKAGE}
Version: ${VERSION}
Section: misc
Priority: optional
Architecture: all
Maintainer: XGroundControl Maintainers <apt@xgroundcontrol.com>
Depends: xgc-mavlink-router (>= 3.0.0-14+focal), bash
Conflicts: xgc2-fs150-mavlink-router
Replaces: xgc2-fs150-mavlink-router
Description: XGC2 FS150 MAVLink router service
 FS150-specific MAVLink router configuration and systemd units.
 It uses /usr/bin/mavlink-routerd from xgc-mavlink-router, listens on
 TCP 5760, routes the fixed /dev/ttyS7 flight-controller UART at 921600 baud,
 and exposes filtered remote MAVROS plus unfiltered local MAVROS UDP ports.
 Units are install-only; nothing is enabled or started on install.
EOF

  install -m 0644 \
    "${REPO_ROOT}/.xgc2/copyright/${ROUTER_PACKAGE}" \
    "${pkg_root}/usr/share/doc/${ROUTER_PACKAGE}/copyright"

  cat > "${pkg_root}/usr/share/doc/${ROUTER_PACKAGE}/README" <<EOF
XGC2 FS150 MAVLink Router

Installed services (from onboard/autostart):
  xgc2-fs150-mavlink-router.service   (communication, install-only)

Installed configuration:
  ${ROUTER_ETC_DIR}/router.conf
  ${ROUTER_ETC_DIR}/config.d
  /etc/xgc2/fs150/onboard.env

No unit is enabled or started on install.
It depends on xgc-mavlink-router for /usr/bin/mavlink-routerd.
EOF

  find "${pkg_root}" -type d -exec chmod 0755 {} +
  find "${pkg_root}" -type f -exec chmod 0644 {} +
  chmod 0755 "${pkg_root}/DEBIAN" \
    "${pkg_root}/DEBIAN/postinst" \
    "${pkg_root}/DEBIAN/prerm" \
    "${pkg_root}/DEBIAN/postrm" \
    "${pkg_root}${autostart_lib}/wait-device" \
    "${pkg_root}${autostart_lib}/start-communication"

  pack_deb \
    "${pkg_root}" \
    "${OUTPUT_DIR}/${ROUTER_PACKAGE}_${VERSION}_all.deb" >/dev/null
}

build_process_definitions_package() {
  local pkg_root="${BUILD_DIR}/${PROCESS_DEF_PACKAGE}"
  mkdir -p "${pkg_root}/DEBIAN" "${pkg_root}/usr/share/doc/${PROCESS_DEF_PACKAGE}"
  install -D -m 0644 "${REPO_ROOT}/process-definitions/mavros-px4-physical.json" \
    "${pkg_root}/usr/share/xgc2/process-definitions/mavros-px4-physical.json"

  cat > "${pkg_root}/DEBIAN/control" <<CTRL_EOF
Package: ${PROCESS_DEF_PACKAGE}
Version: ${VERSION}
Section: misc
Priority: optional
Architecture: all
Maintainer: XGroundControl Maintainers <apt@xgroundcontrol.com>
Breaks: xgc2-fs150 (<< 0.2.0-10), xgc-fs150 (<< 0.2.0-10)
Replaces: xgc2-fs150 (<< 0.2.0-10), xgc-fs150 (<< 0.2.0-10)
Description: XGC FS150 ground-station process definitions
 Architecture-independent FS150 process definitions (/usr/share/xgc2/process-definitions/mavros-px4-physical.json)
 for ground-station locks, without onboard ROS, MAVROS, or MAVLink router dependencies.
CTRL_EOF

  install -m 0644 \
    "${REPO_ROOT}/.xgc2/copyright/${PROCESS_DEF_PACKAGE}" \
    "${pkg_root}/usr/share/doc/${PROCESS_DEF_PACKAGE}/copyright"

  cat > "${pkg_root}/usr/share/doc/${PROCESS_DEF_PACKAGE}/README" <<DOC_EOF
XGC FS150 Process Definitions

Owns /usr/share/xgc2/process-definitions/mavros-px4-physical.json with zero
onboard runtime dependencies so ground-station images do not pull onboard units.
DOC_EOF

  find "${pkg_root}" -type d -exec chmod 0755 {} +
  find "${pkg_root}" -type f -exec chmod 0644 {} +
  pack_deb \
    "${pkg_root}" \
    "${OUTPUT_DIR}/${PROCESS_DEF_PACKAGE}_${VERSION}_all.deb" >/dev/null
}

build_process_definitions_package
build_profile_package
build_router_package

find "${OUTPUT_DIR}" -maxdepth 1 -type f -name "*.deb" -print | sort
