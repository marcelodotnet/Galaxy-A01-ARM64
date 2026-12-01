"""Reproduce the reviewed Adreno PFP change on a new local vendor ext4 file."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile


PATCH = Path(__file__).resolve().parents[1] / "patches" / "a01q-kgsl-pfp-stock.json"


def run(tool, *args, directory):
    return subprocess.check_output(
        [tool, *map(str, args)], cwd=directory, stderr=subprocess.PIPE,
    )


def copy_ext4(source, destination, size, expected):
    digest = hashlib.sha256()
    with source.open("rb") as inp, destination.open("xb") as out:
        remaining = size
        while remaining:
            chunk = inp.read(min(remaining, 1024 * 1024))
            if not chunk:
                raise ValueError("The base image is shorter than the expected filesystem.")
            out.write(chunk)
            digest.update(chunk)
            remaining -= len(chunk)
    if digest.hexdigest() != expected:
        raise ValueError("The base vendor filesystem SHA-256 does not match this patch.")


def read_firmware(image, filename, record, path, directory):
    run("debugfs", "-R", f"dump {path} {filename}", image, directory=directory)
    data = (directory / filename).read_bytes()
    if len(data) != record["bytes"] or hashlib.sha256(data).hexdigest() != record["sha256"]:
        raise ValueError(f"The bytes extracted as {filename} do not match the patch.")
    return data


def apply(base, stock, output):
    if output.exists() or output.is_symlink():
        raise FileExistsError("The output path must be new.")
    patch = json.loads(PATCH.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix=".kgsl-pfp-", dir=output.parent) as folder:
        directory = Path(folder)
        candidate = directory / "vendor.ext4"
        copy_ext4(base, candidate, patch["filesystem_bytes"], patch["base_ext4_sha256"])
        path = patch["file"]
        read_firmware(candidate, "donor.fw", patch["donor_pfp"], path, directory)
        data = read_firmware(stock, "stock.fw", patch["stock_pfp"], path, directory)

        block_size = patch["block_size"]
        blocks = patch["blocks"]
        allocated = len(blocks) * block_size
        if len(data) > allocated:
            raise ValueError("The replacement exceeds the verified extent.")
        with candidate.open("r+b") as stream:
            stream.seek(blocks[0] * block_size)
            stream.write(data.ljust(allocated, b"\0"))
        inode = patch["inode"]
        run("debugfs", "-w", "-R", f"sif <{inode}> size {len(data)}", candidate, directory=directory)
        run("e2fsck", "-f", "-n", candidate, directory=directory)
        with candidate.open("rb") as stream:
            result = hashlib.sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                result.update(chunk)
        digest = result.hexdigest()
        if digest != patch["result_ext4_sha256"]:
            raise ValueError("The patched ext4 image does not match the reviewed result.")
        os.link(candidate, output)
        return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-vendor", required=True, type=Path)
    parser.add_argument("--stock-vendor", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        digest = apply(args.base_vendor.absolute(), args.stock_vendor.absolute(), args.output.absolute())
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Patch failed. {exc}\n")
    print(digest)


if __name__ == "__main__":
    main()
