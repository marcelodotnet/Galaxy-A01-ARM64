# r3c reference deployment and recovery

The [r3d Development Snapshot](../development-history/v0.3.0-r3d.md) records a verified boot-only installation on the reference unit and partial runtime validation. The frozen r3c instructions below are retained as historical context. The r3d templates are [deployment](../../config/flash-pair-r3d-deploy.example.json), [preferred recovery](../../config/flash-pair-r3d-rollback.example.json), and [A2-to-A recovery](../../config/flash-pair-r3d-emergency.example.json). Real recovery to A remains untested. This procedure is a reference for the SM-A015M/DS on the CWI3 bootloader and requires a privately verified v0.2.0 installation and backups.

## Pair identity and scope

| Pair | Boot | Shared super SHA-256 |
| --- | --- | --- |
| B3 | r3c, 446d007a0637172bfa945dd2400f57e4a10e394be44368f783dbc15ae17e4db6 | b8a15295e1105a8c44e79c9af1e9d3f90a937621f4887239010a450e7711af09 |
| A2 | Reclaim-fixed rollback candidate, 9ad61dc508d5ba061533006b3ce910320cabea4a0ea9d6619a63fdca229b601f | Same v0.2.0 super |
| A | Original installed boot, 1d3e0d01c9988f8a7510bd91e5bcb5c95ba7f24b1100aefb79d03bc4bf89b3b5 | Same v0.2.0 super |

[flash_pair.py](../../scripts/flash_pair.py) uses schema 3 and the boot-only policy for the three r3c examples. Each transition requires exactly one boot write when the current and target boot differ. A mismatched super stops that flow. Keep GPT, vbmeta, metadata, userdata, persistent and critical radio/identity partitions out of all write plans. The [historical deploy](../../config/flash-pair-deploy.example.json) and [historical rollback](../../config/flash-pair-rollback.example.json) templates exercise the legacy boot+super policy. They are test fixtures and do not apply to r3c.

Use a private copy of the appropriate configuration and fill in the real ADB executable, serial, expected vbmeta SHA-256, artifact paths and state directory. Keep that file and journals out of Git. The three relationships are [B3/A initial deployment](../../config/flash-pair-r3-deploy.example.json), [B3/A2 preferred rollback](../../config/flash-pair-r3-rollback.example.json) and [A2/A emergency recovery](../../config/flash-pair-r3-emergency.example.json). A2 remains untested on the device. For a direct return from B3 to A use the B3/A configuration.

## Readiness and preservation

- Verify identity, charging, ADB stability, recovery access, known boot/super/vbmeta hashes and protected partition baselines. Verify recoverability of the original A boot and copies of the GPT and critical partitions.
- Use status for the current pair, transport-proof --target B3 to stream the full local payload to /dev/null in TWRP, and preflight --target B3 after the device is quiescent. A transport proof is independent of any eMMC write.
- After explicit operator authorization use deploy with the same target and the one-use preflight digest. An interrupted or mismatched readback leaves the transaction requiring investigation. Keep the original configuration and journal paired. Use the recovery preflight and reconcile paths described by the installer, with the identified state and target. Never reclassify an unknown boot as an intact normal-boot pair.
- Reboot through the installer's checked flow only after a stable, reconciled pair and the required approval. Keep DeviceConfig activity_manager/use_compaction=false in place, including for fallback A. Verify it remains active during any authorized runtime qualification. Restoring boot leaves Android's runtime data changes in place.
- Record boot status, SELinux, module initialization, Wi-Fi client, calls, hotspot, FBE/CE, root authorization and cgroup lifecycle before homologation. Physical RF/SAR and hotspot during voice calls remain open. See the [findings register](../development-history/04-findings-and-limitations.md).

A conditional technical GO from offline review supplies evidence for a separate decision about deployment. This snapshot carries no image, private configuration or runtime homologation.

## r3d authorization window

The installer checks expiry when it claims the one-use authorization. A transaction successfully claimed before expiry continues through the mandatory checks before its physical write. Acquisition does not renew or duplicate the authorization. The r3d deployment observed this distinction. Keep the original configuration, state directory and journal together.

The copies under scripts/r3d, scripts/r3d-varredura1 and scripts/r3d-varredura2 are historical regression controls. The operational source for the r3d snapshot is [scripts/flash_pair.py](../../scripts/flash_pair.py), with the hash recorded in the evidence manifest.
