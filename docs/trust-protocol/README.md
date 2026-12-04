# Galaxy Trust Protocol

Galaxy Trust Protocol (GTP) is the internal protocol specification of [GSC Security & Trust](../security-core/README.md). It covers component identity, authentication, authorization, authenticated communications, integrity, compatibility and attestation evidence when supported. It remains portable across ROMs and privilege providers. The existing URL preserves the specification and its history.

Use established cryptographic formats and libraries with reviewed canonicalization, algorithm policy and verifier implementations. The planned trust code has versioned interfaces, including the proposed internal library libgtp. GTP has no resident management daemon. Separate trust policy, verification and enforcement from credential custody. Privileged or hardware-backed secret operations may require an isolated executor. Format selection, trust provisioning and wire encoding remain qualification work under the [v0.5.0 roadmap](../../ROADMAP.md).

## Signed manifest plan

| Field group | Intended content |
| --- | --- |
| Platform identity | Public device/model profile and device family, architecture; no serial, IMEI, account identity or unique public device identifier. |
| Kernel and artifact | Kernel version, configuration/source reference, artifact hash and ABI identifier. |
| Android platform | ROM version, Android version and vendor identity/revision. |
| Protocol and capability | Protocol/schema version, available features and explicit compatible component combinations. |
| Policy | Security policy, minimum supported versions and qualification state. |
| Trust | Signing-key identity, signature algorithm and authenticated delegation/revocation references. |

A model/profile identifier describes compatibility; it must not be confused with per-device cryptographic identity. Any future device-local identity needs a separate privacy, provisioning, storage and revocation design. Public reports remain sanitized.

Bind each manifest to exact source/build provenance and the bytes it describes. Define canonical serialization, signed scope, parser limits and unambiguous version comparison before relying on signatures. Hash equality alone supplies no statement about provenance, policy or qualification.

## Planned verification flow

1. Parse a bounded, versioned manifest and reject malformed, unsupported or ambiguous fields.
2. Authenticate its signer against provisioned trust anchors, key usage and the applicable trust policy.
3. Check revocation, delegation and minimum supported versions under a documented offline/staleness policy.
4. Verify artifact integrity against the signed digests.
5. Evaluate the exact kernel/ROM/vendor/ABI combination and required capabilities against evidence-backed profiles.
6. Apply operation-specific policy and deny privileged operations whose requirements are missing, failed or unqualified.
7. Return a structured decision, evidence references and a sanitized audit record.

Unknown capabilities, unavailable trust data and verification failures require explicit results; they must not silently become approval. Signature validation does not convert untested compatibility into qualification. Define recovery and operator-authorized trust updates without an implicit bypass of failed checks.

Versioning must distinguish protocol/schema versions, component versions and policy revisions. Compatibility rules, rotation and revocation need reproducible tests, including old clients, changed trust anchors, tampered artifacts and unsupported combinations. Cross-component requests must retain authenticated identity and authorization scope through the selected transport.

## Trust boundaries and limitations

Component authentication establishes who signed a statement within a chosen trust model. Compatibility verification evaluates the supported combinations and required capabilities. Attestation needs an established attester, fresh evidence and a verifiable trust chain. GTP may consume qualified hardware evidence from [GSC-HP](../security-core/security/hypervisor/README.md). A signed software report alone does not establish a hardware root of trust.

GTP is not a substitute for Secure Boot, proven hardware attestation or absolute protection against a compromised kernel. The current unlocked bootloader and incomplete AVB enforcement remain separate limitations. A compromised privileged verifier or kernel can misrepresent local observations. Do not claim that every kernel/userspace exchange must be encrypted; choose authentication, integrity and confidentiality controls from the actual threat model.

The protocol must not alter FRP, spoof certification or bypass platform protections. Exported manifests and audit results exclude credentials, tokens and unique identifiers. Local authorization and least-privilege controls remain necessary even when an artifact signature is valid.

## Qualification and integration

Implementation is planned under [GSC stage S3](../security-core/README.md#security-stages-s0s7), with keys and signed release infrastructure covered by S2. The [GSM](../server-manager/README.md) capability report may consume a verified decision but cannot treat a version string or a root provider as proof of trust.

Qualify every supported ROM/kernel/vendor/privilege-provider combination independently. Preserve versioned adapter contracts and explicit unsupported results. The [r3d evidence record](../development-history/v0.3.0-r3d.md) records the B3 deployment with the v0.2.0 super preserved. Implementation, trust provisioning and deployment of any later component require their own authorization and evidence.

See the [roadmap](../../ROADMAP.md) and [development chronology](../development-history/README.md) for scope and historical evidence.

The [GCB plan](../clean-boot/README.md) may consume future authenticated compatibility and qualification decisions. A shorter boot or changed warning display supplies no new root-of-trust evidence.

## Planejamento em português

O GTP é a especificação interna de confiança do GSC Security & Trust e não exige daemon próprio. O plano preserva autenticação, autorização, manifestos assinados, custódia de chaves, compatibilidade, integridade, revogação e atestação quando suportada. Políticas, aplicação e custódia mantêm fronteiras distintas. A r3d mantém as limitações AVB e de root registradas.
