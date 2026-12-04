# GCB architecture

GCB is the planned startup workstream within GSC Boot & Power. Measure the boot path in its owning layer and coordinate services through GSC after it starts. Each optimization needs a named platform profile, an evidence-backed dependency and a reversible application procedure. Galaxy A01 is the reference platform.

| Layer | Planned responsibility |
| --- | --- |
| Measurement | GSC Monitor & Audit owns GCB Benchmark, including external milestones, kernel/Android events, resources and provenance with explicit time bases. |
| Boot path | Evaluate kernel, ramdisk, Android Init, APEX, framework and ART dependencies. |
| Service coordination | Start authorized microserver and desktop workloads when network, storage and privilege requirements are ready. |
| Power and reliability | Boot & Power integrates qualified ACC, AutoBoot, charge limiting and thermal observations. Recovery owns service restarts and watchdog behavior. |
| Management | GSC Core exposes status and approved actions through Binder/AIDL and CLI. GSM is an authorized client. |

GCB must share the [GSM capability model](../server-manager/README.md) so unavailable interfaces and unqualified operations have explicit results. Profiles identify exact ROM, vendor, kernel, privilege provider and configuration revisions. Portability requires independent validation for each combination.

## Lifecycle and data

Minimal Device Encrypted (DE) startup policy may describe approved Direct Boot services. Credential Encrypted (CE) credentials become usable after unlock. Smart Boot waits for dependencies, records failure and applies bounded recovery. Startup intent, an accepted request, service readiness and successful application startup are separate observable milestones.

[GSC Security & Trust](../security-core/README.md) governs authorization and secret handling, with [GTP](../trust-protocol/README.md) supplying planned integrity and manifest interfaces. Keep pre-GSC functions in firmware, kernel or Android Init. Protect critical battery and thermal functions independently of the central daemon.

## Resumo em português

A arquitetura planejada reúne medição em Monitor & Audit, coordenação de energia em Boot & Power e recuperação em Recovery. GSC Core fornece Binder/AIDL e CLI. GSM consome as capacidades. Serviços com segredos CE aguardam o desbloqueio. Cada perfil ROM/kernel/provedor de privilégios exige homologação própria.
