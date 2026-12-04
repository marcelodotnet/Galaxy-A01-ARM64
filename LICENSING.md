# Licensing

## Original project material

The [MIT License](LICENSE) applies to the project's original code, scripts, tests, configuration, workflows, and documentation unless a file specifies other terms. Retain the copyright and permission notices when redistributing copies or substantial portions.

## Upstream and third-party material

Upstream projects retain their own licenses and copyright notices. A link, tool invocation, or workflow reference leaves the referenced project's terms in place. The r3c source import and the r3d source delta under [kernel/](kernel/) retains upstream notices and the [Linux GPLv2 COPYING file](kernel/COPYING). Its recorded patches track the changes to the corresponding sources. The BakaSU import contains the kernel implementation and shared UAPI for the pinned revision. Its [kernel GPLv2 text](kernel/KernelSU/kernel/LICENSE), [top-level GPLv3 text](kernel/KernelSU/LICENSE), individual notices and [upstream scope statement](kernel/KernelSU/docs/README.md) govern the corresponding files. The upstream scope statement assigns GPL-3.0-or-later to the shared UAPI outside its kernel directory. Resolve and document that interface’s licensing treatment before distributing linked kernel artifacts. Original non-kernel project tooling and documentation follow MIT unless stated otherwise.

The [source provenance](docs/kernel/README.md) identifies the Samsung source packages, project revisions, BakaSU revision and patched files. The exact files in the [upstream exception inventory](profiles/a01q/upstream-text-and-assets.json) are upstream documentation assets, public verification certificates and source encoded in legacy text formats. The [local-input inventory](profiles/a01q/local-inputs.json) identifies excluded host executables and encoded firmware for which this snapshot does not grant redistribution. The r3d snapshot distributes source and reviewable evidence only. Linked kernel binaries, Android partition images and installation archives remain excluded. The published source preserves the corresponding licenses, file notices, build scripts and configuration. Restore required local inputs from sources you are authorized to use. The Git history carries the sanitized source import and change series, without upstream repository objects. The v0.2.0 builders use a local crDroid-derived image and the [NikGapps archive identified in the manifest](patches/a01q-gapps-core-v0.2.0.json). The manifest records the input source, file paths and SHA-256 digests for local verification. The archive, extracted APKs, upstream allowlists and generated images remain local. The overlay and sysconfig source checked into this repository are project-authored material.

Before adding third-party material, verify redistribution rights for the exact files and revision. Record the source URL, revision, affected paths, and license identifier where available. Preserve the applicable license text, copyright and attribution notices, and any required notices about modifications. Meet source-distribution obligations where applicable. For patches against upstream code, review the terms of the affected files and preserve applicable notices in any copied portions.

Consult the source and licensing files for each dependency. The following upstream guides explain how licensing is identified in [AOSP](https://source.android.com/docs/setup/contribute/licenses) and the [Linux kernel](https://www.kernel.org/doc/html/latest/process/license-rules.html).

## Proprietary components and device data

The project excludes proprietary firmware, vendor blobs, Google Apps packages, and other proprietary binaries from source control, Git LFS, releases, and CI artifacts. The MIT grant covers original project material only. Possession of firmware or extraction from a device conveys no redistribution rights under the project's license. Obtain any required local components from sources authorized to provide them and follow their applicable terms.

Keep partition images, backups, raw diagnostics, credentials, and device identifiers in private local storage. See the [security policy](SECURITY.md) for handling sensitive data.
