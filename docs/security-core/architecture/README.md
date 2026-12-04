# GSC modular architecture

The consolidated design has three primary components. It describes future ownership and interfaces. The [r3d Development Snapshot](../../development-history/v0.3.0-r3d.md) supplies partial DS Full evidence.

| Component | Planned role |
| --- | --- |
| DS Full · Custom Kernel | Kernel infrastructure, hardware, resource controls and Linux execution. Preserve Samsung module compatibility and hardware safeguards. |
| GSC · Galaxy Security Core | Operational core for trust, configuration, runtime services, memory, startup, power, monitoring and recovery. |
| GSM · Galaxy Server Manager | Native ROM-integrated Android interface for authorized administration through GSC. |

## GSC subsystems

| Subsystem | Ownership |
| --- | --- |
| Core | Central daemon, Binder/AIDL, on-demand CLI and authenticated IPC. Owns tasks, events, concurrency, modular adapters, capability discovery, dependency management, lifecycle and authorization per operation. |
| Security & Trust | Hardening, identity, privileges, authentication, authorization, isolation, SELinux domains, minimal capabilities, credential protection, integrity, keys, GTP, hardware-backed controls, [Hypervisor Protection](../security/hypervisor/README.md) and qualified attestation. |
| Runtime & Network | Droidspaces, Alpine AArch64, OpenRC and BusyBox. Manages Linux environments, containers, namespaces, cgroups, CPU/memory limits, network isolation, SSH/SFTP, VPN and light service exposure. Docker and an on-demand Linux desktop are optional. |
| Boot & Power | [GCB](../../clean-boot/README.md), Clean Boot, Fast Boot and Smart Boot. Coordinates services, startup profiles, ACC, AutoBoot, charge limiting, thermal integration, energy management, operation with the screen off and recovery after power returns. |
| Memory & Performance | [AMM](../memory-performance/adaptive-memory/README.md), ZRAM, compression, internal and microSD-backed swap, hybrid expansion, conditional capacity changes, pressure management, LMKD/cgroups integration, CPU and I/O, wear, thrashing, performance profiles and efficiency. |
| Monitor & Audit | CPU, RAM, ZRAM, swap, storage, network, thermal, battery, process and service metrics. Owns GCB Benchmark, startup timing, performance history, logs, audits, security events and diagnostics. |
| Recovery | Service supervision, watchdogs, bounded restarts, degraded states, safe startup, incident evidence and contingency procedures. Device reboot, partition writes and firmware rollback require separate authorization. |
| Updates & Config | Central configuration, operating profiles, versioned policies, compatibility, signed manifests, version tracking, update checks, migrations, change control and traceability. Automatic checks and updates must respect operation authorization. |

The former Galaxy Server Core becomes GSC Core. GST and GTP belong to Security & Trust, with distinct policy, enforcement and key-custody boundaries. GCB belongs to Boot & Power, with Benchmark owned by Monitor & Audit. Power & Reliability responsibilities span Boot & Power and Recovery. Hypervisor Protection and AMM are research and qualification tracks of their respective subsystems.

Runtime & Network targets lightweight services. Constrain residency, CPU, memory, storage growth and service exposure on the 2 GB reference device. Keep NAS, external-storage service and heavy hosting outside the target workloads.

## Process boundaries

| Executable or library | Proposed responsibility |
| --- | --- |
| `gscd` | One central resident daemon with reviewed Android identity and SELinux domain. Coordinates policy decisions, state and typed operation dispatch. |
| `gscctl` | On-demand CLI using the same central management API as GSM. |
| `gsc-helper` | Isolated executor for approved operations that require a different privilege or failure boundary. Validate the operation and scope at the execution boundary. |
| `gsc-powerd` | Separate resident power service only if critical controls need a qualified independent boundary. |
| `libgsc` | Shared management contracts and common types. |
| `libgtp` | Internal trust protocol library with versioned interfaces and established cryptographic primitives. |
| GSM APK | Native Android UI that presents capabilities and requests authorized operations. |

Target one project daemon and up to one justified critical power service. Android services, BakaSU, ksud, Alpine, Docker, containerd, SSH and on-demand helpers remain outside that resident-daemon count. Preserve separate domains, processes or hardware boundaries wherever required for least privilege, custody, thermal/electrical safety, availability or recovery. Critical battery and temperature protection remains effective if `gscd` fails. Use scoped capabilities, reviewed SELinux interfaces and typed permissions for protected actions.

## Operation and data lifecycle

1. Discover capabilities with read-only probes first. Bind availability and qualification to exact device, ROM, vendor, kernel, privilege provider and adapter versions. Distinguish absent, blocked by permissions, unverified and failed.
2. Authenticate the caller at the IPC boundary and authorize the exact operation against current policy, resources and user consent. The UI, CLI and helpers share a versioned Binder/AIDL contract or a reviewed authenticated IPC path. Treat supplied identity and parameters as untrusted.
3. Admit or reject work through a bounded task queue. Serialize conflicting resources and keep the distinct accepted, running, completed and failed states. Report partial effects and recovery options. Cancellation is conditional on operation phase and reversibility.
4. Pass only required data to an isolated executor or adapter. Separate trust policy decisions, enforcement and secret custody. Keep CE secrets unavailable until unlock and qualify any Direct Boot dependency using minimal approved DE state.
5. Recheck observed state and record a sanitized audit event. Define safe restart, reconciliation and degraded behavior for interrupted work. Recovery of approved services follows bounded policy and respects device-level authorization.

GCB functions before GSC startup stay in firmware, kernel or Android Init. GTP and AMM use internal modules or scoped workers and have no administrative daemon of their own. The [GSM spec](../../server-manager/README.md) retains independent app versioning and G0–G5. The [GSC evidence stages](../README.md#security-stages-s0s7) apply with or without advanced virtualization.

## Resumo em português

DS Full fornece infraestrutura de kernel e hardware. O GSC centraliza administração e ciclo de vida em oito subsistemas com uma API. O GSM nativo consome essa API por operações autorizadas. A meta inicial é um daemon próprio e, se houver necessidade técnica, um serviço de energia separado. Executores isolados, domínios SELinux e custódia separada de segredos preservam as fronteiras de privilégio. GTP e GCB mantêm suas especificações. AMM, hypervisor, serviços e interfaces aguardam implementação e homologação.
