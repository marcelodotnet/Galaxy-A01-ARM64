# GSC Hypervisor Protection

GSC Hypervisor Protection (GSC-HP) is a research track within **GSC Security & Trust**. Its consolidation milestone is v0.5.0. DS Full supplies the kernel infrastructure, GSC coordinates qualified operations, and GSM presents capabilities through authorized GSC interfaces. This specification records planned work. The published r3d evidence establishes partial Android and kernel qualification and supplies no GSC-HP implementation claim.

The research seeks lightweight mechanisms suited to the Galaxy A01's nominal 2 GB of RAM. Whole-system virtualization of Android or the microserver is outside the preferred architecture. Future targets may expose different capabilities and must have independent qualification records. See the [GSC architecture](../../README.md), [official roadmap](../../../../ROADMAP.md) and [r3d runtime record](../../../development-history/v0.3.0-r3d.md).

## Protection objectives

Investigate protection of critical structures, memory isolation, cryptographic keys and sensitive operations. Assess protection of GSC components, kernel integrity where technically feasible, advanced service isolation and attestation anchored to a verifiable root of trust. Record the extent to which a mechanism reduces the impact of a compromised Android process, privileged service or host kernel.

Define the attacker, protected assets, trusted components, enforcement layer and availability assumptions for each proposal. Kernel compromise, firmware compromise, physical access and supply-chain compromise require distinct claims. Preserve the separation between trust policy, its enforcement and secret custody. A central GSC API may delegate a sensitive operation to a qualified isolated executor or hardware interface without placing every secret in gscd.

## Technologies and boundaries to investigate

| Technology | Research question and required distinction |
| --- | --- |
| ARM Virtualization Extensions and EL2 | Establish processor capabilities, the exception level at kernel entry and effective access to EL2 across CPUs. Processor extensions alone do not establish usable EL2 access for Android. |
| KVM ARM64 | Establish source/configuration support, firmware handoff, actual host interfaces and a working isolated guest before claiming availability. Conventional KVM alone provides no demonstrated protection against compromise of the host kernel. |
| pKVM | Assess protected-memory ownership, DMA constraints, trusted firmware, kernel requirements and platform integration. Treat support on Samsung Linux 4.9.227 as an unanswered compatibility question. |
| Android Virtualization Framework (AVF) | Inventory the actual framework services, APIs, firmware, kernel integration and dependencies. Android 14 or ARM64 alone establishes no AVF or pKVM availability. |
| Qualcomm proprietary hypervisor | Determine whether the firmware contains and loads such a component, its provenance and documented role, ownership of EL2 and any public interfaces usable by this platform. Proprietary presence alone establishes no accessible GSC protection service. |
| Samsung Knox RKP | Investigate whether this exact Qualcomm model and firmware implement a runtime kernel-protection mechanism and identify its enforcement and trust boundary. Marketing names or evidence from another SoC family are insufficient. |
| ARM TrustZone, Secure Monitor and TEE | Identify the actual secure-world components, exposed interfaces, access policy and firmware assumptions. Distinguish secure-world isolation from ordinary virtualization, protected VMs and kernel-integrity protection. |
| Hardware-backed Keystore, Keymaster and KeyMint | Establish the implemented HAL/version, supported operations, key custody, unlock lifecycle and verified security level. The availability of an Android API alone establishes no hardware-backed guarantee. |
| Existing memory-protection mechanisms | Inventory effective CPU, kernel, firmware and device-memory protections. Record who controls page ownership, mappings, DMA and configuration, and how those controls behave under the stated attacker model. |

