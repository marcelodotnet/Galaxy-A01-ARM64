# Galaxy Server Manager

Galaxy Server Manager (GSM) is the planned native ARM64 application for administering the smartphone and lightweight microserver through the authorized GSC API. The on-demand CLI is another client of that API. The Galaxy A01 SM-A015M/DS is the reference platform. The [roadmap](../../ROADMAP.md) schedules full GSM integration in v0.8.0, with earlier API planning possible. Application, daemon and adapter implementation remain pending. App versioning stays independent of the ROM.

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
| Memory and performance | Show physical RAM, ZRAM, active and pending expansion, origin, pressure and applicable performance profiles. Request configuration changes through GSC. |
| Security and updates | Show qualified trust state, permission decisions and authorized updates. Present scoped approval, configuration history and sanitized audit. |

The intended workloads are light services on constrained hardware. RAM use, storage growth and service exposure must be measured on the 2 GB reference device. Docker, additional runtimes, ACC and AutoBoot are optional capabilities with their own acceptance tests.

The planned ROM integration preinstalls the app as a system package, with packaging, updates and administrative removal managed by the ROM integration. Conventional Android uninstall is intended to be unavailable for the ROM-integrated package. Root and recovery can still bypass packaging restrictions; this is not an administrative security boundary. Packaging, updates and removal procedures must be documented per ROM. The app's service lifecycle must be independent of whether an Activity is visible.

## Interface and service plan

All features in this section are planned. Navigation comprises Home, Server, Network, System and More, with a dashboard and guided initial configuration. Planned tools include a terminal, configuration editor, service management, notifications, widgets and Quick Settings Tiles, with light/dark themes and Portuguese/English localization. The terminal is an explicitly authorized administrative session with a defined identity and audit boundary; it must not become a generic arbitrary-root-shell endpoint in the app contract.

Initial integration targets are Droidspaces, Alpine Linux AArch64, OpenRC and BusyBox. Administrative SSH/SFTP, Tailscale and WireGuard need explicit network and credential configuration. Docker requires separate technical qualification on each kernel. ACC and AutoBoot are optional; charge limiting and genuine charging bypass are exposed only when hardware support and control semantics are demonstrated.

Planned management covers CPU, memory, ZRAM, battery, charging, temperature, storage, IPv4/IPv6, firewall, Linux services, watchdogs, automation, logs, configuration backups and recovery. Readable telemetry grants observation only. Each write operation needs a qualified adapter, an operator-authorized scope and a recovery action.

**RAM expansion.** Settings > Memory and performance > RAM expansion (Configurações > Memória e desempenho > Expansão de RAM) shows a discrete 1 GB slider with zero labeled Desligado in Portuguese. Display physical RAM and ZRAM separately, selectable and effectively active capacities, backend, pending state and reasons for any limit. GSC supplies available positions and determines whether a live change is supported. Moving the slider changes the proposed selection. Apply requires explicit confirmation and any reboot requires its own approval. The [AMM interface sketch](../security-core/memory-performance/adaptive-memory/README.md) specifies media selection and state reporting.

Prioritize AdGuard Home, Unbound, dnsmasq, Kea DHCP, radvd, Chrony, Nginx, Mosquitto, scripts/webhooks, small applications, SQLite, monitoring and network services. DHCP and Router Advertisement require explicit authorized configuration for the affected network. RAID, NAS, Nextcloud, Kubernetes, heavy databases, media servers and large application hosting are outside the central workload goals.

## Resource budgets and startup

Before enabling a profile, measure idle and peak app/daemon/runtime RSS, CPU, storage growth, service memory and thermal behavior against the 2 GB reference device. Publish budgets per qualified profile; no unmeasured numerical budget is claimed here. Limit log retention, concurrent tasks and background polling, and reject a workload whose measured headroom is insufficient.

Keep Device Encrypted (DE) boot configuration minimal and free of Credential Encrypted (CE) secrets. Only explicitly qualified Direct Boot services may start before unlock. CE-dependent services wait for unlock and report their blocked state. Startup, restart/backoff and watchdog actions must be bounded and must preserve FBE. AutoBoot does not authorize bypassing credential unlock.

## Technical architecture

| Component | Responsibility |
| --- | --- |
| Android app | Planned Kotlin, Jetpack Compose, Material 3 and Material You interface. Presents state and requests typed operations. |
| GSC Core, `gscd` | Planned central daemon that validates authorization, coordinates typed operations and calls platform adapters or isolated executors. It absorbs the former Galaxy Server Core role. |
| `gscctl` | Planned on-demand administrative CLI using the same service contract as the app, suitable for authorized ADB and local scripts. |
| Binder/AIDL contract | Versioned interface for capability queries, bounded operations, progress, cancellation and structured results. |
| Platform adapters | Isolate ROM, kernel, root, power, network and Linux-runtime behavior from generic application logic. |
| Platform profiles | Record verified device, ROM, kernel and vendor facts, expected interfaces and the evidence supporting their use. |

The UI uses the GSC API with scoped privileges and contains no privileged execution logic. GSC Core exposes explicit operations with validated parameters and operation-specific authorization. GSC runs in a reviewed SELinux domain and delegates only necessary work to separately constrained helpers, while preserving Enforcing.

The contract must distinguish an accepted request, work in progress, successful completion and failure. An operation result must identify partial effects and available recovery. Concurrent requests that would change the same runtime or network configuration must be serialized or rejected with an actionable result.

## Capability detection and adapters

Features are enabled from detected capabilities and recorded validation. A version string alone cannot establish that a kernel option, HAL, root operation or charging interface works.

Each capability report should include the component providing the capability, the platform revisions, the probe used, its result, the observation time and any permission required. Report supported, unsupported, unavailable through the current permissions, unverified and failed states distinctly. A configuration symbol or a successful probe is evidence for the property tested.

