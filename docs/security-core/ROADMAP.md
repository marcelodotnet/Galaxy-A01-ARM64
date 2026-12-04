# GSC roadmap

The [project roadmap](../../ROADMAP.md) defines the official version sequence. The phases below consolidate the planned [modular core](architecture/README.md). Fundamental security and authorization apply to every phase. Development checkpoints can use source reviews, simulations or offline tests as appropriate. Device changes require specific operator approval.

| Version | Planned scope | Evidence required |
| --- | --- | --- |
| v0.4.0 · Runtime & Network | Initial GSC Core, authenticated administration, resource-aware Droidspaces and Alpine AArch64/OpenRC, BusyBox, SSH/SFTP, VPN and other light services. Desktop on demand and Docker optional. | Scoped IPC and tasks, namespace/cgroup isolation, service lifecycle, Wi-Fi and reconnection, light workload budgets, recoverable faults and G4 where applicable. |
| v0.5.0 · Security, Trust & Hypervisor Protection | Security & Trust consolidates hardening, credentials, privilege controls, authenticated policy, manifests, integrity, revocation, [GTP](../trust-protocol/README.md) and [GSC-HP](security/hypervisor/README.md). | [S0–S7 evidence](README.md#security-stages-s0s7) for the relevant controls, custody and failure semantics. Qualify optional hardware support per device. |
| v0.6.0 · Boot & Power | [GCB](../clean-boot/README.md), Clean/Fast/Smart Boot, ACC, AutoBoot, energy, safeguards, monitoring and recovery. GCB Benchmark belongs to Monitor & Audit. | GCB-00–09, comparable clocks, phone functions preserved, qualified electrical and thermal controls, bounded service recovery and documented loss-of-power behavior. |
| v0.7.0 · Memory, Performance & Portability | [AMM](memory-performance/adaptive-memory/README.md), storage-backed expansion, ZRAM, CPU and I/O measurements, profile efficiency, and modular adapters. | AMM-01–23, security and durability measurements, supported storage and conditional live changes, separate evidence for each ROM/kernel/vendor/privilege combination. |
| v0.8.0 · Galaxy Server Manager | [Native GSM](../server-manager/README.md), complete integration with one authorized management API, including capacity, power, security, services and audit. Earlier API design may precede this integration. | G0–G5 by exact profile, independent app SemVer, versioned IPC compatibility and operator consent for writes. |

The [r3d snapshot evidence](../development-history/v0.3.0-r3d.md) describes the current reference. Linux 4.9 limits optional features, including Docker and the hypervisor proposals. Hardware, firmware and kernel qualification remains specific to each platform. There is no new version or tag associated with this planning document.

## Resumo em português

A v0.4.0 planeja GSC Core, runtime e rede. A v0.5.0 consolida segurança e confiança e investiga hypervisor. A v0.6.0 reúne boot, energia e recuperação de serviços. A v0.7.0 reúne memória, desempenho e portabilidade. A v0.8.0 integra o GSM nativo. G0–G5 e S0–S7 continuam válidos. Cada recurso exige evidência da plataforma e as operações no aparelho requerem autorização específica.
