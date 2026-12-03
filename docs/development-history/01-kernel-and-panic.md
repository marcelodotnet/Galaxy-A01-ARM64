# Kernel provenance and the reclaim panic

## Source selection and security limits

The stock kernel runs ARM64 Android but lacks features required by the intended Droidspaces environment. Enabling IPC/PID namespaces, devices/pids controllers and networking changes interfaces used by proprietary modules. Linux 4.9 Kconfig readiness does not prove current Docker userspace, storage/networking or SELinux compatibility.

The first GitHub reference was not a faithful Samsung source snapshot: missing options, reconstructed DTS, interface differences and weakened module checks made it unsuitable as an unqualified base. It remained a selective patch/reference source.

The adopted base was official SM-A015F_12_Opensource.zip plus CWB1/CWH2 incrementals. The package declares CVK5 and Linux 4.9.227. Platform.tar.gz contains open audio sources but no Samsung pronto_wlan source.

| Input | SHA-256 |
| --- | --- |
| Official base archive | e2bb67f0afdeb2884b1daa2c524ed12e5a90819dc0bb48ab36fddbd209938279 |
| Retained incremental bundle | eb8f6ad7f8cb240341323a2f5b24f307accd7b18dbe3bac654358762486ef3ef |

Internal source identities: official import c0e3ec934, incrementals ecc6dbe70, reference 73077b0d2, candidate base 90f684e9c94005992b0529ff7a89a20cb5bcacb9. These identify development inputs, not necessarily public publication ancestry.

The official configuration matched the observed SM-A015M configuration after regional selection apart from key paths. Reference DTBs and nine overlays matched relevant stock entries byte for byte. r3c nevertheless retains installed DTB/ramdisk and does not write DTBO.

CWI3 is newer than the available CWH2 source update. CRC/layout/DTB matches do not prove complete CWI3 security equivalence. Targeted fixes include reclaim, CVE-2021-4083 and CVE-2021-33909; no complete vulnerability audit or current security-patch equivalence is claimed.

## Confirmed periodic-panic mechanism

Historical traces showed failure in reclaim_pte_range, around every 21 minutes in the observed workload. Source and disassembly identified the pointer-contract mismatch:

1. Android 14 CachedAppOptimizer uses /proc/<pid>/reclaim when newer process APIs are unavailable.
2. reclaim_write placed a VMA pointer in reclaim_walk.private.
3. reclaim_pte_range interpreted it as struct reclaim_param and dereferenced its supposed VMA.
4. This inconsistent contract caused the observed invalid access. Stock CWI3/CWH2 binaries and the official-source reference build retained the assignment.

The candidate sets rp.vma and passes &rp, preserves the separate writeback override, and advances the iterator when skipping hugetlb VMAs in the range path. This is a project correction to Samsung/CAF-derived code, not an invented upstream Linux commit.

## Mitigation remains active

The functional stock-kernel installation uses activity_manager/use_compaction=false with persistent DeviceConfig sync suppression. This stops CachedAppOptimizer exercising the known path; it does not repair the kernel or establish every other caller is harmless.

**Keep compaction disabled.** Offline inclusion of the fix does not authorize reactivation. Historical proposals to reactivate it after a timed stress run are superseded for this snapshot.

Returning to stock boot A must retain or restore the mitigation before normal use. A2 includes the fix with stock-compatible ABI but has not booted on this device; it is an unqualified recovery candidate.

## Reproducibility

Two retained r3c builds from separate source/output directories produced identical Image, Image.gz, System.map, Module.symvers and configuration. The independent follow-up compared their outputs; it did not rebuild them.

Deterministic metadata, source/debug prefix mappings and fixed build-version inputs addressed path-dependent differences. Earlier vendor experiments also fixed filesystem timestamps, but those vendors are not r3c deployment inputs.

Local repeatability with recorded toolchains/private inputs does not prove cross-machine reproducibility or redistribution rights.
