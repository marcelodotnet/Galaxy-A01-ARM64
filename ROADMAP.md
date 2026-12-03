# Roadmap

The project targets the Samsung Galaxy A01 SM-A015M/DS. Milestones describe evidence required to advance. See the [technical context](CONTEXTO_PROJETO.md) for the stock baseline and detailed acceptance matrix.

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

## Historical evidence

The following paragraphs preserve earlier observations, including previously planned 24-hour testing. They do not establish current release waiting requirements. See the canonical [development chronology](docs/development-history/README.md) for the consolidated sequence and evidence.

The corrected crDroid 10.13 image preserves the stock signed modules, kernel, DTB and physical geometry. Full host `checkvintf` returned `COMPATIBLE` against the final images and real APEX payloads. The policy now denies PHH permission to disable Enforcing; strict cross-version assertions remain disclosed. The authorized clean installation retained the exact active flags-3 vbmeta, with verification disabled temporarily. Boot/super full readback, both LP slots, F2FS encrypt and clean metadata ext4 checks passed. Legacy personal data were discarded as authorized. The first reboot loaded recovery directly; logs were captured and installed images remained identical. The second explicit normal reboot was monitored for approximately 12 minutes without ADB returning; at that point the screen had not been reported. At the end of 30 November, Android boot, runtime ARM64 and Enforcing were unconfirmed. At that point, ICE/FBE, GPU acceleration, telephony and other hardware still awaited runtime evidence. Play Integrity, Docker, and unattended operation remain separate milestones.

The authorized reinstallation on 1 December passed full boot/super/metadata readback and clean filesystem checks, preserving active flags-3 vbmeta and the current GPT/critical baseline before reboot. The operator then observed a boot loop. Retained Android logs show init rebooting with bpfloader-failed after missing tethering APEX netbpfload; ART and other compressed APEX modules were also unavailable. The phone returned to recovery, installed boot/super/vbmeta and GPT still matched, and new private copies preserved five critical partitions that changed during boot/recovery. Ten other critical partitions stayed identical. SELinux enforced denials were logged and vold applied CE/verified DE policies, but full Android boot, later CE unlock and hardware remain unverified. A separate candidate using the 20 intact original_apex packages passed package signatures, content/metadata preservation, eight roundtrips/filesystem checks and both full checkvintf variants. The authorized super-only flash passed full readback on 1 December. Boot, vbmeta, GPT, userdata, metadata and the 15 checked critical partitions matched their pre-flash hashes. The phone returned to TWRP after the operator tried to start it. Recent logs show the bootloader selecting recovery after a Fastboot request and after shutdowns. Full boot, super and vbmeta hashes still match. At that point a normal Android boot and APEX activation were still pending.

The PFP stock candidate later completed crDroid ARM64 boot with Enforcing, CE unlock and Adreno 505 rendering. One subsequent normal reboot passed short stability observation. The full hardware and long-term repeatability gates remain open. See the [v0.1.0 evidence](docs/arm64-bring-up-v0.1.0.md).

On 2 December the v0.1.0 image was found rebooting every 21 minutes. The cause is a kernel panic when Android 14 app compaction falls back to `/proc/<pid>/reclaim` on kernel 4.9. Disabling compaction through DeviceConfig kept the device up past the failure point. The v0.2.0 super adds the NikGapps Core subset to `/system/product`. The authorized write passed full readback and the protected-partition comparisons before reboot. Google Play is functional on the reference device. Telephony, 24-hour stability, FRP behavior, and Google certification remain limited or unverified. See the [v0.2.0 record](docs/v0.2.0-hardware-gapps.md).

## Galaxy Server Manager

Start with the Galaxy A01 SM-A015M/DS as the reference platform. The app will detect capabilities of ARM64 ROMs, kernel families, and root providers at runtime through modular adapters. Document evidence per combination, keep Wi-Fi mandatory for hardware qualification, and version the app independently of the ROM. The [functional and technical specification](docs/server-manager/README.md) defines the architecture and gates G0–G5.

## Planned architecture and qualification

