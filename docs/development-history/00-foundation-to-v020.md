# Foundation through v0.2.0

## Repository and platform foundation

v0.0.1 established the public repository, licensing boundaries, Conventional Commits, Semantic Versioning and offline publication checks. Project-owned code remains distinct from upstream licenses and proprietary components.

The reference Galaxy A01 SM-A015M/DS has Snapdragon 439 / Adreno 505 and 2 GB nominal RAM. Stock Android 12 userspace was ARM32, while CONFIG_ARM64 and CONFIG_COMPAT confirmed an ARM64 kernel with compatibility support. ARM64 Android required compatible vendor HALs, linker, VNDK, init and SELinux; a changed ABI property was insufficient.

The Binary 5 firmware reference is A015MUBS5CWI3. The bootloader was unlocked and TWRP 3.7.0_12-smiley installed. Recovery root is distinct from Android root. Active vbmeta flags 3 do not provide stock verified-boot assurance. TWRP-specific model properties and permissiveness do not describe Android runtime.

ADB/TWRP supplied diagnostics and authorized installation/readback. WSL Ubuntu-24.04 supplied image/kernel tools; private artifacts remained outside Git. Disk migration and maintenance did not authorize device modifications.

## Preservation and recovery preparation

The original GPT was backed up and validated: 78 physical partitions, 512-byte sectors. The physical super remains 3,949,985,792 bytes with two LP metadata slots; logical rebuilding preserved the geometry.

Boot/recovery/AVB and critical EFS/NV/modem/persist backups remained private. Equality of protected hashes applies to the measured transaction, not all later boots. Android services may legitimately write after reboot. Matching backups did not demonstrate a successful restoration.

The initial clean installation explicitly authorized userdata/metadata erasure. The v0.2.0 super-only installation preserved them. Historical permission to format is not reusable authorization.

## v0.1.0: initial ARM64 bring-up

The working stack combined crDroid 10.13 ARM64 / Android 14, a Galaxy M01 donor vendor M015GXXU3AUC2 / Android 10, and the Samsung stock kernel. Signed stock modules, VNDK/HAL compatibility, fstab/init and SELinux labels needed separate analysis.

Early boot work addressed dynamic-partition geometry/metadata, preinstalled ART/tethering APEX handling, and the BPF loading path on Linux 4.9. Boot completion did not establish that every BPF program loaded. Vendor label corrections restored applicable file contexts while preserving policy and Enforcing, rather than adding broad permissions.

Adreno initialization required a compatible a530_pfp.fw substitution. Its provenance/compatibility remained part of the engineering record; no firmware is redistributed. Samsung PARAM/BCB recovery requests were investigated independently of Android service failures: a recovery loop alone did not prove a failed kernel handoff.

The first complete ARM64 boot was recorded on 1 December 2026. Zygote, System Server, graphics, FBE/CE and SELinux Enforcing were observed. Later sampled hardware reports did not establish complete per-SIM, energy or stability qualification.

The [v0.1.0 record](../arm64-bring-up-v0.1.0.md) preserves detailed evidence, including the periodic kernel panic that motivated kernel development.

## v0.2.0: Google Play functional baseline

NikGapps Core integration used project build scripts, a small framework overlay and targeted GMS OS-update component overrides. Original installer actions were compared against the custom integration. Google binaries remain private.

The authorized 2 December super-only write passed complete readback and protected-state checks before reboot. No userdata/metadata formatting occurred. The [r3c artifact table](03-r3c-validation.md#private-artifact-identities) retains the shared super identity.

Google sign-in succeeded. The Store opened after initial setup delay; a free-app search, download, install, launch and removal were observed. A completed third-party app update was not captured. Updated Store/GMS packages in /data/app were distinguished from built-in versions.

The operator compiled only Play Store with ART speed-profile. A same-session check retained it. Five subsequent cold activity launches averaged 948.2 ms; catalog visibility averaged 3.994 s as polling upper bounds. The earlier 3,038 ms wait sample had different/incomplete conditions and cannot prove a controlled speedup. No global compilation was applied.

Wi-Fi 2.4 GHz, Adreno 505, FBE/CE and Enforcing were observed. Google reported an uncertified device. DroidGuard logged a 32-bit-library/64-bit-load-path error; the complete selection cause and attestation verdict remained unresolved. The effective FRP overlay had no authorized application UID; stock-equivalent FRP behavior was not demonstrated.

Compaction stayed disabled. Hardware without completed tests, real rollback, power consumption and broader stability remained open. RAM samples had different apps/services/uptimes and cannot isolate GApps overhead. The operator ended additional hardware test rounds. The [v0.2.0 record](../v0.2.0-hardware-gapps.md) retains precise package versions, timings, memory samples and installer limitations; r3c publication does not qualify or alter that installation.