The AOSP reference AVF architecture uses protected VMs and pKVM and makes its Java APIs optional on supported devices. Its security model requires platform-wide memory and DMA isolation, and permits host influence over guest availability. This sets research questions for the A01. It supplies no compatibility evidence for the A01 or its legacy kernel. [AOSP AVF overview](https://source.android.com/docs/core/virtualization), [AOSP AVF security model](https://source.android.com/docs/core/virtualization/security)

Linux documents ARM KVM interfaces and protected KVM separately. Assess the exact Samsung source revision, configuration and firmware against the relevant interface. Current upstream documentation describes capabilities that may differ from this Linux 4.9.227 tree. [Linux ARM KVM documentation](https://docs.kernel.org/virt/kvm/arm/index.html)

## Galaxy A01 reference inventory

The following public baseline comes from the existing project record. This documentation update performs no new device investigation.

| Item | Recorded reference and evidence status |
| --- | --- |
| Device | Samsung Galaxy A01 SM-A015M/DS, a01q. Model-level reference. |
| SoC and architecture | Qualcomm Snapdragon 439, ARM64. |
| Kernel | DS Full B3 r3d, Linux 4.9.227. Kernel and ARM64 runtime identity were recorded during the first-boot qualification. |
| Firmware and bootloader | A015MUBS5CWI3, Samsung Binary 5. |
| Memory | Nominal 2 GB RAM. Budget guest memory, host memory, CPU, power and storage overhead against this limit. |
| Boot and trust state | Published r3d uses the preserved v0.2.0 super and experimental AVB with VBMeta flags 3. Kernel orange and divergent Android green/locked properties are documented. Resolve the actual chain before making attestation claims. |
| Kernel entry privilege level | **Unverified for GSC-HP.** Establish from exact boot artifacts and reliable evidence during a separately authorized investigation. |
| Usable EL2 and virtualization extensions | **Unverified for GSC-HP.** Identify CPU capability independently from firmware ownership and usable handoff. |
| Firmware-loaded hypervisor | **Unverified.** Inventory the exact firmware and boot chain before identifying a loaded Qualcomm component or its interfaces. |
| RKP and proprietary restrictions | **Unverified.** Establish model-specific behavior, firmware restrictions and redistribution constraints. |
| TEE, hardware key protection and memory protections | **Qualification pending.** Inventory actual components, interfaces and protection levels and preserve the existing FBE/DE/CE behavior. |
| Compatibility with DS Full | **Pending.** A configured kernel feature, exposed interface, functioning guest and qualified protection are separate evidence states. |

The current partial runtime results, experimental boot-chain limitations and remaining BakaSU/security work remain applicable. Source identifiers and model-level firmware versions may be public. Raw device identifiers, keys, credentials and private firmware dumps remain local. [Technical context](../../../../CONTEXTO_PROJETO.md), [r3d evidence](../../../development-history/v0.3.0-r3d.md)

## Research milestones

| Milestone | Intended result |
| --- | --- |
| HP-01 | Inventory ARM capabilities, kernel-entry privilege, usable EL2 and firmware ownership with evidence. |
| HP-02 | Analyze authorized local Qualcomm hypervisor artifacts offline, establish provenance and identify documented interfaces and restrictions. |
| HP-03 | Investigate the presence, implementation and trust boundary of Samsung RKP on the exact target. |
| HP-04 | Assess KVM compatibility across source, configuration, firmware and userspace, with resource and isolation requirements. |
| HP-05 | Inventory TrustZone, TEE and secure storage, including key lifecycle and hardware-backed operations. |
| HP-06 | Determine feasibility and platform requirements for pKVM and AVF on each supported device. |
| HP-07 | Specify GSC protection boundaries, adapters, privilege separation, secret custody and failure behavior. |
| HP-08 | Execute a narrowly scoped proof of concept only after specific authorization and a reviewed preservation plan. |
| HP-09 | Benchmark, audit and qualify the actual protections, limitations, recovery and regression behavior. |

HP milestones are evidence checkpoints. They introduce no requirement for physical intermediate deployments at every checkpoint. Offline analysis and reuse of valid evidence should precede any request for device work. Separate authorization remains necessary for a proof of concept or an operation affecting the device.

## Capability categories H0–H7

| Category | Capability to qualify |
| --- | --- |
| H0 | Inventory of hardware, firmware, kernel and userspace capabilities. |
| H1 | Hardening and privilege control. |
| H2 | Isolation through namespaces, cgroups and seccomp. |
| H3 | Hardware-backed key protection. |
| H4 | Hardware virtualization. |
| H5 | Protected execution against a compromised host kernel. |
| H6 | Advanced protection of kernel integrity. |
| H7 | Attestation with a qualified chain of trust. |

These categories describe independent capabilities. An observed H4 mechanism does not establish H5, H6 or H7, and hardware-backed key storage does not prove host-kernel integrity. Record the exact mechanism, configuration, security assumptions and evidence for each category. Preserve the existing [S0–S7 security stages](../../README.md#security-stages-s0s7) and the [G0–G5 platform qualification gates](../../../server-manager/README.md). H0–H7 supplement those gates.

## Qualification, fallback and portability

For each device/ROM/kernel/firmware combination, retain an evidence record containing the source and artifact references, exact configuration, observation method, access limitations, capability state, threat model, resource cost and unresolved risks. Distinguish planned, implemented, compiled, runtime-exposed, tested, qualified, partially qualified and pending results.

A denied read, absent log message, missing permission or unavailable diagnostic path leaves the affected question unresolved. Record a capability as unavailable only when evidence establishes that conclusion within a stated scope. Preserve contradictory observations and seek a narrower conclusion instead of selecting the most favorable result.

Assess latency, RAM pressure, memory ownership, CPU overhead, energy and thermal behavior. Verify trust bootstrap, authorized IPC, access control, key lifecycle, failure containment, denial-of-service exposure and recovery. Validate Android smartphone functions, Wi-Fi, Samsung-module ABI/signatures, FBE/DE/CE, SELinux Enforcing, recovery access and hardware safeguards after any future authorized prototype.

Advanced hypervisor support is conditional on the platform. Its absence on the A01 leaves fundamental hardening, least privilege, qualified key handling and other supported protection mechanisms eligible for their own security qualification. GSC should expose explicit supported, unsupported, unavailable and unknown results through versioned adapters. Preserve platform-specific limitations in GSM and reports.

Plan no dedicated GSC-HP administrative daemon. Reuse the central GSC management API and preserve separate execution or secret-custody boundaries where security requires them. Any selected hypervisor runtime or hardware service has its own lifecycle and resource costs, which must be recorded separately from the target of one central GSC daemon and an optional critical power service.

## Preservation and authorization

This document authorizes no kernel, hypervisor, TrustZone, Secure Monitor, bootloader or firmware modification. Future work must preserve the published r3d snapshot, existing tags and exact artifacts used as evidence. Preserve protected partitions, calibration, RF/SAR requirements, thermal and electrical safeguards, recovery and Download Mode.

A technical GO records assessed readiness. Device changes, reboot, flash, deploy, rollback, privilege installation and binary distribution require the operator's specific authorization. Cryptographic policy and hardware roots of trust must use established, reviewed mechanisms. A software-signed status report alone establishes no hardware attestation, and a compromised host may misrepresent software observations.

## Planejamento em português

O **GSC Hypervisor Protection (GSC-HP)** integra o GSC Security & Trust, com consolidação prevista na v0.5.0. A pesquisa busca proteção de estruturas críticas, memória, chaves, operações sensíveis e componentes do GSC. Integridade do kernel, execução protegida e atestação dependerão das capacidades comprovadas de cada plataforma.

A referência é o Galaxy A01 SM-A015M/DS com Snapdragon 439, ARM64, Linux 4.9.227, firmware A015MUBS5CWI3 e 2 GB de RAM. O inventário deverá distinguir extensões da CPU, nível de entrada do kernel, disponibilidade efetiva do EL2, eventual hypervisor Qualcomm, Samsung RKP, TrustZone, TEE, Keymaster/KeyMint e mecanismos existentes de proteção. Esses pontos permanecem pendentes na pesquisa GSC-HP. Android 14 e a presença de instruções de virtualização não comprovam AVF ou pKVM utilizáveis.

Os marcos **HP-01–HP-09** cobrem inventário ARM, análise offline Qualcomm, RKP, KVM, TrustZone/TEE, pKVM/AVF, arquitetura, prova de conceito autorizada e homologação. As categorias **H0–H7** registram capacidades independentes, do inventário à atestação qualificada. Preservam os critérios S0–S7 e G0–G5. KVM convencional, TrustZone, pKVM e proteção de integridade do kernel possuem fronteiras distintas. A homologação deverá identificar o mecanismo concreto e seu modelo de ameaça.

Priorizar mecanismos leves, isolamento seletivo, custódia adequada de segredos e baixo consumo de memória. A ausência de hypervisor avançado permite prosseguir com a homologação dos mecanismos fundamentais disponíveis. O GSC-HP utilizará a API central e adaptadores versionados, preservando as separações de privilégio necessárias. Não há implantação ou garantia de proteção criada por esta especificação.

Leituras negadas e evidências ausentes deverão ser registradas como questões não resolvidas. Futuras provas de conceito exigem autorização específica e preservação de Android, Wi-Fi, FBE/DE/CE, SELinux Enforcing, assinaturas, ABI, recuperação e proteções térmicas e elétricas. Nenhuma modificação do aparelho foi realizada nesta atualização documental.
