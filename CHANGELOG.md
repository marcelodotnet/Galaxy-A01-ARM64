# Changelog

## [Unreleased]

## [0.2.0] - 2026-12-03

- Integrate NikGapps Core with crDroid 10.13 ARM64 using a hash-pinned, offline build, a project-authored framework overlay, and sysconfig overrides for the base Google Play services OS-update components.
- Add the experimental TWRP super installer, offline simulations for preflight, readback and recovery, and a record of the verified super-only write and protected-partition comparison.
- Record Google sign-in, Play Store app installation and launch, the Store's ART `speed-profile` compilation, and limits on Play Protect certification and FRP validation.
- Confirm SELinux Enforcing, FBE with CE unlocked, Wi-Fi in client mode on 2.4 GHz, and Adreno 505 rendering on the reference device. Record pending hardware and stability tests.
- Document the temporary DeviceConfig mitigation for the stock kernel's app-compaction panic.

## [0.1.0] - 2026-12-01

- Record the first complete crDroid 10.13 ARM64 boot with SELinux Enforcing, stock kernel and Adreno 505 acceleration.
- Document stock PFP substitution, vendor labeling, BPF observability, FBE, and the initial reboot and hardware checks.
- Add a text-only Adreno PFP patch manifest, a local offline patch helper, and a read-only Android boot snapshot.

## [0.0.1] - 2026-11-30

- Establish the public repository foundation with English and Brazilian Portuguese READMEs, project context, and contribution and security policies.
- License original project material under MIT and document upstream licensing and proprietary redistribution limits.
- Add a roadmap for offline stock analysis, ARM64 bring-up, and native Linux workloads.
- Add Git ignore and line-ending rules, Semantic Versioning metadata, and Conventional Commits checks.
- Add offline repository tests and a GitHub Actions workflow for repository, pull-request title, and release-tag checks.

This milestone covers the repository foundation.
