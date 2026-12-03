# Galaxy Server Manager

Galaxy Server Manager is the planned ARM64 application for administering the project's light micro-server from the Android touchscreen and an administrative CLI. The Galaxy A01 SM-A015M/DS is the reference platform. This specification records the architecture and acceptance criteria. Application, daemon and adapter implementation remain pending.

The phone must retain its smartphone functions. Wi-Fi is mandatory for the project and must support reliable client connectivity before the server role is accepted. Services should continue while the screen is off and should have a documented recovery path after Android or a service restarts.

## Functional scope

| Area | Planned behavior |
| --- | --- |
| Device status | Show Android, kernel, vendor and app versions, uptime, RAM, storage, temperature, charging state and capability status when readable. |
| Operating profiles | Select smartphone, light-server and on-demand desktop workloads using capabilities available on the current platform. |
| Linux runtime | Start, stop and inspect a Linux environment, its resource use and its services. Droidspaces with Alpine AArch64 and OpenRC is the initial target. |
| Services | Manage explicitly configured SSH, VPN, DNS, DHCP, firewall, monitoring and automation services. Report dependencies, startup failure and exit status. |
| Network | Report IPv4/IPv6 connectivity, Wi-Fi association and reconnection state, routes and authorized service exposure. Apply network changes only through an approved adapter. |
| Desktop | Start and stop a lightweight Linux desktop on demand, with measured RAM use and verified input, graphics and audio support. |
| Power | Report the platform's charging and thermal interfaces. Offer a control only after its meaning and behavior have been validated on that device. |
| Diagnostics | Provide bounded logs and a sanitized capability report suitable for troubleshooting. Keep private identifiers and credentials out of exports. |
| Recovery | Report service failure, retain the last known configuration and expose a documented retry or recovery action. |

The intended workloads are light services on constrained hardware. RAM use, storage growth and service exposure must be measured on the 2 GB reference device. Docker, additional runtimes, ACC and AutoBoot are optional capabilities with their own acceptance tests.

The planned ROM integration preinstalls the app as a system package, with packaging, updates and administrative removal managed by the ROM integration. These procedures must be documented per ROM. The app's service lifecycle must be independent of whether an Activity is visible.

## Technical architecture

| Component | Responsibility |
| --- | --- |
| Android app | Planned Kotlin, Jetpack Compose and Material 3 interface. Presents state and requests typed operations. |
| Galaxy Server Core, `galaxyd` | Planned native daemon that validates authorization, owns privileged operations and calls platform adapters. |
| `galaxyctl` | Planned administrative CLI using the same service contract as the app, suitable for authorized ADB and local scripts. |
| Binder/AIDL contract | Versioned interface for capability queries, bounded operations, progress, cancellation and structured results. |
| Platform adapters | Isolate ROM, kernel, root, power, network and Linux-runtime behavior from generic application logic. |
| Platform profiles | Record verified device, ROM, kernel and vendor facts, expected interfaces and the evidence supporting their use. |

The UI process should contain no privileged execution logic. The core should expose explicit operations with validated parameters and operation-specific authorization. It should run in its own reviewed SELinux domain with Enforcing preserved.

The contract must distinguish an accepted request, work in progress, successful completion and failure. An operation result must identify partial effects and available recovery. Concurrent requests that would change the same runtime or network configuration must be serialized or rejected with an actionable result.

## Capability detection and adapters

Features are enabled from detected capabilities and recorded validation. A version string alone cannot establish that a kernel option, HAL, root operation or charging interface works.

Each capability report should include the component providing the capability, the platform revisions, the probe used, its result, the observation time and any permission required. Report supported, unsupported, unavailable through the current permissions, unverified and failed states distinctly. A configuration symbol or a successful probe is evidence for the property tested.

Initial discovery should use read-only probes. A probe that creates namespaces, interfaces, files, services or other state requires a separate authorized test. The interface must show when a capability still needs that test before enabling its controls.

| Adapter | Capabilities to determine |
| --- | --- |
| ROM | Android API and service availability, permissions, package integration and lifecycle behavior. |
| Kernel | Namespace and cgroup support, networking, filesystems and other interfaces required by the selected runtime. |
| Root | Availability, authorization result and the permitted operations of the selected root backend. |
| Power | Readable telemetry and separately validated control semantics, units, limits and error behavior. |
| Network | Wi-Fi modes, interface ownership, routing and firewall support, VPN integration and relevant RF limitations. |
| Linux runtime | Installed runtime and version, start/stop behavior, isolation, resource controls, networking and service management. |

