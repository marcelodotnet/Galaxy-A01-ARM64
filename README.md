# Galaxy A01 ARM64

[Português do Brasil](README.pt-BR.md)

A research and engineering project for the Samsung Galaxy A01 SM-A015M/DS (`a01q`, 2 GB RAM and 32 GB storage). The goal is a usable ARM64 Android smartphone with Google Play, an on-demand Linux desktop, and lightweight Linux services.

## Status

**v0.3.0-r3d is a Development Snapshot with partial runtime qualification.** The B3 DS Full boot reached Android 14 ARM64 with Enforcing, FBE/DE/CE, 28 Samsung modules loaded, client Wi-Fi and Adreno 505 rendering. Full readback of the boot-only deployment confirmed the candidate and preservation of the v0.2.0 super. The r3c snapshot remains in history. See the [r3d evidence](docs/development-history/v0.3.0-r3d.md).

The first startup exposed ADB at 52.7 s and completed boot at 71.0 s after recovery ADB disconnected. Observation reached 46 min 43 s of uptime. Compaction remains disabled. Audio, microphone, cameras, sensors, telephony, Bluetooth, hotspot, RF/SAR, load stability and recovery still need qualification. BakaSU security, container isolation and FRP behavior also remain pending.

**v0.2.0 is the functional historical Google Play baseline with partial qualification.** NikGapps Core supported Google sign-in and the Play Store. Its super was preserved for B3. The Play Store reported the device as uncertified. The [v0.2.0 validation record](docs/v0.2.0-hardware-gapps.md) details the test scope. The [v0.1.0 record](docs/arm64-bring-up-v0.1.0.md) preserves the first ARM64 boot.

**DS Full**, the custom kernel, **GSC**, the operational and security core, and **GSM**, the native interface, form the planned architecture. The [roadmap](ROADMAP.md) places GSC Runtime & Network in v0.4.0, Security, Trust & Hypervisor Protection in v0.5.0, Boot & Power in v0.6.0 and Memory, Performance & Portability in v0.7.0. GSM integration remains v0.8.0.

## Repository guide

| Resource | Contents |
| --- | --- |
| [Technical context](CONTEXTO_PROJETO.md) | Stock observations, architecture, risks, and unresolved questions (Brazilian Portuguese) |
| [Roadmap](ROADMAP.md) and [changelog](CHANGELOG.md) | Milestones and release notes |
| [Galaxy Server Manager](docs/server-manager/README.md) | Proposed application architecture, portability, and qualification gates |
| [Contributing](CONTRIBUTING.md) and [security](SECURITY.md) | Local checks, commit conventions, publication review, and private reporting |
| [Repository checks](scripts/check_repository.py) and [tests](tests/test_check_repository.py) | Offline checks for version metadata and repository contents |
| [Kernel source and build inputs](docs/kernel/README.md) | DS Full source, patches, toolchain and reproducibility limits |
| [Development history](docs/development-history/README.md) and [deployment](docs/deployment/README.md) | Sanitized evidence, review outcomes, boot-only and recovery procedure |
| [Galaxy Security Core](docs/security-core/README.md) and [architecture](docs/security-core/architecture/README.md) | Modular core, privilege boundaries and eight planned subsystems |
| [Galaxy Trust Protocol](docs/trust-protocol/README.md), [Galaxy Clean Boot](docs/clean-boot/README.md), [GSC-HP](docs/security-core/security/hypervisor/README.md) and [AMM](docs/security-core/memory-performance/adaptive-memory/README.md) | Trust, boot and power, hardware protection research, and adaptive memory specifications |
| [GitHub Actions](.github/workflows/ci.yml) | CI for pushes, pull requests, and release tags |
| [MIT License](LICENSE) and [licensing policy](LICENSING.md) | Original material, upstream licenses, and redistribution limits |

From the repository root in a Python 3.11+ environment with Git:

```bash
python3 scripts/check_repository.py
python3 -B -m unittest discover -s tests -v
```

The public repository contains project source and sanitized documentation. Firmware, partition images, backups, proprietary binaries, and raw device diagnostics belong in private local storage.
