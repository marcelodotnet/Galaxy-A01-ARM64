# Galaxy A01 ARM64

[Português do Brasil](README.pt-BR.md)

A research and engineering project for the Samsung Galaxy A01 SM-A015M/DS (`a01q`, 2 GB RAM and 32 GB storage). The goal is a usable ARM64 Android smartphone with Google Play, an on-demand Linux desktop, and lightweight Linux services.

## Status

**The v0.1.0 candidate reached the first crDroid ARM64 boot with SELinux Enforcing, the stock kernel, and Adreno 505 acceleration.** One subsequent normal reboot and CE unlock were verified. The experimental boot milestone is described in the [v0.1.0 bring-up report](docs/arm64-bring-up-v0.1.0.md).

The stock baseline pairs a 64-bit kernel with a 32-bit Android userspace. Booting ARM64 Android requires a compatible vendor and boot stack. The target functionality, including telephony, Google Play, and native Linux containers, still needs on-device validation.

## Repository guide

| Resource | Contents |
| --- | --- |
| [Technical context](CONTEXTO_PROJETO.md) | Stock observations, architecture, risks, and unresolved questions (Brazilian Portuguese) |
| [Roadmap](ROADMAP.md) and [changelog](CHANGELOG.md) | Milestones and release notes |
| [Contributing](CONTRIBUTING.md) and [security](SECURITY.md) | Local checks, commit conventions, publication review, and private reporting |
| [Repository checks](scripts/check_repository.py) and [tests](tests/test_check_repository.py) | Offline checks for version metadata and repository contents |
| [GitHub Actions](.github/workflows/ci.yml) | CI for pushes, pull requests, and release tags |
| [MIT License](LICENSE) and [licensing policy](LICENSING.md) | Original material, upstream licenses, and redistribution limits |

From the repository root in a Python 3.10+ environment with Git:

```bash
python3 scripts/check_repository.py
python3 -B -m unittest discover -s tests -v
```

The public repository contains project source and sanitized documentation. Firmware, partition images, backups, proprietary binaries, and raw device diagnostics belong in private local storage.
