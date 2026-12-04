# Smart Boot and service recovery

GCB Smart Boot is the planned GCB-07 coordination mode for approved service profiles. It should preserve a usable smartphone while starting lightweight microserver services or an on-demand Linux desktop according to their dependencies.

## Startup contract

Each service needs an owner, versioned capability requirements, privilege scope, readiness signal, resource budget and recovery action. Track requested, starting, waiting-for-dependency, ready, failed and stopped states with bounded progress reporting.

A DE policy may start explicitly qualified Direct Boot services. CE-dependent credentials require unlock. Network services wait for the selected interface and approved exposure policy. A service whose requirements are unavailable should provide a concrete reason for its blocked state.

Startup serialization must account for the Galaxy A01's limited RAM and eMMC. Service ordering, delay and concurrency limits need measurements. Preserve the [GSM](../server-manager/README.md) Core, Binder/AIDL, CLI and adapter boundaries when exposing controls.

## Reliability and power

Plan bounded restart attempts, backoff, watchdog ownership and operator-visible failure. Recovery after power loss must distinguish device power-on, Android boot, credential unlock, runtime readiness and application readiness. ACC, AutoBoot and charge limiting each require qualified hardware controls and separately authorized implementation.

The [security](../security-core/README.md), [trust](../trust-protocol/README.md) and [safety](SAFETY.md) plans govern credentials, authorized configuration, integrity and preservation.

## Resumo em português

O Smart Boot planeja iniciar serviços conforme dependências, memória, rede, privilégios e desbloqueio. Recuperação exige tentativas limitadas, backoff e resultado visível. AutoBoot e retorno da energia mantêm a exigência de desbloqueio para serviços com segredos CE.
