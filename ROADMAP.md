# Roadmap

The project targets the Samsung Galaxy A01 SM-A015M/DS. Milestones describe evidence required to advance. See the [technical context](CONTEXTO_PROJETO.md) for the stock baseline and detailed acceptance matrix.

| Milestone | Status | Exit criteria |
| --- | --- | --- |
| Repository foundation (v0.0.1) | Implemented | Bilingual documentation, licensing, reproducible repository checks, and review of the exact files intended for publication |
| Offline stock baseline | Pending | Verify tool sources and versions, inspect a working copy of the stock dynamic partitions, and document a sanitized partition and compatibility inventory |
| Recovery readiness | Pending | Verify complete stock recovery firmware, GPT geometry and backups, and document a rollback plan before any write to the device |
| ARM64 donor and vendor | Pending | Identify a traceable donor for the exact model and evaluate ABI, HALs, VINTF, SELinux, AVB, and measured partition sizes |
| Android ARM64 bring-up | Pending | Demonstrate 64-bit Android userspace and repeatable boots, then test telephony, hardware, and SELinux before comparing ROMs or adding Google Play |
| Kernel and native Linux services | Pending | Build a reproducible kernel for the target, verify container support, and exercise Alpine AArch64, SSH, and service lifecycle |
| Linux desktop and sustained operation | Pending | Test on-demand graphics and input, screen-off services, memory, recovery after power loss, thermal behavior, and network isolation |

The ARM64 donor remains unresolved. Play Integrity, Dual SIM, VoLTE, GPU acceleration, Docker, and continuous unattended operation require separate evidence.
