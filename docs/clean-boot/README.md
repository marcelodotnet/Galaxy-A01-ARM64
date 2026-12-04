# Galaxy Clean Boot

Galaxy Clean Boot (GCB) is the planned boot and startup workstream within v0.6.0, Clean Boot & Power. It joins boot measurement and optimization with Power & Reliability while preserving smartphone functions, FBE, Wi-Fi and platform protections.

The v0.3.0-r3d Development Snapshot supplies an initial measurement record. GCB implementation and optimized images remain pending. The exploratory target is a 25%–40% reduction against a comparable, measured baseline. Acceptance requires repeatable results and preservation checks.

## Planned operating modes

| Mode | Purpose |
| --- | --- |
| GCB Clean Boot | Establish a traceable startup sequence with required services and explicit dependencies. |
| GCB Fast Boot | Evaluate qualified boot-path optimizations against the baseline. |
| GCB Smart Boot | Schedule authorized Linux and Android services according to dependencies, unlock state and workload. |
| GCB Benchmark | Capture comparable timing, resource and preservation evidence. |

## Documentation

- [Architecture](ARCHITECTURE.md) describes boundaries and integration.
- [Roadmap](ROADMAP.md) records GCB-00 through GCB-09.
- [Bootloader](BOOTLOADER.md) scopes the Samsung warning and wait-time investigation.
- [Kernel optimization](KERNEL-OPTIMIZATION.md), [Android optimization](ANDROID-OPTIMIZATION.md) and [ART/Dexpreopt](ART-DEXPREOPT.md) define planned investigations.
- [Smart Boot](SMART-BOOT.md) describes service dependencies and recovery.
- [Benchmark](BENCHMARK.md), [Safety](SAFETY.md) and [Acceptance](ACCEPTANCE.md) define evidence and preservation.

The [project roadmap](../../ROADMAP.md) establishes v0.6.0 placement. [Galaxy Server Manager](../server-manager/README.md) is the planned management interface. GSC and GTP remain independent components under Galaxy Security & Trust, with their [security stages](../security-core/README.md) and [trust plan](../trust-protocol/README.md) governing future integration. Earlier measurements belong to the [development history](../development-history/README.md).

## Resumo em português

O GCB integra a v0.6.0 Clean Boot & Power. Clean Boot, Fast Boot, Smart Boot e Benchmark são modalidades planejadas. A redução de 25%–40% é uma meta exploratória sujeita a medições comparáveis. A baseline r3d é preliminar, com preservação de segurança, hardware e recuperação como critérios de aceitação.
