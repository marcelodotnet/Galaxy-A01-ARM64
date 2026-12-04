# Kernel optimization plan

GCB-03 evaluates the kernel startup path after instrumentation establishes useful milestones. The reference r3d kernel remains an experimental DS Full build with runtime qualification in progress.

## Investigation

Trace initialization ordering, probe latency, deferred probes, firmware loading and dependencies before proposing configuration or driver changes. Distinguish elapsed waits from CPU work and concurrent initialization. GCB-06 adds CPU scheduling, eMMC and I/O measurements under recorded battery and thermal conditions.

Any future change must retain stock Samsung module signatures, `MODULE_SIG_FORCE`, `MODVERSIONS`, applicable kABI layouts, Wi-Fi and required smartphone hardware. Recheck exact artifacts and recovery assumptions after changing a boot-critical component.

The current `use_compaction=false` mitigation remains applied. Its persistence and the kernel correction require separate runtime evidence before a future authorized change. This plan assigns no measured benefit to enabling compaction or removing kernel features.

## Evidence for a proposal

Record a source/configuration delta, expected affected stages, dependency analysis, repeatable timing comparison and hardware/security regression results. Preserve storage encryption and thermal/electrical controls. Link results to the [benchmark](BENCHMARK.md) and [acceptance](ACCEPTANCE.md) records.

## Resumo em português

O GCB-03 deve medir inicialização, drivers e dependências antes de propor alterações. Preservar módulos Samsung assinados, kABI, Wi-Fi, hardware e proteções. A compactação permanece desativada enquanto a correção aguarda homologação em runtime.
