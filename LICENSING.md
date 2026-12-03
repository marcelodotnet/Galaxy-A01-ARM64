# Licensing

## Original project material

The [MIT License](LICENSE) applies to the project's original code, scripts, tests, configuration, workflows, and documentation unless a file specifies other terms. Retain the copyright and permission notices when redistributing copies or substantial portions.

## Upstream and third-party material

Upstream projects retain their own licenses and copyright notices. A link, tool invocation, or workflow reference leaves the referenced project's terms in place. The repository references upstream projects and uses external tools without bundling their source or binaries. The v0.2.0 builders use a local crDroid-derived image and the [NikGapps archive identified in the manifest](patches/a01q-gapps-core-v0.2.0.json). The manifest records the input source, file paths and SHA-256 digests for local verification. The archive, extracted APKs, upstream allowlists and generated images remain local. The overlay and sysconfig source checked into this repository are project-authored material.

Before adding third-party material, verify redistribution rights for the exact files and revision. Record the source URL, revision, affected paths, and license identifier where available. Preserve the applicable license text, copyright and attribution notices, and any required notices about modifications. Meet source-distribution obligations where applicable. For patches against upstream code, review the terms of the affected files and preserve applicable notices in any copied portions.

Consult the source and licensing files for each dependency. The following upstream guides explain how licensing is identified in [AOSP](https://source.android.com/docs/setup/contribute/licenses) and the [Linux kernel](https://www.kernel.org/doc/html/latest/process/license-rules.html).

## Proprietary components and device data

The project excludes proprietary firmware, vendor blobs, Google Apps packages, and other proprietary binaries from source control, Git LFS, releases, and CI artifacts. The MIT grant covers original project material only. Possession of firmware or extraction from a device conveys no redistribution rights under the project's license. Obtain any required local components from sources authorized to provide them and follow their applicable terms.

Keep partition images, backups, raw diagnostics, credentials, and device identifiers in private local storage. See the [security policy](SECURITY.md) for handling sensitive data.