All work below is planning unless a linked evidence record explicitly confirms implementation. The installed v0.2.0 remains the partially homologated reference; the r3c snapshot is an offline candidate, not a production kernel or a runtime-qualified replacement. Keep compaction disabled. A conditional technical GO does not authorize installation.

| Workstream | Next evidence and boundaries |
| --- | --- |
| DS Full | Qualify the exact boot/vendor pair, stock Samsung module ABI/signatures and Wi-Fi; preserve existing super, GPT, boot prerequisites and a coordinated recovery path. Runtime cgroups, root and container support remain pending. |
| Galaxy Server Manager (GSM) | Native ROM-integrated app, privileged Galaxy Server Core daemon, CLI, Binder/AIDL, modular adapters, task control and audited authorization. Follow the [functional and technical plan](docs/server-manager/README.md). |
| Linux services | Droidspaces, Alpine AArch64, OpenRC and BusyBox; qualify isolation, SSH/SFTP, VPN and lightweight network services before enabling profiles. |
| Optional runtime and power | Evaluate Docker, on-demand desktop, ACC and AutoBoot independently. Preserve FBE and thermal/electrical protections; require proof before offering charging bypass. |
| Galaxy Security Core (GSC) | Follow [S0–S7](docs/security-core/README.md), covering hardening, cryptography, key custody, signed releases, secrets, isolation and verified-boot investigation. |
| Galaxy Trust Protocol (GTP) | Plan signed manifests, component authentication, artifact integrity, compatibility and revocation through [GTP](docs/trust-protocol/README.md). |
| Portability | Capability profiles and replaceable ROM, kernel, privilege, runtime, init, network, hardware, energy, boot, Docker and desktop adapters. Qualify each exact combination; version the app independently. |

The Galaxy A01 is the reference platform, with crDroid ARM64 and Linux 4.9.227 as the current baseline. Future ROM targets include LineageOS, LineageOS Light, Evolution X, PixelOS, Project Elixir and other ARM64 GSIs. Kernel families 4.14, 4.19, 5.4, 5.10, 5.15 and 6.x, GKI and non-GKI, are architecture portability targets subject to device support, not promised A01 upgrades. BakaSU is the development reference; KernelSU, Magisk, APatch and restricted native privileged services require separate qualification. Do not combine root providers indiscriminately.

Compatibility profiles must record device/model, ROM/Android/vendor, kernel/configuration, root provider, capability probes, evidence and limitations. Dynamic detection and qualification govern available operations; deny unsupported or unqualified actions. Wi-Fi client connectivity is mandatory, and hotspot/voice coexistence and RF/SAR require separate evidence.

## Acceptance and stability

[G0–G5](docs/server-manager/README.md#acceptance-criteria-g0g5) remain the functional qualification framework: G0 offline builds, G1 installation/recovery, G2 smartphone core, G3 normal-use stability, G4 light-server operation and G5 optional integrations. [S0–S7](docs/security-core/README.md#security-stages-s0s7) track security work independently, without arbitrary assignment to ROM versions.

Continue observing uptime, failures, screen-off networking, memory, storage, power and temperature during normal use. There is no mandatory 24–72-hour waiting period for publication. This removes a timing gate, not functional or security checks. Preserve historical stability measurements, unresolved tests and incident records without converting unperformed tests into passes. Wi-Fi, Enforcing, FBE/CE and recovery evidence remain necessary for the applicable profile.

## Source publication and future distribution

Galaxy-A01-ARM64 remains the central repository, including the complete corresponding kernel source and traceable patches, configurations, provenance, build tools, reproducibility checks and tests. Identify the exact source revision and inputs for every future binary.

Future authorized, qualified releases may provide a compiled kernel, Image, Image.gz, boot.img, installation ZIP, configuration ZIP, corresponding source, recovery tools, SHA256SUMS, build manifests, licenses, release notes and digital signatures once the signing infrastructure exists. Review each file's license and composition before redistribution. Keep compiled images outside Git history.

When an image contains components that cannot be redistributed, publish local build scripts requiring user-supplied inputs obtained from authorized sources. This snapshot publishes no images or installable ZIPs. Their first publication remains planned for v0.3.0 final and requires authorization. Publication of source or procedures does not authorize device writes.
