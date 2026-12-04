# GCB benchmark and initial baseline

GCB-00 records instrumentation and baseline evidence. GCB-09 compares qualified changes. The table preserves a single preliminary r3d boot observed on 3 December 2026. It supplies planning evidence and requires repeated measurements before performance claims.

## Distinct time bases

External elapsed time starts at the observed departure of ADB recovery after the authorized normal reboot. Kernel uptime starts later. Android boot-progress events use their reported internal elapsed time. Log wall-clock timestamps changed during startup. Retain all clock labels and polling uncertainty.

| Milestone | Measured value | Time base |
| --- | --- | --- |
| Android ADB shell available | 52.7 s | External elapsed from recovery departure |
| Kernel uptime at first shell | 33.95 s | Kernel uptime sampled after reconnection |
| `sys.boot_completed=1` observed | 71.0 s | External elapsed from recovery departure |
| Kernel uptime at completed-boot sample | 52.0 s | Kernel uptime |
| First-stage to second-stage Init | 3.302 s | Difference within initial log clock |
| APEXd ready after first-stage Init | Approximately 21.5 s | Difference within initial log clock |
| Zygote preload | Approximately 26.0–30.2 s | Android boot-progress event time |
| System Server run | 30.8 s | Android boot-progress event time |
| Package Manager | Approximately 31.8–36.0 s | Android boot-progress event time |
| Activity Manager ready | 39.9 s | Android boot-progress event time |
| Screen enable | 42.4 s | Android boot-progress event time |
| Boot animation completed | 50.4 s | Android event time |

The record also identified 39 active APEX packages, including ART and tethering. `ro.boottime.*` values were absent in permitted queries, and bootstat metrics were unavailable. The monitor observed a brief ADB interruption with continuous boot identity.

## Observable intervals and uncertainty

The difference between external reconnection and sampled kernel uptime suggests approximately 19 seconds before the kernel clock, including polling and command latency. Package Manager spans approximately 4.2 seconds, and screen enable precedes animation completion by about 8 seconds. These intervals can overlap other work. They do not establish a service-specific cause or dexopt cost on the critical path.

For each future run, record artifact hashes and revisions, trigger, clock definitions, sampling interval, warm/cold state, storage and CE state, package/update/ART state, battery/charging, temperature, Wi-Fi and background workload. Report multiple comparable runs, spread and failures alongside any aggregate. Measure usable UI and service content separately.

The exploratory reduction target is 25%–40% against an equivalent measured baseline. Apply the [acceptance criteria](ACCEPTANCE.md) before accepting an optimization. The [development history](../development-history/README.md) holds the snapshot context.

## Resumo em português

A baseline preliminar r3d mediu ADB em 52,7 s e boot completo em 71,0 s pela referência externa. Eventos internos e uptime usam outras bases temporais. Comparações futuras devem preservar condições, repetibilidade e incerteza, com prontidão funcional e regressões registradas.
