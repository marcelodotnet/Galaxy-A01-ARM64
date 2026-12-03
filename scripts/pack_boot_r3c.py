#!/usr/bin/env python3
"""Repack the pinned r3c boot base with a locally built kernel, entirely offline."""
import argparse
from hashlib import file_digest
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile


BASE_SHA256 = "1d3e0d01c9988f8a7510bd91e5bcb5c95ba7f24b1100aefb79d03bc4bf89b3b5"
BOOT_BYTES = 67_108_864
SOURCE_ROOT = Path(__file__).resolve().parents[1]


def sha256(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def tool(path, *args):
    return subprocess.check_output([sys.executable, path, *args], text=True)


def unpack(vendor_tools, image, target):
    return shlex.split(tool(vendor_tools / "mkbootimg/unpack_bootimg.py", "--boot_img",
                            image, "--out", target, "--format=mkbootimg"))


def components(options):
    result = {}
    for field in ("kernel", "ramdisk", "dtb"):
        flag = f"--{field}"
        if options.count(flag) != 1:
            raise ValueError(f"Expected exactly one {flag} in the pinned boot image.")
        index = options.index(flag)
        result[field] = Path(options[index + 1])
        options[index + 1] = f"<{field}>"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_boot", type=Path)
    parser.add_argument("image_gz", type=Path)
    parser.add_argument("vendor_tools", type=Path, help="AOSP android-tools vendor directory")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    try:
        if args.output.resolve().is_relative_to(SOURCE_ROOT):
            raise ValueError("Write packaged images outside the repository.")
        if args.base_boot.stat().st_size != BOOT_BYTES or sha256(args.base_boot) != BASE_SHA256:
            raise ValueError("Boot A size or digest differs from the pinned base.")
        if args.image_gz.stat().st_size == 0:
            raise ValueError("Image.gz is empty.")
        with tempfile.TemporaryDirectory(prefix="pack-r3c-") as temp:
            work = Path(temp)
            original = unpack(args.vendor_tools, args.base_boot, work / "base")
            payloads = components(original)
            payloads["kernel"] = args.image_gz.resolve()
            mkbootimg_args = [str(payloads[arg[1:-1]]) if arg in {"<kernel>", "<ramdisk>", "<dtb>"}
                              else arg for arg in original]
            packed = work / "boot.img"
            tool(args.vendor_tools / "mkbootimg/mkbootimg.py", *mkbootimg_args, "--output", packed)
            tool(args.vendor_tools / "avb/avbtool.py", "add_hash_footer", "--image", packed,
                 "--partition_name", "boot", "--partition_size", str(BOOT_BYTES),
                 "--algorithm", "NONE", "--salt", "0" * 32)

            updated = unpack(args.vendor_tools, packed, work / "verify")
            unpacked = components(updated)
            if packed.stat().st_size != BOOT_BYTES or original != updated or any(
                sha256(payloads[name]) != sha256(unpacked[name]) for name in payloads
            ):
                raise ValueError("Boot repack changed the header or a payload unexpectedly.")
            with packed.open("rb") as reader, args.output.open("xb") as writer:
                shutil.copyfileobj(reader, writer)
            print(f"{sha256(args.output)}  boot.img")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
