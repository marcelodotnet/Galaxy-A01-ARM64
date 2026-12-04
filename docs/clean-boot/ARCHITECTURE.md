# GCB architecture

GCB is a planned measurement, decision and startup coordination layer. Each optimization needs a named platform profile, an evidence-backed dependency and a reversible application procedure. The Galaxy A01 is the initial reference platform.

| Layer | Planned responsibility |
| --- | --- |
| Measurement | Record external milestones, kernel/Android events, resources and provenance with an explicit time base. |
| Boot path | Evaluate kernel, ramdisk, Android Init, APEX, framework and ART dependencies. |
| Service coordination | Start authorized microserver and desktop workloads when network, storage and privilege requirements are ready. |
| Power and reliability | Integrate qualified ACC, AutoBoot, charge limiting, thermal observations, service recovery and watchdog behavior. |
| Management | Expose status and approved actions through Galaxy Server Core, Binder/AIDL, CLI and GSM adapters. |

GCB must share the [GSM capability model](../server-manager/README.md) so unavailable interfaces and unqualified operations have explicit results. Profiles identify exact ROM, vendor, kernel, privilege provider and configuration revisions. Portability requires independent validation for each combination.

## Lifecycle and data

Minimal Device Encrypted (DE) startup policy may describe approved Direct Boot services. Credential Encrypted (CE) credentials become usable after unlock. Smart Boot waits for dependencies, records failure and applies bounded recovery. Startup intent, an accepted request, service readiness and successful application startup are separate observable milestones.

The [GSC plan](../security-core/README.md) governs authorization and secret handling. [GTP](../trust-protocol/README.md) governs proposed integrity and manifest interfaces. Their future GST integration preserves these component boundaries.

## Resumo em português

A arquitetura planejada reúne medição, análise do boot, coordenação de serviços e energia. Core, Binder/AIDL, CLI e adaptadores do GSM compartilham detecção de capacidades. Serviços com segredos CE aguardam o desbloqueio. Cada perfil ROM/kernel/provedor de privilégios exige homologação própria.
