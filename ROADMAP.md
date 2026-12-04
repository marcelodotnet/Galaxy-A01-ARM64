# Roadmap

The project targets the Samsung Galaxy A01 SM-A015M/DS. Milestones describe evidence required to advance. See the [technical context](CONTEXTO_PROJETO.md) for the stock baseline and detailed acceptance matrix.

## Official version sequence

| Version | Name | State and evidence |
| --- | --- | --- |
| v0.0.1 | Project Foundation | Published repository, bilingual documentation, licensing and offline checks. |
| v0.1.0 | ARM64 Bring-up | First ARM64 boot and one normal reboot observed. Hardware and recovery coverage remain itemized. |
| v0.2.0 | Google Play & Stability | Functional Google sign-in and Play Store, partial hardware qualification and temporary compaction mitigation. |
| v0.3.0 | DS Full | The r3c historical snapshot remains traceable. The r3d Development Snapshot records one B3 boot and partial runtime evidence. Final qualification remains open. |
| v0.4.0 | GSC — Runtime & Network | Planned GSC Core, Linux environments and lightweight network services. |
| v0.5.0 | GSC — Security, Trust & Hypervisor Protection | Planned GTP integration, S0–S7 evidence and hardware protection research. |
| v0.6.0 | GSC — Boot & Power | Planned GCB, monitoring, energy and service recovery. |
| v0.7.0 | GSC — Memory, Performance & Portability | Planned AMM and measured optimization across qualified platform combinations. |
| v0.8.0 | Galaxy Server Manager | Planned native GSC interface and final major integration before the Release Candidate. |
| v0.9.0 | Release Candidate | Planned integrated qualification and authorized experimental distribution. |
| v1.0.0 | Stable Release | Planned qualified ARM64 smartphone and integrated microserver with native GSM. |

Version names describe the approved sequence. Each future phase remains planning until its evidence record establishes implementation. Fundamental security applies throughout. Development checkpoints can be qualified through offline evidence where appropriate. Every physical deployment requires specific authorization.

## Version scope and exit criteria

### v0.3.0 — DS Full

The [r3d evidence record](docs/development-history/v0.3.0-r3d.md) records the authorized boot-only deployment, full readback and first Android boot while preserving the v0.2.0 super. ARM64, Enforcing, FBE/DE/CE, 28/28 Samsung modules, client Wi-Fi and Adreno 505 rendering were observed. The DS Full milestone includes the custom kernel, BakaSU, cgroups, namespaces, OverlayFS and Linux infrastructure. Keep compaction disabled. Complete hardware, RF/SAR, module compatibility, root security, runtime isolation, stability and recovery qualification before declaring the final v0.3.0 qualified.

### v0.4.0 — GSC Runtime & Network

Establish [GSC Core](docs/security-core/architecture/README.md) with authenticated operations, resource management, adapters and bounded task and service lifecycle. Qualify Droidspaces, Alpine Linux AArch64, OpenRC, BusyBox, SSH/SFTP, VPN and lightweight network services, with a Linux desktop on demand. Docker is optional and requires a separate versioned compatibility test on Linux 4.9 and the actual cgroup setup. Measure isolation, startup/shutdown, service restart, networking and memory budgets. Preserve the smartphone role and keep NAS, external-storage service and heavy hosting outside the workload scope.

### v0.5.0 — GSC Security, Trust & Hypervisor Protection

