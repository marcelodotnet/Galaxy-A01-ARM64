# GCB safety and preservation

GCB planning follows the [project safety rules](../../AGENTS.md), [security policy](../../SECURITY.md) and [licensing policy](../../LICENSING.md). Fundamental security remains required throughout the roadmap, including development snapshots.

## Preservation requirements

Preserve SELinux Enforcing, FBE and DE/CE boundaries, stock module signature checks, MODVERSIONS, physical partition geometry and recovery assumptions. Preserve Wi-Fi client functionality, required smartphone hardware, thermal/electrical controls, calibration and regulatory configuration.

Any boot-critical implementation needs an exact source and artifact reference, scoped authorization, integrity checks and an available recovery procedure. A successful timing result must be paired with functional and security evidence. Keep the existing compaction mitigation until a separately authorized qualification establishes a replacement.

## Visual and power changes

Preserve the Samsung logo. Investigation of the two startup warnings must retain truthful security reporting. The current experimental AVB state and divergent Android properties require explicit disclosure in reports. Bootloader investigation proceeds independently of performance work.

Charge limiting, ACC, AutoBoot, watchdog and recovery controls require validated units, bounds, failure behavior and hardware semantics. Preserve credential unlock requirements and protection thresholds during startup and service recovery.

## Evidence handling

Public records may contain model-level identity, revisions, artifact digests, sanitized timings and limitations. Keep private device identifiers, accounts, credentials, raw logs, backups, operational authorization digests and private deployment configurations outside public artifacts. Distribution of binaries requires a separate license and composition review.

## Resumo em português

Preservar Enforcing, FBE/DE/CE, assinaturas, MODVERSIONS, GPT, hardware, Wi-Fi e proteções elétricas e térmicas. Investigações visuais mantêm o logo Samsung e informação verdadeira de segurança. Publicar somente evidências sanitizadas e revisar separadamente licenças de binários.
