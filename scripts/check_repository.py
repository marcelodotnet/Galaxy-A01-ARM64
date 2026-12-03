"""Validate the repository foundation and release metadata."""

import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
import stat
import subprocess


ROOT = Path(__file__).resolve().parents[1]
VERSION_NUMBER = r"(?:0|[1-9][0-9]*)"
PRERELEASE_ID = rf"(?:{VERSION_NUMBER}|[0-9]*[a-zA-Z-][a-zA-Z0-9-]*)"
VERSION = re.compile(rf"{VERSION_NUMBER}(?:\.{VERSION_NUMBER}){{2}}(?:-{PRERELEASE_ID}(?:\.{PRERELEASE_ID})*)?")
COMMIT_HEADER = re.compile(
    r"(?:build|chore|ci|docs|feat|fix|perf|refactor|revert|style|test)"
    r"(?:\([a-z0-9][a-z0-9./_-]*\))?!?: \S.*"
)


def valid_commit_header(header):
    """Check the project's allowed Conventional Commits header format."""
    return header.isprintable() and COMMIT_HEADER.fullmatch(header) is not None


def check_version(root, tag=None):
    """Require a planned or dated entry for VERSION and a dated entry for a tag."""
    version_file = (root / "VERSION").read_text(encoding="utf-8")
    version = version_file.removesuffix("\n")
    if not VERSION.fullmatch(version):
        return ["VERSION must contain MAJOR.MINOR.PATCH with an optional SemVer snapshot suffix."]

    changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    planned_entries = 0
    unreleased = False
    release_dates = []
    for line in changelog.splitlines():
        if line.startswith("## "):
            unreleased = line == "## [Unreleased]"
        if unreleased and line == f"### Planned version: {version}":
            planned_entries += 1
        prefix = f"## [{version}] - "
        if line.startswith(prefix):
            release_dates.append(line.removeprefix(prefix))

    errors = []
    if planned_entries + len(release_dates) > 1:
        errors.append("Give VERSION exactly one planned or released changelog entry.")
    if not planned_entries and not release_dates:
        errors.append("CHANGELOG.md is missing the entry for VERSION.")
    for release_date in release_dates:
        try:
            if date.fromisoformat(release_date).isoformat() != release_date:
                raise ValueError
        except ValueError:
            errors.append("Use a valid YYYY-MM-DD release date in CHANGELOG.md.")

    if tag is not None:
        if tag != f"v{version}":
            errors.append("The release tag must match VERSION with a v prefix.")
        if not release_dates:
            errors.append("A release tag requires a dated changelog entry.")
    return errors


def git_paths(root, *args):
    output = subprocess.check_output(["git", "ls-files", "-z", *args], cwd=root)
    return [Path(name.decode("utf-8")) for name in output.split(b"\0") if name]


def check_kernel_path(path, relative, kernel, exceptions, excluded):
    """Allow regular source and internal symlinks, and pin reviewed upstream exceptions."""
    name = relative.relative_to("kernel").as_posix()
    if name in excluded or not path.resolve(strict=True).is_relative_to(kernel):
        return False
    if path.is_symlink():
        return not path.readlink().is_absolute()
    if not stat.S_ISREG(path.lstat().st_mode):
        return False
    contents = path.read_bytes()
    if name in exceptions:
        return sha256(contents).hexdigest() == exceptions[name]
    if contents.startswith((b"\x7fELF", b"PK\x03\x04", b"!<arch>\n", b"MZ")):
        return False
    try:
        text = contents.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return all(ord(value) >= 32 or value in "\t\r\n\v\f" for value in text)


def check_files(root):
    """Reject ignored tracked paths and unreviewed source, assets or binary data."""
    ignored = git_paths(root, "--cached", "--ignored", "--exclude-per-directory=.gitignore")
    if ignored:
        return [f"{len(ignored)} tracked path(s) match repository ignore rules."]

    kernel = root / "kernel"
    exceptions = {}
    excluded = set()
    if kernel.is_dir():
        profile = root / "profiles/a01q"
        classes = json.loads((profile / "upstream-text-and-assets.json").read_text(encoding="utf-8"))
        for paths in classes.values():
            exceptions.update(paths)
        excluded = {
            entry["path"] for entry in json.loads((profile / "local-inputs.json").read_text(encoding="utf-8"))
        }
    invalid_kernel = []
    non_text = 0
    for relative in git_paths(root, "--cached", "--others", "--exclude-standard"):
        path = root / relative
        try:
            if relative.parts[0] == "kernel":
                if not check_kernel_path(path, relative, kernel, exceptions, excluded):
                    invalid_kernel.append(relative)
                continue
            if not path.resolve().is_relative_to(root) or not stat.S_ISREG(path.lstat().st_mode):
                non_text += 1
                continue
            contents = path.read_text(encoding="utf-8")
            if any(ord(char) < 32 and char not in "\t\n" for char in contents):
                non_text += 1
        except (OSError, UnicodeError, RuntimeError):
            if relative.parts[0] == "kernel":
                invalid_kernel.append(relative)
            else:
                non_text += 1

    if invalid_kernel:
        examples = ", ".join(str(path) for path in invalid_kernel[:12])
        return [f"{len(invalid_kernel)} unreviewed or invalid kernel path(s): {examples}"]

    if non_text:
        return [f"{non_text} path(s) are missing, unreadable, or not regular UTF-8 text."]
    return []


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--commit-header", help="check a commit header or pull request title")
    mode.add_argument("--tag", help="also verify that a release tag matches the dated entry")
    args = parser.parse_args()

    if args.commit_header is not None:
        if not valid_commit_header(args.commit_header):
            parser.exit(1, "Use a Conventional Commits header, for example docs(repo): clarify policy.\n")
        print("Conventional Commits header passed.")
        return

    try:
        file_errors = check_files(ROOT)
        errors = file_errors or check_version(ROOT, args.tag)
    except (OSError, UnicodeError, subprocess.CalledProcessError):
        parser.exit(1, "Could not read the repository or its release metadata. Run from a Git checkout.\n")
    if errors:
        parser.exit(1, "\n".join(errors) + "\n")
    print("Repository checks passed.")


if __name__ == "__main__":
    main()
