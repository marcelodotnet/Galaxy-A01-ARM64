# Galaxy Security Core

Galaxy Security Core (GSC) is the planned operational and security core. DS Full provides kernel infrastructure and Galaxy Server Manager (GSM) provides the native user interface. See the [modular architecture](architecture/README.md) and [GSC roadmap](ROADMAP.md). This specification adds no running daemon, key hierarchy, signing service or hardware-backed guarantee.

## Subsystems and migration

| Planned GSC subsystem | Scope |
| --- | --- |
| Core | Shared daemon, authenticated IPC, adapters, tasks, events, authorization and lifecycle. Absorbs the former Galaxy Server Core. |
| Security & Trust | Hardening, custody, integrity and isolation. Incorporates former GST scope, [GTP](../trust-protocol/README.md) and optional [Hypervisor Protection](security/hypervisor/README.md). |
| Runtime & Network | Managed Linux environments, resource controls and lightweight services. |
| Boot & Power | [GCB](../clean-boot/README.md), startup, charging, energy and thermal coordination. Absorbs Power & Reliability together with Recovery. |
| Memory & Performance | [Adaptive Memory Management](memory-performance/adaptive-memory/README.md), ZRAM, qualified swap and measured performance. |
| Monitor & Audit | Metrics, GCB Benchmark, diagnostics, events and auditing. |
| Recovery | Safe startup, degraded states, service supervision and bounded recovery. |
| Updates & Config | Versioned profiles, compatibility, authenticated updates, configuration and traceability. |

The GTP and GCB documentation keeps its historical URLs and detailed criteria. Their ownership changes under GSC. The previous GST grouping remains part of the [development chronology](../development-history/README.md). The sections below preserve the security design and evidence requirements.

## Threat model and integration

Separate the operator, unprivileged apps, authorized privileged services, Linux workloads and release maintainers. Plan explicit caller authentication, operation-specific authorization, least-privilege interfaces, bounded audit records and protection of credentials. Root providers and recovery access remain powerful administrative boundaries; a privileged container is not equivalent to a virtual-machine security boundary.

Preserve SELinux Enforcing, kernel module signature enforcement, MODVERSIONS and original Samsung signatures. Plan review of Linux Capabilities, seccomp, KASLR where supported, memory protections, privileged interfaces, device access and administrative interfaces. Audit applicable CVEs and assess security backports with ABI and regression evidence. Investigate IMA/EVM feasibility and fs-verity support separately. Configuration symbols alone do not establish effective protection on Linux 4.9.227.

## Cryptography evaluation

Use established algorithms, formats and protocols through reviewed implementations. Do not design proprietary cryptography. The following is an evaluation inventory, not a deployed cipher suite or a promise of kernel/TEE support.

| Purpose | Algorithms to evaluate | Required evidence |
| --- | --- | --- |
| Storage | AES-XTS | Compatibility with the existing FBE/fscrypt and hardware path; preserve working encryption. |
| Authenticated data and backups | AES-GCM, ChaCha20-Poly1305 | Nonce management, authentication, format interoperability and bounded resource use. |
| Digests and message authentication | SHA-256, SHA-512 when necessary, HMAC-SHA-256 | Purpose separation, canonical inputs and verification failure handling. |
| Signatures | Ed25519, ECDSA P-256, RSA for compatible signing mechanisms | Supported verifier, key custody, algorithm policy and migration. |
| Key agreement and derivation | X25519, HKDF | Peer authentication, context binding and reviewed protocol composition. |
| Password-protected backups | Argon2id | Measured memory/time costs, recovery policy and authenticated backup format. |

Measure CPU, memory, latency, crypto acceleration and hardware compatibility on each target. Availability in userspace does not prove availability in the kernel or TEE. Store algorithm identifiers and format versions so unsupported combinations fail explicitly.

## Key infrastructure plan

| Role | Intended purpose |
| --- | --- |
| Galaxy Root Key | Trust delegation and authorization of subordinate signing roles. |
| Galaxy Release Key | Release manifests and approved distribution metadata. |
| Galaxy Kernel Key | Kernel artifacts where the verified signing path supports it. |
| Galaxy ROM Key | ROM artifacts and corresponding integrity metadata. |
| Galaxy App Key | Application identity and authorized update signing. |
| Galaxy Device Key | Device-local authentication subject to proven storage support. |
| Galaxy Backup Key | Confidentiality/authentication of authorized backups. |

