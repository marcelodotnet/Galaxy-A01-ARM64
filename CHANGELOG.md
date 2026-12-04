# Changelog

## [Unreleased]

### Documentation

- Consolidate the planned DS Full, GSC and GSM architecture, with GTP, GCB and Power & Reliability assigned to GSC subsystems.
- Specify Hypervisor Protection research and Adaptive Memory Management capacity, safety, qualification and GSM controls.
- Update the official roadmap and retain the published r3d snapshot, historical qualification criteria and benchmark time bases.

## [0.3.0-r3d] - 2026-12-03

Development Snapshot · Boot-only deployment verified on the reference device · Partial runtime qualification.

- Publish the exact B3 source delta and patches 0009–0010, register reproducible build evidence, and preserve upstream licensing limits.
- Publish the final three-stage installer correction, namespace and descriptor coverage checks, mutation tests, and sanitized TWRP and readback evidence.
- Record the first complete r3d boot, stock audio version warning, runtime limits and Galaxy Clean Boot baseline.
- Adopt the project roadmap through v1.0.0, including Microserver Integration, Galaxy Security & Trust, Clean Boot & Power, Performance & Portability and Galaxy Server Manager.

## [0.3.0-r3c] - 2026-12-03

Development Snapshot · Offline Validated · Experimental · Not yet validated on-device · Not ready for production.

- Import the frozen Linux 4.9.227 ARM64 DS Full source, BakaSU kernel source at the recorded revision, patches 0001–0008, effective configuration, and offline build and packing tools. Track unredistributed local build inputs by digest.
- Record the reclaim correction, Samsung module and Wi-Fi ABI preservation, cgroup iterator regression, and BakaSU authorization and SELinux changes. Document the remaining security findings and runtime qualification.
- Publish the boot-only, schema 3 installer with recovery configurations, no-write transport proof, readback checks, and offline regressions. The installed v0.2.0 super remains the shared reference.
- Add engineering history, sanitized evidence, and the Galaxy Server Manager, Galaxy Security Core, and Galaxy Trust Protocol plans. Remove the fixed uptime wait from the future publication gates and retain functional and security qualification.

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
