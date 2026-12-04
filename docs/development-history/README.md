# Engineering history and evidence

This sanitized history distinguishes the working installation from offline snapshots. It is not installation authorization.

| Version | Recorded state |
| --- | --- |
| v0.0.1 | Repository foundation, licensing boundaries, documentation and offline checks |
| v0.1.0 | Initial crDroid 10.13 ARM64 bring-up with stock kernel |
| v0.2.0 | Installed functional baseline with NikGapps Core; partial qualification; compaction disabled |
| v0.3.0-r3c | **Development Snapshot / Offline Validated / Experimental / Not yet validated on-device / Not ready for production** |
| v0.3.0-r3d | **Development Snapshot** with verified boot-only deployment and partial runtime qualification |
| v0.3.0 final | Future functional qualification, not established by this snapshot |

## Reading order

1. [Foundation through v0.2.0](00-foundation-to-v020.md)
2. [Kernel provenance and the reclaim panic](01-kernel-and-panic.md)
3. [DS Full, radio, audio, kABI, root and recovery evolution](02-ds-full-evolution.md)
4. [r3c validation evidence](03-r3c-validation.md)
5. [Sanitized findings and remaining qualification](04-findings-and-limitations.md)

The [v0.1.0 bring-up record](../arm64-bring-up-v0.1.0.md) and [v0.2.0 runtime/GApps record](../v0.2.0-hardware-gapps.md) remain canonical. Their observations are not tests of the new kernel. See also [kernel sources](../kernel/README.md) and [deployment boundaries](../deployment/README.md).

## Evidence convention and provenance

**CONFIRMED** denotes observed source/artifacts/tests within a stated scope. **HISTORICAL** denotes retained earlier observations. **INFERRED** identifies an interpretation with missing evidence. **PENDING** identifies uncompleted runtime/laboratory work.

The local dossier comprises RELATORIO-v0.3.0, RESOLUCAO-CODEX-v0.3.0-r2/r3/r3c, deployment/module matrices and manifests. The original independent review was on 2 December 2026; the targeted r3b/r3c follow-up was on 3 December. The r3b findings were supplied in the operator's conversation, not a separately retained report file. This history does not invent an archived report or republish private logs.

Private device identities, accounts, EFS/NV, backups, partition images, firmware, Google APKs and signing material are excluded. Payload hashes preserve traceability, not redistribution rights. Static and simulated results do not establish a successful boot.

## Current development snapshot

- [v0.3.0-r3d source, installer history and runtime evidence](v0.3.0-r3d.md).
- [Galaxy Clean Boot planning and benchmark baseline](../clean-boot/README.md).
