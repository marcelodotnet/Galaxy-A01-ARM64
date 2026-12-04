# Android Init and framework optimization plan

GCB-04 investigates the Android path from Init to an interactive system and usable services. Record first-stage and second-stage Init, filesystem readiness, APEX activation, Zygote, System Server, Package Manager, unlock and service readiness.

## Dependency analysis

Trace effective service definitions and property triggers in the running platform. Check ordering, asynchronous work, blocking dependencies and retries. A service may be running before its public interface is ready. A visible launcher or a completed animation also needs separate functional evidence.

Evaluate deferred startup only for services whose dependencies and smartphone behavior have been demonstrated. Preserve the interface, Wi-Fi, audio, cameras, telephony, Google components, SELinux and FBE. CE-dependent services wait for unlock, while approved DE services follow Direct Boot policy.

## r3d starting point

The preliminary event record places Zygote preload around 26.0–30.2 seconds, System Server at 30.8 seconds, Package Manager around 31.8–36.0 seconds, screen enable at 42.4 seconds and animation completion at 50.4 seconds. These use Android event timing and must retain that time base in comparisons.

The [benchmark](BENCHMARK.md) also records external ADB and boot-complete milestones. Proposed changes need repeatable results under equivalent package, compilation, unlock and network conditions.

## Resumo em português

O GCB-04 investiga Init, APEX, Zygote, framework, desbloqueio e prontidão dos serviços. A baseline interna usa a base temporal dos eventos Android. Qualquer adiamento de serviços exige evidência de preservação das funções do smartphone e da separação DE/CE.
