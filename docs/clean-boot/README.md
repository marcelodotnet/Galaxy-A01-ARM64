# Galaxy Clean Boot

Galaxy Clean Boot (GCB) is the planned startup workstream of [GSC Boot & Power](../security-core/architecture/README.md) in v0.6.0. Power & Reliability is coordinated with GSC Recovery. GCB retains this documentation and the existing research milestones. It needs no administrative daemon of its own.

The v0.3.0-r3d Development Snapshot supplies an initial measurement record. GCB implementation and optimized images remain pending. The exploratory target is a 25%–40% reduction against a comparable, measured baseline. Acceptance requires repeatable results and preservation checks.

## Planned operating modes

| Mode | Purpose |
| --- | --- |
| GCB Clean Boot | Establish a traceable startup sequence with required services and explicit dependencies. |
| GCB Fast Boot | Evaluate qualified boot-path optimizations against the baseline. |
| GCB Smart Boot | Schedule authorized Linux and Android services according to dependencies, unlock state and workload. |
| GCB Benchmark | GSC Monitor & Audit captures comparable timing, resource and preservation evidence. |

## Documentation

- [Architecture](ARCHITECTURE.md) describes boundaries and integration.
- [Roadmap](ROADMAP.md) records GCB-00 through GCB-09.
- [Bootloader](BOOTLOADER.md) scopes the Samsung warning and wait-time investigation.
- [Kernel optimization](KERNEL-OPTIMIZATION.md), [Android optimization](ANDROID-OPTIMIZATION.md) and [ART/Dexpreopt](ART-DEXPREOPT.md) define planned investigations.
- [Smart Boot](SMART-BOOT.md) describes service dependencies and recovery.
- [Benchmark](BENCHMARK.md), [Safety](SAFETY.md) and [Acceptance](ACCEPTANCE.md) define evidence and preservation.

The [project roadmap](../../ROADMAP.md) establishes v0.6.0 placement. [Galaxy Server Manager](../server-manager/README.md) consumes the GSC API. [S0–S7](../security-core/README.md#security-stages-s0s7) and [GTP](../trust-protocol/README.md) guide qualified protection and trust within GSC Security & Trust. Firmware, kernel and Android Init own work before GSC startup. Earlier measurements belong to the [development history](../development-history/README.md).

## Resumo em português

O GCB integra o GSC Boot & Power na v0.6.0. Clean Boot, Fast Boot e Smart Boot são eixos planejados, e Benchmark fica com GSC Monitor & Audit. A redução de 25%–40% é uma meta exploratória sujeita a medições comparáveis. A baseline r3d é preliminar. As funções anteriores ao GSC permanecem no firmware, kernel ou Android Init.