Separate purposes and environments. Keep root/release private signing keys offline under a documented custody process; device/runtime secrets require protected local storage suited to their use. Define generation, public-key enrollment, delegation, rotation, revocation, expiry, recovery and compromise response before enabling trust decisions. Plan signed manifests/releases and credential protection. No private keys, credentials or unique device identifiers belong in public artifacts.

## Storage, secrets and startup

Preserve Android FBE, fscrypt, Credential Encrypted (CE) and Device Encrypted (DE) separation. Direct Boot services may access only specifically approved DE data; CE secrets remain unavailable until unlock. Do not weaken FBE to enable AutoBoot or unattended service startup.

Evaluate Android Keystore, Keymaster/KeyMint as actually supported, TEE/TrustZone and Qualcomm ICE. Record the implemented HAL/version, key operations, unlock behavior and verified protection level. Hardware-backed key protection cannot be claimed before evidence establishes it. Recovery and backup design must account for unavailable or revoked keys without publishing secrets.

## Verified boot investigation

Investigate AVB, dm-verity, VBMeta, kernel signing, ROM/vendor integrity, downgrade resistance and a custom root of trust. The reference bootloader is unlocked and AVB is not fully enforced. Signed release manifests establish checks within their verifier's trust boundary; they do not substitute for Secure Boot.

A compromised kernel can falsify information presented to the ROM. Signing an image does not prove that the Samsung bootloader accepts it, and software verification does not establish hardware attestation. No bootloader relock is planned without specific compatibility and recoverability proof. Keep these limits visible in qualification and release documentation.

## Linux isolation

Evaluate PID, network and user namespaces, cgroups and cgroup devices, seccomp, Linux Capabilities and SELinux together. Document shared-kernel risks and the effective boundary between Android and Linux services. Restrict administrative access and protect secrets; deny unnecessary physical-partition, EFS, modem and device-node access.

Test resource limits, namespace transitions, device controls, service credentials, network exposure and restart/recovery behavior for each qualified runtime. A privileged runtime may defeat portions of this boundary and must not inherit an unqualified isolation claim.

## Security stages S0–S7

These stages remain independent evidence tracks. The v0.5.0 GSC Security & Trust milestone consolidates their integration. Fundamental controls apply throughout development. ROM versions, hypothetical hypervisor capability categories and individual tests cannot establish completion of all stages.

| Stage | Planned evidence |
| --- | --- |
| S0 — Preserve protections | Inventory effective protections and retain Enforcing, signatures, FBE and existing hardware safeguards. |
| S1 — Hardening and audit | Review kernel/userspace interfaces, CVEs, backports and regression risks. |
| S2 — Keys and release signatures | Establish custody, public trust anchors, signed artifacts, rotation and revocation. |
| S3 — Galaxy Trust Protocol | Implement and qualify manifest authentication, integrity and compatibility decisions. |
| S4 — Keystore, TEE, FBE and secrets | Prove supported storage protections and CE/DE lifecycle. |
| S5 — Linux isolation | Demonstrate effective namespace, cgroup, capability, SELinux and device boundaries. |
| S6 — AVB/Secure Boot/anti-rollback | Investigate the actual boot chain, verifier behavior and recovery constraints. |
| S7 — Galaxy Server Manager integration | Expose qualified security state and authorized operations through reviewed interfaces. |

## Related documents

The [GSM specification](../server-manager/README.md) describes the native app, its interaction with GSC Core through Binder/AIDL, the CLI, adapters and G0–G5. The [GTP specification](../trust-protocol/README.md) defines the internal trust protocol. See the [project roadmap](../../ROADMAP.md), [development chronology](../development-history/README.md), [licensing](../../LICENSING.md) and [responsible disclosure policy](../../SECURITY.md).

[GCB in Boot & Power](../clean-boot/README.md) consumes qualified protection state for startup and energy actions. Visual-warning research must report the actual unlocked/AVB state accurately, retain FBE and recovery, and preserve hardware safeguards. The [r3d runtime record](../development-history/v0.3.0-r3d.md) records flags-3 VBMeta, the kernel orange report and divergent Android properties.

## Planejamento em português

O GSC é o núcleo operacional e de segurança planejado. O antigo Galaxy Server Core passa a GSC Core. GST e GTP passam a Security & Trust. GCB integra Boot & Power, com Benchmark em Monitor & Audit. Power & Reliability passa a Boot & Power e Recovery. Hypervisor Protection e AMM são frentes condicionadas a evidência. Os estágios S0–S7 e a segurança fundamental continuam aplicáveis a todas as versões.
