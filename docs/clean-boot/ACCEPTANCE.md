# GCB acceptance plan

GCB qualification requires a recorded platform profile and the applicable [GSM G0–G5 gates](../server-manager/README.md#acceptance-criteria-g0g5). [GSC S0–S7](../security-core/README.md#security-stages-s0s7) remain independent evidence stages coordinated by GSC Security & Trust.

| Area | Required evidence |
| --- | --- |
| Measurement | Comparable triggers, explicit clock bases, artifact revisions, repeated runs, uncertainty and failed runs. |
| Performance | Reproducible improvement in the chosen milestone with measured CPU, RAM, storage and energy effects. |
| Smartphone | ARM64, usable interface, Enforcing, FBE/CE, Wi-Fi, graphics and itemized hardware evidence. Telephony requires SIM tests. |
| Startup integrity | Expected APEX, ART, service ordering and readiness, with no unexplained crash, boot loop or storage error in accessible evidence. |
| Service profiles | Qualified authorization, DE/CE handling, resource bounds, network exposure and readiness dependencies. |
| Power and recovery | Thermal/electrical controls preserved, bounded restart behavior and qualified recovery after failure or power loss. |
| Portability | Independent evidence for every supported ROM, kernel and privilege-provider combination. |
| Distribution | Reviewed corresponding source, manifests, licenses and separately authorized binaries. |

## Current qualification state

The r3d baseline confirms one successful B3 boot and preliminary smartphone operation. It records 28 loaded Samsung modules, Enforcing, FBE/DE/CE, Wi-Fi client connectivity and Adreno graphics. Observation reached 46 minutes 43 seconds of uptime with compaction disabled. Physical audio/camera/sensor testing, telephony, Bluetooth, sustained load, Doze, effective recovery, root security and container behavior remain open.

These results support continued runtime qualification. They leave GCB implementation, performance gains and final integrated qualification pending. Observe stability through recorded use and scoped tests. Publication has no arbitrary 24–72-hour waiting gate.

The exploratory 25%–40% reduction target needs an equivalent baseline and [benchmark](BENCHMARK.md) evidence. Track each optimization's result, preservation checks, unresolved issues and recovery scope in the development record.

## Resumo em português

A aceitação exige ganhos repetíveis com condições comparáveis, preservação funcional, segurança e recuperação. A r3d fornece um primeiro boot e homologação parcial. A meta exploratória de redução e a implementação do GCB aguardam evidências próprias, alinhadas aos marcos G0–G5 e S0–S7.
