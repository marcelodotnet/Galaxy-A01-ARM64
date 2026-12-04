# Galaxy Security Core

Galaxy Security Core (GSC) is a planned independent component integrating security, cryptography, key management, integrity and auditing across kernel, ROM and services. No GSC daemon, key hierarchy, signing infrastructure or hardware-backed guarantee is implemented by this specification. It does not expand the current deployment scope. The official [roadmap](../../ROADMAP.md) groups GSC and the independent [Galaxy Trust Protocol](../trust-protocol/README.md) under Galaxy Security & Trust (GST), planned for v0.5.0. Fundamental protection requirements apply in every version before and after that integration milestone.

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

These stages remain independent evidence tracks. The v0.5.0 GST milestone consolidates their integration, while fundamental controls apply throughout development. A ROM version alone cannot establish completion of S0–S7.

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

The [GSM specification](../server-manager/README.md) describes the app, privileged Galaxy Server Core daemon, adapters and G0–G5 gates. GSC is a separate planned security component and must not be conflated with that server daemon. [GTP](../trust-protocol/README.md) defines the planned trust protocol. See the [roadmap](../../ROADMAP.md), [development chronology](../development-history/README.md), [licensing](../../LICENSING.md) and [responsible disclosure policy](../../SECURITY.md).

[Clean Boot & Power](../clean-boot/README.md) must consume the qualified protection state for startup and energy actions. Its visual-warning research must report the actual unlocked/AVB state accurately, retain FBE and recovery, and preserve hardware safeguards. The [r3d runtime record](../development-history/v0.3.0-r3d.md) records the flags-3 VBMeta reference, kernel orange report and divergent Android properties.

## Planejamento em português

Galaxy Security & Trust (GST) consolida GSC e GTP na v0.5.0 como componentes independentes. GSC conserva os critérios S0–S7, hardening, isolamento, privilégios, criptografia, credenciais e auditoria. GTP trata autenticação de manifestos, integridade, compatibilidade e revogação. A segurança fundamental permanece obrigatória em todas as versões. Os critérios dependem de evidências e continuam abertos quando os testes estão pendentes.
