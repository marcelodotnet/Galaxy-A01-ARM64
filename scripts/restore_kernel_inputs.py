#!/usr/bin/env python3
"""Copy only hash-pinned r3c build inputs from an authorized local source tree."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "profiles/a01q/local-inputs.json"


def required_inputs():
    return [item for item in json.loads(MANIFEST.read_text()) if item["required_for_r3c"]]


def verify_input(root, item):
    path = root / item["path"]
    if (path.is_symlink() or not path.resolve().is_relative_to(root)
            or not path.is_file() or sha256(path.read_bytes()).hexdigest() != item["sha256"]):
        raise ValueError(f"Missing, unsafe, or different local input: {item['path']}")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kernel", type=Path, help="kernel source directory in a private build checkout")
    parser.add_argument("--from-tree", type=Path, help="authorized local input tree, laid out as the kernel source")
    args = parser.parse_args()
    destination = args.kernel.resolve(strict=True)
    items = required_inputs()

    try:
        if args.from_tree is None:
            for item in items:
                verify_input(destination, item)
        else:
            source = args.from_tree.resolve(strict=True)
            copies = []
            for item in items:
                local = verify_input(source, item)
                target = destination / item["path"]
                if not target.resolve().is_relative_to(destination) or target.is_symlink():
                    raise ValueError(f"Unsafe destination: {item['path']}")
                if target.exists():
                    verify_input(destination, item)
                else:
                    copies.append((local, target))
            for local, target in copies:
                target.parent.mkdir(parents=True, exist_ok=True)
                with TemporaryDirectory(prefix=".local-input-", dir=target.parent) as directory:
                    staged = Path(directory) / target.name
                    shutil.copyfile(local, staged)
                    staged.chmod(local.stat().st_mode & 0o755)
                    target.hardlink_to(staged)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Verified {len(items)} local build inputs.")


if __name__ == "__main__":
    main()