Profiles carry hardware-specific knowledge. Generic code must avoid hardcoded partition names, sysfs nodes or assumptions about a particular vendor implementation. Profile selection must be checked against the running platform and the result of capability detection.

## Portability and compatibility

Other ARM64 ROMs are future adapter targets. Examples include crDroid, LineageOS, Evolution X, PixelOS, Project Elixir and AOSP/TrebleDroid-based systems. Compatibility must be established for the exact ROM, Android release, vendor and device combination.

The architecture must accommodate non-GKI and GKI kernels and different kernel families, including the reference Linux 4.9 and possible 4.14/4.19, 5.4/5.10/5.15 and 6.x targets. These families are design targets. Each adapter must account for the interfaces actually present, including cgroup variants and backports.

Root is provided through an adapter. The design must support replacing a root backend without coupling the UI or runtime abstraction to that implementation. Use one root mechanism at a time. A ROM-provided privileged service is another possible integration, subject to its own authorization and policy review.

A failed optional adapter must produce an unavailable feature with a reason. The rest of the application may continue when its own dependencies are satisfied. Missing or unreliable Wi-Fi blocks acceptance of the project as a connected light server.

## Security, data and operating limits

- Preserve SELinux Enforcing and use a reviewed policy for the core and each runtime. Do not treat a broad root domain as a least-privilege service boundary.
- Authorize callers and validate operation parameters in the privileged core. Keep arbitrary root shell execution outside the public application interface.
- Keep credentials in a platform-appropriate private store. Sanitize exported logs and capability reports before sharing them.
- Expose services only on the networks and interfaces selected by the operator. Verify isolation and firewall behavior for each runtime.
- Preserve electrical, thermal and RF protection thresholds. A charging control requires verified semantics on the current hardware.
- Treat RF/SAR validation separately from Wi-Fi association, RSSI or throughput. Record mode-specific limits, including hotspot coexistence with voice calls.
- Give maintenance and recovery actions explicit scope. Publishing this specification does not authorize partition operations or changes to an installed system.

## Versioning

Galaxy Server Manager uses Semantic Versioning independently of ROM, kernel and vendor releases. The app, core, CLI and adapter versions must be recorded in the capability report. The release manifest must identify supported interface versions and the tested combinations.

Changes to the Binder/AIDL contract require compatibility handling for older callers or an explicit incompatible-version result. A ROM release must identify the application components it includes. An app update requires validation against its supported platform profiles.

There is no application release assigned by this specification. Implementation milestones and test results will establish the first version.

## Acceptance criteria G0–G5

The gates below organize future evidence. Passing a gate requires a record of the tested component versions, configuration, procedure, results and limitations. The [project roadmap](../../ROADMAP.md) tracks platform progress.

| Gate | Required evidence |
| --- | --- |
| G0 — Offline build | Traceable sources and inputs, reproducible build checks, artifact hashes and relevant automated tests. Review module signatures, versions, dependencies and ABI when a kernel or vendor changes. |
| G1 — Installation and recovery | Authorized installation passes identity and preservation checks, integrity verification and the documented recovery procedure. Interruption handling is tested within its stated scope. |
| G2 — Smartphone core | ARM64 boot completes with Enforcing and CE storage available. Wi-Fi, graphics and the required smartphone hardware have itemized runtime evidence, including telephony with SIMs. |
| G3 — Stability | Repeatable boots, screen-off connectivity, Doze, reconnection, memory and storage behavior, charging and thermal observations. Run 24-hour and then 72-hour observation where required for sustained service. |
| G4 — Light server | Linux runtime isolation, cgroup limits, IPv4/IPv6 networking, service lifecycle, administrative access and recovery after restart are demonstrated on the reference platform. |
| G5 — Optional features | Each optional runtime, Docker, charging controller, AutoBoot or additional integration passes its own prerequisites and functional tests. Record failures per feature. |

Wi-Fi belongs to G2 for function, G3 for sustained connectivity and G4 for server traffic. Any added radio mode requires its own functional and RF assessment. These gates do not assign certification or test results to the current implementation.

The platform evidence for the v0.2.0 baseline is recorded in the [hardware and Google Apps validation record](../v0.2.0-hardware-gapps.md). The [technical context](../../CONTEXTO_PROJETO.md) records the reference device and recovery constraints.
