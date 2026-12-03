# Galaxy A01 ARM64

[Português do Brasil](README.pt-BR.md)

A research and engineering project for the Samsung Galaxy A01 SM-A015M/DS (`a01q`, 2 GB RAM and 32 GB storage). The goal is a usable ARM64 Android smartphone with Google Play, an on-demand Linux desktop, and lightweight Linux services.

## Status

**v0.3.0-r3c is a Development Snapshot.** Offline Validated · Experimental · Not yet validated on-device · Not ready for production. The source tree contains the DS Full kernel and boot-only installer. The r3d security follow-up is work in progress. Final v0.3.0 awaits functional qualification.

**v0.2.0 runs crDroid 10.13 ARM64 with partial validation on the Galaxy A01.** NikGapps Core integration supports Google sign-in and the Play Store. Device checks confirmed SELinux Enforcing, FBE with CE unlocked, Wi-Fi on 2.4 GHz, and Adreno 505 rendering. The stock kernel remains in use with a temporary app-compaction mitigation.

The Play Store reports that the device is uncertified. SIM service, full hardware coverage, FRP behavior, and broader stability remain open. The [v0.2.0 validation record](docs/v0.2.0-hardware-gapps.md) describes the installation and test scope. The [v0.1.0 report](docs/arm64-bring-up-v0.1.0.md) records the first ARM64 boot from a stock baseline with 32-bit Android userspace.

## Repository guide

| Resource | Contents |
| --- | --- |
| [Technical context](CONTEXTO_PROJETO.md) | Stock observations, architecture, risks, and unresolved questions (Brazilian Portuguese) |
| [Roadmap](ROADMAP.md) and [changelog](CHANGELOG.md) | Milestones and release notes |
| [Galaxy Server Manager](docs/server-manager/README.md) | Proposed application architecture, portability, and qualification gates |
| [Contributing](CONTRIBUTING.md) and [security](SECURITY.md) | Local checks, commit conventions, publication review, and private reporting |
| [Repository checks](scripts/check_repository.py) and [tests](tests/test_check_repository.py) | Offline checks for version metadata and repository contents |
| [Kernel source and build inputs](docs/kernel/README.md) | Frozen r3c source, patches, toolchain and reproducibility limits |
| [Development history](docs/development-history/README.md) and [deployment](docs/deployment/README.md) | Sanitized evidence, review outcomes, boot-only and recovery procedure |
| [Galaxy Security Core](docs/security-core/README.md) and [Galaxy Trust Protocol](docs/trust-protocol/README.md) | Planned hardening, artifact identity, and compatibility verification |
| [GitHub Actions](.github/workflows/ci.yml) | CI for pushes, pull requests, and release tags |
| [MIT License](LICENSE) and [licensing policy](LICENSING.md) | Original material, upstream licenses, and redistribution limits |

From the repository root in a Python 3.11+ environment with Git:

```bash
python3 scripts/check_repository.py
python3 -B -m unittest discover -s tests -v
```

The public repository contains project source and sanitized documentation. Firmware, partition images, backups, proprietary binaries, and raw device diagnostics belong in private local storage.
