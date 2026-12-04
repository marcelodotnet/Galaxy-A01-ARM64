# ART, AOT and Dexpreopt plan

GCB-05 evaluates compilation as part of startup and application readiness. Candidate work includes ART profiles, AOT decisions and build-time dexpreopt with exact ROM and package versions. Implementation remains pending.

## Evidence and comparisons

Record package version and location, primary ABI, effective compiler filter, compilation reason, profile availability, code artifact size and update state. Measure activity startup separately from usable application content. Include compilation CPU time, peak RAM, storage growth and thermal cost where accessible.

The r3d runtime record confirmed the Play Store primary ABI as ARM64 with `speed-profile` and reason `bg-dexopt`. Its earlier manual package compilation succeeded before the r3d boot. This establishes package state. A causal relationship between compilation and the measured boot time remains unverified.

Any future compilation experiment needs its own authorized scope and baseline. Preserve useful compiled state when measuring the existing installation. A package result cannot establish a benefit for global compilation.

## Build integration

Evaluate dexpreopt against the actual ART/APEX version, boot image and classpath, package signatures, profile provenance and update behavior. Locally supplied Google and Samsung inputs retain their redistribution restrictions. See [licensing](../../LICENSING.md), [benchmark](BENCHMARK.md) and [safety](SAFETY.md).

## Resumo em português

O GCB-05 avalia perfis ART, AOT e Dexpreopt com ABI, versão, armazenamento, RAM e custo térmico registrados. A Play Store já apresentou `speed-profile` em ARM64. A relação entre essa compilação e o tempo de boot permanece sem demonstração causal.