Initial discovery should use read-only probes. A probe that creates namespaces, interfaces, files, services or other state requires a separate authorized test. The interface must show when a capability still needs that test before enabling its controls.

| Adapter | Capabilities to determine |
| --- | --- |
| RomAdapter | Android services, package integration, permissions and lifecycle. |
| KernelAdapter | Namespaces, cgroups, filesystems, backports and supported interfaces. |
| PrivilegeAdapter | Provider availability, caller authorization results and permitted operations of the selected privilege backend. |
| RuntimeAdapter | Installed runtime/version, start/stop, isolation, resources, networking and service management. |
| InitAdapter | Android/OpenRC service ownership, startup ordering and restart behavior. |
| NetworkAdapter | Wi-Fi modes, interface ownership, routes, firewall, VPN integration and mode-specific RF limitations. |
| HardwareAdapter | Device/HAL facts and separately qualified hardware functions. |
| EnergyAdapter | Readable telemetry and validated controls, units, thermal/charging limits and error behavior. |
| BootAdapter | Boot state, Direct Boot dependencies and authorized recovery integration. |
| DockerAdapter | Docker prerequisites, daemon isolation and limits, only after qualification. |
| DesktopAdapter | On-demand display, input, graphics, audio and resource prerequisites. |
| Memory backend capabilities | Discovered by GSC Memory & Performance from platform and media evidence, including RAM, ZRAM, internal/microSD limits, encryption and safe live reconfiguration. GSM consumes the result through the GSC contract. |

Profiles carry hardware-specific knowledge. Generic code must avoid hardcoded partition names, sysfs nodes or assumptions about a particular vendor implementation. Profile selection must be checked against the running platform and the result of capability detection.

## Portability and compatibility

Other ARM64 ROMs are future adapter targets. The reference is crDroid ARM64. Future examples include LineageOS, LineageOS Light, Evolution X, PixelOS, Project Elixir and AOSP/TrebleDroid-based systems. Compatibility must be established for the exact ROM, Android release, vendor and device combination.

The architecture must accommodate non-GKI and GKI kernels and different kernel families, including the reference Linux 4.9 and possible 4.14/4.19, 5.4/5.10/5.15 and 6.x targets. These families are portability targets, not promises to upgrade the Galaxy A01 kernel. Each adapter must account for the interfaces actually present, including cgroup variants and backports.

Root is provided through an adapter. The design must support replacing a root backend without coupling the UI or runtime abstraction to that implementation. BakaSU is the development reference; KernelSU, Magisk, APatch and restricted native privileged services are future alternatives requiring separate qualification. Use one root mechanism at a time. A ROM-provided privileged service is another possible integration, subject to its own authorization and policy review.

A failed optional adapter must produce an unavailable feature with a reason. The rest of the application may continue when its own dependencies are satisfied. Missing or unreliable Wi-Fi blocks acceptance of the project as a connected light server.

The compatibility matrix must identify each device profile, ROM/Android/vendor revision, kernel/configuration, privilege provider, adapter version, tested capability, evidence and qualification state. Deny operations that lack required qualification. ARM64 and Wi-Fi remain mandatory project requirements. App versioning and contracts remain independent of a particular ROM or root implementation.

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
| G3 — Stability | Repeatable boots, screen-off connectivity, Doze, reconnection, memory and storage behavior, charging and thermal observations. Assess stability during normal use and preserve observed uptime and failures. Publication has no mandatory 24–72-hour waiting period; functional and security checks still apply. Historical test records remain in the development chronology. |
| G4 — Light server | Linux runtime isolation, cgroup limits, IPv4/IPv6 networking, service lifecycle, administrative access and recovery after restart are demonstrated on the reference platform. |
| G5 — Optional features | Each optional runtime, Docker, charging controller, AutoBoot or additional integration passes its own prerequisites and functional tests. Record failures per feature. |

Wi-Fi belongs to G2 for function, G3 for sustained connectivity and G4 for server traffic. Any added radio mode requires its own functional and RF assessment. These gates do not assign certification or test results to the current implementation.

The platform evidence for the v0.2.0 baseline is recorded in the [hardware and Google Apps validation record](../v0.2.0-hardware-gapps.md). The [r3d record](../development-history/v0.3.0-r3d.md) adds partial B3 runtime evidence with that super preserved. Each gate retains its own required tests. The [technical context](../../CONTEXTO_PROJETO.md) records the reference device and recovery constraints.

## Related plans and chronology

[GSC Security & Trust](../security-core/README.md) incorporates GST and the [Galaxy Trust Protocol](../trust-protocol/README.md), preserving qualified manifest, compatibility and revocation decisions and the S0–S7 stages. GSC's [modular architecture](../security-core/architecture/README.md) defines its eight subsystems. The [development chronology](../development-history/README.md) preserves earlier decisions and test history.

[GSC Boot & Power](../clean-boot/README.md) provides the startup and energy evidence consumed by BootAdapter, InitAdapter and EnergyAdapter. GCB Smart Boot preserves DE/CE boundaries and scoped authorization for service actions. Device reboots require separate authorization.

## Planejamento em português

O GSM integra a ROM na v0.8.0 e usa as APIs autorizadas do GSC para administrar serviços, rede, containers, segurança, energia, inicialização, expansão de RAM, desempenho, diagnóstico, auditoria, atualizações e configurações. O GSC concentra a operação em `gscd`, Binder/AIDL, `gscctl` e adaptadores. O aplicativo mantém versionamento próprio e os gates G0–G5. A r3d fornece evidências parciais do B3. Integração e homologação do GSM ainda são planejadas.
