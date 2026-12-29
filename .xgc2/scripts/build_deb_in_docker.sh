#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

DOCKER_IMAGE="${DOCKER_IMAGE:-ghcr.io/xgc-team/xgc2-images/xgc2-build-focal-full-noetic:1.0.11@sha256:6b1d4d63de788034a79c7e5531f93a48e25aaf0e62a8f839d7adcc37d438c99c}"
DOCKER_RUN_ARGS="${DOCKER_RUN_ARGS:-}"
WORK_DIR="${WORK_DIR:-${REPO_ROOT}/.work/docker}"
OUTPUT_DIR="${OUTPUT_DIR:-${REPO_ROOT}/debs}"
INSTALL_CHECK="${INSTALL_CHECK:-true}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --image)
      DOCKER_IMAGE="$2"
      shift 2
      ;;
    --work-dir)
      WORK_DIR="$2"
      shift 2
      ;;
    --output-dir)
      OUTPUT_DIR="$2"
      shift 2
      ;;
    --skip-install-check)
      INSTALL_CHECK=false
      shift
      ;;
    *)
      echo "unknown argument: $1" >&2
      exit 1
      ;;
  esac
done

mkdir -p "${WORK_DIR}" "${OUTPUT_DIR}"

export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(git -C "$REPO_ROOT" log -1 --format=%ct)}"
[[ "$SOURCE_DATE_EPOCH" =~ ^[0-9]+$ ]] || exit 2
docker pull "${DOCKER_IMAGE}"
# shellcheck disable=SC2206
docker_run_args=(${DOCKER_RUN_ARGS})
docker run --rm \
  "${docker_run_args[@]}" \
  -e DEBIAN_FRONTEND=noninteractive \
  -e SOURCE_DATE_EPOCH \
  -e INSTALL_CHECK="${INSTALL_CHECK}" \
  -e XGC2_APT_SOURCE_URL \
  -e XGC2_APT_OVERLAY_URL="${XGC2_APT_OVERLAY_URL:-}" \
  -v "${REPO_ROOT}:/workspace/fs150:ro" \
  -v "${WORK_DIR}:/workspace/work" \
  -v "${OUTPUT_DIR}:/workspace/out" \
  "${DOCKER_IMAGE}" \
  bash -lc '
    set -euo pipefail

    export DEBIAN_FRONTEND=noninteractive
    /workspace/fs150/.xgc2/scripts/package_deb.sh \
      --output-dir /workspace/out
    python3 -B /workspace/fs150/tests/check_package_control.py /workspace/out

    if [[ "${INSTALL_CHECK}" == "true" ]]; then
      printf "#!/bin/sh\nexit 101\n" > /usr/sbin/policy-rc.d
      chmod 0755 /usr/sbin/policy-rc.d

      bash /workspace/fs150/.xgc2/scripts/product-apt.sh focal
      apt-get update
      apt-get install -y --no-install-recommends \
        /workspace/out/xgc-fs150-process-definitions_*.deb \
        /workspace/out/xgc-fs150_*.deb \
        /workspace/out/xgc-fs150-mavlink-router_*.deb
      /workspace/fs150/.xgc2/scripts/check_installed_package.sh
    fi
  '

echo "Debian package output:"
find "${OUTPUT_DIR}" -maxdepth 1 -type f -name "*.deb" -print | sort
