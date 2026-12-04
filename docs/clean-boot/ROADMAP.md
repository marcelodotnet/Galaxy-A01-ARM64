# GCB roadmap

GCB belongs to GSC Boot & Power in the [v0.6.0 milestone](../../ROADMAP.md). GSC Monitor & Audit manages Benchmark and GSC Recovery manages bounded failure recovery. The milestones below define planned investigations and evidence.

| Milestone | Scope | Required result |
| --- | --- | --- |
| GCB-00 | Instrumentation and baseline | Record clocks, triggers, artifacts, conditions and measured boot milestones. |
| GCB-01 | Two Samsung warnings | Investigate visual removal of the unlocked-bootloader and unofficial-software warnings, preserving truthful security state and the Samsung logo. |
| GCB-02 | Bootloader wait | Measure the interval before kernel startup and evaluate its cause through a separately authorized investigation. |
| GCB-03 | Kernel | Evaluate initialization, driver dependencies and configuration with Samsung module ABI and hardware preservation. |
| GCB-04 | Android Init and framework | Trace startup ordering and service readiness before changing dependencies. |
| GCB-05 | ART, AOT and Dexpreopt | Measure compilation state, startup latency, storage and memory costs. |
| GCB-06 | CPU, eMMC and I/O | Measure bottlenecks and evaluate bounded changes with power and storage evidence. |
| GCB-07 | Intelligent service startup | Qualify dependency-based startup, unlock handling and bounded recovery. |
| GCB-08 | Animation | Plan authorized visual customization while preserving the Samsung logo and truthful readiness measurements. |
| GCB-09 | Benchmark and qualification | Compare conditions, timing, hardware, security, energy and recovery evidence. |

Bootloader investigation is independent of kernel and Android performance optimization. Its unresolved questions may remain open while other qualified changes progress. The exploratory reduction target is 25%–40% under comparable conditions.

Power & Reliability also covers qualified ACC and AutoBoot integration, charge limiting, energy management, thermal protections, service recovery, watchdogs and recovery after power loss. Each control needs validated hardware semantics and a scoped recovery procedure.

## Resumo em português

A v0.6.0 reúne GCB e Power & Reliability no GSC. Os marcos GCB-00 a GCB-09 cobrem baseline, avisos Samsung, espera do bootloader, kernel, Android, ART, I/O, serviços, animação e homologação. Monitor & Audit administra Benchmark. A investigação do bootloader segue independente das otimizações de desempenho.