[GSC Security & Trust](docs/security-core/README.md) incorporates the former GST scope and the [Galaxy Trust Protocol](docs/trust-protocol/README.md). Consolidate hardening, isolation, privilege control, encryption, credentials, authentication, signed manifests, integrity, auditing and revocation. [GSC-HP](docs/security-core/security/hypervisor/README.md) investigates and qualifies hardware-backed protections where available. Advanced hypervisor features are optional and device-dependent. Preserve [S0–S7](docs/security-core/README.md#security-stages-s0s7) and operation-specific authorization across all versions.

### v0.6.0 — GSC Boot & Power

[Galaxy Clean Boot](docs/clean-boot/README.md) belongs to GSC Boot & Power. Plan Clean Boot, Fast Boot and Smart Boot alongside ACC, AutoBoot, charge limiting, energy management and thermal safeguards. GSC Monitor & Audit owns Benchmark. Recovery owns bounded service recovery and watchdogs, coordinated with Boot & Power when power returns. Each hardware control and recovery action needs evidence for the actual device.

| Milestone | Planned evidence |
| --- | --- |
| GCB-00 | Instrumentation and a baseline with explicit internal and external time origins. |
| GCB-01 | Investigate the two Samsung warnings and their visual presentation while reporting the actual security state accurately. |
| GCB-02 | Investigate the bootloader wait independently of Android and kernel optimization. |
| GCB-03 | Measure and optimize kernel initialization. |
| GCB-04 | Measure and optimize Android Init and framework startup. |
| GCB-05 | Evaluate ART, AOT and Dexpreopt with reproducible inputs and preserved compatibility. |
| GCB-06 | Measure CPU, eMMC and I/O effects. |
| GCB-07 | Qualify intelligent service startup and CE/DE dependencies. |
| GCB-08 | Personalize the boot animation while preserving the Samsung logo. |
| GCB-09 | Benchmark and qualify the resulting startup and recovery behavior. |

The exploratory target is a 25%–40% reduction from a comparable measured boot baseline. Investigate visual removal of the unlocked-bootloader and unofficial-software warnings while accurately reporting security state, retaining integrity checks and preserving the Samsung logo and recovery. Bootloader relock is outside this plan. Snapdragon 439 firmware requires device-specific evidence. Bootloader research remains independent of other performance investigations.

The r3d preliminary baseline records ADB available at 52.7 s and `sys.boot_completed=1` at 71.0 s after the recovery ADB disconnect. Kernel uptime at those observations was 33.95 s and 52.0 s. Android event timestamps provide additional startup markers. Preserve each time origin and measurement conditions when comparing results. See the [benchmark plan](docs/clean-boot/BENCHMARK.md).

### v0.7.0 — GSC Memory, Performance & Portability

[AMM](docs/security-core/memory-performance/adaptive-memory/README.md) prioritizes RAM and ZRAM, and evaluates qualified encrypted expansion in internal storage, on microSD, or across both. Plan capacity changes at runtime only where safe and supported. Measure memory pressure, CPU, I/O, storage wear, energy and Linux service behavior before optimization. Use performance profiles and modular adapters for ROMs, kernel families and privilege providers. Qualify every exact device/ROM/vendor/kernel/provider combination independently.

### v0.8.0 — Galaxy Server Manager — GSM

Integrate the native ROM application as the last major stage before the Release Candidate. The planned system package has no conventional Android uninstall option. GSC owns the central daemon, versioned Binder/AIDL contract, CLI, adapters, monitoring, auditing and permission management. GSM administers qualified GSC subsystems, including memory, security, energy, boot and the microserver. The app retains its own version and dynamically detects capabilities. API planning may begin earlier. Preserve [G0–G5](docs/server-manager/README.md#acceptance-criteria-g0g5).

### v0.9.0 — Release Candidate

Qualify the integrated system through regression, security, stability, hardware, recovery and distribution checks. Experimental distribution requires explicit authorization and licensing review of the exact artifacts.

### v1.0.0 — Stable Release

A qualified ARM64 smartphone and integrated microserver with consolidated GSC and native GSM, documented functionality, security and efficiency evidence, maintenance and recovery procedures, and authorized stable distribution.

## Histórico e sequência em português

A sequência aprovada é v0.0.1 Project Foundation, v0.1.0 ARM64 Bring-up, v0.2.0 Google Play & Stability, v0.3.0 DS Full, v0.4.0 GSC — Runtime & Network, v0.5.0 GSC — Security, Trust & Hypervisor Protection, v0.6.0 GSC — Boot & Power, v0.7.0 GSC — Memory, Performance & Portability, v0.8.0 Galaxy Server Manager, v0.9.0 Release Candidate e v1.0.0 Stable Release. As fases futuras são planejamento. A r3d registra evidências parciais do primeiro boot e preserva a r3c histórica. G0–G5 e S0–S7 continuam sendo critérios de evidência. A redução de 25%–40% no boot é uma meta exploratória sujeita a medições comparáveis.

## Historical evidence

### Historical milestone criteria from r3c

The following table preserves the r3c planning and acceptance record. Its deployment status describes that historical snapshot. The official sequence and current r3d evidence above govern the present state.

| Milestone | Status | Exit criteria |
| --- | --- | --- |
| Repository foundation (v0.0.1) | Implemented | Bilingual documentation, licensing, reproducible repository checks, and review of the exact files intended for publication |
| Offline stock baseline | Verified offline | Verify tool sources and versions, inspect a working copy of the stock dynamic partitions, and document a sanitized partition and compatibility inventory |
| Recovery readiness | GPT and seven active backups verified; clean-install rollback drafted | Preserve the complete stock recovery set, GPT, independent critical backups, and rollback. The operator explicitly authorized installation, formatting and reboot while accepting the inconclusive battery risk. Boot/super and clean userdata/metadata were applied; critical partitions and both GPT copies matched their baseline through the first return to recovery on 30 November. Reinstallation on 1 December preserved the current baseline of 15 critical partitions and both GPT copies before reboot; five historical critical-partition deltas were already present and their current copies were preserved. Restoration remains untested. |
| ARM64 donor and vendor | Candidate inspected | Identify a traceable donor for the exact model and evaluate ABI, HALs, VINTF, SELinux, AVB, and measured partition sizes |
| Android ARM64 bring-up (v0.1.0) | First boot and one normal reboot verified | Demonstrate 64-bit Android userspace and repeatable boots, then test telephony, hardware, and SELinux before comparing ROMs or adding Google Play |
| Stability, hardware and Google Play (v0.2.0) | Running on the reference A01 with partial validation | Record remaining hardware/telephony, certification and security limitations; observe stability during normal use with compaction disabled |
| v0.3.0-r3c Development Snapshot | Offline experimental baseline; not deployed | Publish reviewed sources, patches, tools and sanitized evidence; runtime and RF/SAR qualification remain open |
| v0.3.0-r3d | Claude development in progress | Separate evolving work from the frozen r3c snapshot |
| v0.3.0 final / DS Full | Future milestone | Independently satisfy applicable installation, runtime, security and recovery criteria before an authorized release |
| Kernel and native Linux services | Planned runtime qualification | Verify DS Full cgroups and namespace behavior, Droidspaces, Alpine AArch64/OpenRC, SSH/SFTP and service lifecycle |
| Linux desktop and sustained operation | Pending | Test on-demand graphics and input, screen-off services, memory, recovery after power loss, thermal behavior, and network isolation |
| Galaxy Server Manager | Specification | Qualify the Galaxy A01 reference profile through G0–G5 as applicable, with Wi-Fi required, then qualify additional ROM, kernel, and root-provider combinations independently |

### Earlier bring-up observations

The following paragraphs preserve earlier observations, including previously planned 24-hour testing. They do not establish current release waiting requirements. See the canonical [development chronology](docs/development-history/README.md) for the consolidated sequence and evidence.

The corrected crDroid 10.13 image preserves the stock signed modules, kernel, DTB and physical geometry. Full host `checkvintf` returned `COMPATIBLE` against the final images and real APEX payloads. The policy now denies PHH permission to disable Enforcing; strict cross-version assertions remain disclosed. The authorized clean installation retained the exact active flags-3 vbmeta, with verification disabled temporarily. Boot/super full readback, both LP slots, F2FS encrypt and clean metadata ext4 checks passed. Legacy personal data were discarded as authorized. The first reboot loaded recovery directly; logs were captured and installed images remained identical. The second explicit normal reboot was monitored for approximately 12 minutes without ADB returning; at that point the screen had not been reported. At the end of 30 November, Android boot, runtime ARM64 and Enforcing were unconfirmed. At that point, ICE/FBE, GPU acceleration, telephony and other hardware still awaited runtime evidence. Play Integrity, Docker, and unattended operation remain separate milestones.

The authorized reinstallation on 1 December passed full boot/super/metadata readback and clean filesystem checks, preserving active flags-3 vbmeta and the current GPT/critical baseline before reboot. The operator then observed a boot loop. Retained Android logs show init rebooting with bpfloader-failed after missing tethering APEX netbpfload; ART and other compressed APEX modules were also unavailable. The phone returned to recovery, installed boot/super/vbmeta and GPT still matched, and new private copies preserved five critical partitions that changed during boot/recovery. Ten other critical partitions stayed identical. SELinux enforced denials were logged and vold applied CE/verified DE policies, but full Android boot, later CE unlock and hardware remain unverified. A separate candidate using the 20 intact original_apex packages passed package signatures, content/metadata preservation, eight roundtrips/filesystem checks and both full checkvintf variants. The authorized super-only flash passed full readback on 1 December. Boot, vbmeta, GPT, userdata, metadata and the 15 checked critical partitions matched their pre-flash hashes. The phone returned to TWRP after the operator tried to start it. Recent logs show the bootloader selecting recovery after a Fastboot request and after shutdowns. Full boot, super and vbmeta hashes still match. At that point a normal Android boot and APEX activation were still pending.

The PFP stock candidate later completed crDroid ARM64 boot with Enforcing, CE unlock and Adreno 505 rendering. One subsequent normal reboot passed short stability observation. The full hardware and long-term repeatability gates remain open. See the [v0.1.0 evidence](docs/arm64-bring-up-v0.1.0.md).

On 2 December the v0.1.0 image was found rebooting every 21 minutes. The cause is a kernel panic when Android 14 app compaction falls back to `/proc/<pid>/reclaim` on kernel 4.9. Disabling compaction through DeviceConfig kept the device up past the failure point. The v0.2.0 super adds the NikGapps Core subset to `/system/product`. The authorized write passed full readback and the protected-partition comparisons before reboot. Google Play is functional on the reference device. Telephony, 24-hour stability, FRP behavior, and Google certification remain limited or unverified. See the [v0.2.0 record](docs/v0.2.0-hardware-gapps.md).

## Galaxy Server Manager

Start with the Galaxy A01 SM-A015M/DS as the reference platform. The app will detect capabilities of ARM64 ROMs, kernel families, and root providers at runtime through modular adapters. Document evidence per combination, keep Wi-Fi mandatory for hardware qualification, and version the app independently of the ROM. The [functional and technical specification](docs/server-manager/README.md) defines the architecture and gates G0–G5.

## Planned architecture and qualification

All work below is planning unless a linked evidence record confirms implementation. The current B3 r3d runs with the preserved v0.2.0 super and has partial runtime evidence. The r3c snapshot remains historical. Keep compaction disabled and distinguish compiled support, exposed interfaces and functionally qualified behavior. Installation requires its own explicit authorization.

| Workstream | Next evidence and boundaries |
| --- | --- |
| DS Full | Qualify the exact boot/vendor pair, stock Samsung module ABI/signatures and Wi-Fi; preserve existing super, GPT, boot prerequisites and a coordinated recovery path. Runtime cgroups, root and container support remain pending. |
| GSM | Native ROM-integrated app consuming the central GSC API, with dynamic capability detection and separate app versioning. See the [functional and technical plan](docs/server-manager/README.md). |
| GSC Core and Runtime & Network | Central daemon, authenticated Binder/AIDL and CLI, scoped authorization, modular adapters, tasks, and lifecycle. Qualify Droidspaces, Alpine AArch64, OpenRC, BusyBox, SSH/SFTP, VPN and network isolation. |
| GSC Boot & Power, Monitor & Audit and Recovery | GCB, qualified charging and AutoBoot, documented watchdog and service recovery, resource measurements and audit. Evaluate Docker and on-demand desktop separately in Runtime & Network. Preserve FBE and thermal/electrical protections. |
| GSC Security & Trust | Follow [S0–S7](docs/security-core/README.md#security-stages-s0s7) for hardening, cryptography, key custody, signed releases, secrets, isolation and verified boot. Qualify [hardware protection](docs/security-core/security/hypervisor/README.md) per device. |
| GTP within Security & Trust | [GTP](docs/trust-protocol/README.md) retains signed manifests, component authentication, artifact integrity, compatibility and revocation as an internal protocol. |
| GSC Memory & Performance and Updates & Config | [Adaptive memory](docs/security-core/memory-performance/adaptive-memory/README.md), performance profiles, versioned policies and authenticated update checks. Qualify adapters for ROM, kernel, privilege, runtime, init, network, hardware, energy, boot, Docker and desktop against each exact combination. |

The Galaxy A01 is the reference platform, with crDroid ARM64 and Linux 4.9.227 as the current baseline. Future ROM targets include LineageOS, LineageOS Light, Evolution X, PixelOS, Project Elixir and other ARM64 GSIs. Kernel families 4.14, 4.19, 5.4, 5.10, 5.15 and 6.x, GKI and non-GKI, are architecture portability targets subject to device support, not promised A01 upgrades. BakaSU is the development reference; KernelSU, Magisk, APatch and restricted native privileged services require separate qualification. Do not combine root providers indiscriminately.

Compatibility profiles must record device/model, ROM/Android/vendor, kernel/configuration, root provider, capability probes, evidence and limitations. Dynamic detection and qualification govern available operations; deny unsupported or unqualified actions. Wi-Fi client connectivity is mandatory, and hotspot/voice coexistence and RF/SAR require separate evidence.

## Acceptance and stability

[G0–G5](docs/server-manager/README.md#acceptance-criteria-g0g5) remain the functional qualification framework: G0 offline builds, G1 installation/recovery, G2 smartphone core, G3 normal-use stability, G4 light-server operation and G5 optional integrations. [S0–S7](docs/security-core/README.md#security-stages-s0s7) track security work independently, without arbitrary assignment to ROM versions.

Continue observing uptime, failures, screen-off networking, memory, storage, power and temperature during normal use. There is no mandatory 24–72-hour waiting period for publication. This removes a timing gate, not functional or security checks. Preserve historical stability measurements, unresolved tests and incident records without converting unperformed tests into passes. Wi-Fi, Enforcing, FBE/CE and recovery evidence remain necessary for the applicable profile.

## Source publication and future distribution

Galaxy-A01-ARM64 remains the central repository, including the complete corresponding kernel source and traceable patches, configurations, provenance, build tools, reproducibility checks and tests. Identify the exact source revision and inputs for every future binary.

Future authorized, qualified releases may provide a compiled kernel, Image, Image.gz, boot.img, installation ZIP, configuration ZIP, corresponding source, recovery tools, SHA256SUMS, build manifests, licenses, release notes and digital signatures once the signing infrastructure exists. Review each file's license and composition before redistribution. Keep compiled images outside Git history.

When an image contains components that cannot be redistributed, publish local build scripts requiring user-supplied inputs obtained from authorized sources. This snapshot publishes no images or installable ZIPs. Their first publication remains planned for v0.3.0 final and requires authorization. Publication of source or procedures does not authorize device writes.
