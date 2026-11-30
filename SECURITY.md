# Security policy

## Scope

The v0.0.1 foundation covers repository documentation, validation scripts, and GitHub Actions. The project currently provides no supported device builds. Report vulnerabilities in upstream Android, kernels, recoveries, or tools to their respective maintainers.

## Private reporting

Use **Report a vulnerability** on the [repository's Security Advisories page](https://github.com/marcelodotnet/Galaxy-A01-ARM64/security/advisories) if the option is available. Otherwise, use a private contact method offered by the maintainer. If none is listed, use a public issue solely to request a private channel. Keep the vulnerability details out of that issue.

Include the affected file and revision, impact, and a minimal reproduction described with sanitized or synthetic data. Keep device identifiers, credentials, dumps, and proprietary data out of reports and attachments.

## Handling device data

Keep firmware, proprietary binaries, backups, raw logs, and device-specific data in private local storage outside the checkout. This includes EFS, NV, persist, IMEI, serial numbers, signing material, and disk images. This policy also applies to issues, pull requests, CI artifacts, releases, and Git LFS. See [LICENSING.md](LICENSING.md) for redistribution rules. If sensitive data is accidentally exposed, notify the maintainer privately and revoke or rotate any exposed credentials.
