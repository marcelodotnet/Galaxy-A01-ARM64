#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
set -euo pipefail

if [[ $# -lt 4 || $# -gt 5 || ( $# == 5 && $5 != --configure-only ) ]]; then
  echo "Usage: $0 OUTPUT TOOLCHAIN_ROOT STOCK_CERT_PEM LOCAL_MODULE_SIGNING_PEM [--configure-only]" >&2
  exit 2
fi

root=$(cd -- "$(dirname -- "$0")/.." && pwd -P)
src=$root/kernel
out=$(realpath -m -- "$1")
toolchain=$(realpath -e -- "$2")
trusted_cert=$(realpath -e -- "$3")
signing_key=$(realpath -e -- "$4")

for path in "$out" "$toolchain" "$trusted_cert" "$signing_key"; do
  case "$path" in
    "$root"|"$root"/*|*[[:space:]]*|*\"*|*\\*)
      echo "Use paths outside the checkout, without whitespace, quotes or backslashes." >&2
      exit 2 ;;
  esac
done
[[ ! -e "$out" && -s "$trusted_cert" && -s "$signing_key" ]]
[[ -x "$toolchain/clang-r416183b/bin/clang" ]]
[[ -x "$toolchain/aarch64-linux-android-4.9/bin/aarch64-linux-android-ld" ]]
while read -r name revision archive_digest tree_digest; do
  [[ $name == '#' ]] && continue
  computed=$(cd -- "$toolchain/$name" &&
    find . -type f -print0 | LC_ALL=C sort -z | xargs -0 -r sha256sum | sha256sum)
  if [[ ${computed%% *} != "$tree_digest" ]]; then
    echo "Toolchain contents do not match the release lock: $name at $revision" >&2
    exit 2
  fi
done < "$root/profiles/a01q/TOOLCHAIN.lock"
python3 "$root/scripts/restore_kernel_inputs.py" "$src"
[[ -x "$src/tools/dtc" ]]
openssl x509 -in "$trusted_cert" -noout
mkdir -- "$out"
openssl x509 -in "$trusted_cert" -outform DER -out "$out/stock-cert.der"

python3 - "$root/profiles/a01q/r3c.config" "$out/.config" "$trusted_cert" "$signing_key" <<'PY'
from pathlib import Path
import sys

profile, output, trusted, signing = sys.argv[1:]
config = Path(profile).read_text()
for option, value in (("CONFIG_SYSTEM_TRUSTED_KEYS", trusted), ("CONFIG_MODULE_SIG_KEY", signing)):
    marker = f'{option}=""'
    if config.count(marker) != 1:
        raise SystemExit(f"Invalid build profile: {option}")
    config = config.replace(marker, f'{option}="{value}"')
Path(output).write_text(config)
PY

export PATH="$toolchain/clang-r416183b/bin:$toolchain/aarch64-linux-android-4.9/bin:$PATH"
export TZ=UTC LC_ALL=C SOURCE_DATE_EPOCH=1796222957
export KBUILD_BUILD_USER=galaxy-a01 KBUILD_BUILD_HOST=offline KBUILD_BUILD_VERSION=1
export KBUILD_BUILD_TIMESTAMP="Wed Dec  2 14:49:17 UTC 2026"
prefix_map="-fmacro-prefix-map=$src=kernel -fdebug-prefix-map=$src=kernel"
prefix_map+=" -fdebug-prefix-map=$out=out -fdebug-prefix-map=$toolchain=toolchain"
export KCFLAGS="$prefix_map" KAFLAGS="$prefix_map"
make_kernel=(make -C "$src" O="$out" ARCH=arm64 -j"$(nproc)"
  CROSS_COMPILE=aarch64-linux-android- CLANG_TRIPLE=aarch64-linux-gnu-
  CC=clang HOSTCC=gcc PYTHON=python3 DTC_EXT="$src/tools/dtc"
  CONFIG_BUILD_ARM64_DT_OVERLAY=y LOCALVERSION=
  __SEC_DEBUG_SUMMARY_BUILD_ROOT=a01q-kernel
  LOCAL_GIT_EXISTS=1 KSU_VERSION=35171 KSU_TAG_NAME=v4.2.0-rc3
  KSU_COMMIT_SHA=239e1e88-dirty KSU_BRANCH_NAME=)

"${make_kernel[@]}" olddefconfig
for option in MODULE_SIG_FORCE MODVERSIONS CGROUP_DEVICE CGROUP_PIDS; do
  grep -qx "CONFIG_$option=y" "$out/.config"
done
grep -qx '# CONFIG_MODULE_FORCE_LOAD is not set' "$out/.config"
if [[ ${5:-} == --configure-only ]]; then
  exit 0
fi
"${make_kernel[@]}" Image.gz modules
python3 - "$out" <<'PY'
from pathlib import Path
import sys

out = Path(sys.argv[1])
if (out / "stock-cert.der").read_bytes() not in (out / "arch/arm64/boot/Image").read_bytes():
    raise SystemExit("The supplied Samsung certificate was not found in the built kernel.")
PY
(cd "$out" && sha256sum arch/arm64/boot/Image arch/arm64/boot/Image.gz Module.symvers .config > SHA256SUMS)
