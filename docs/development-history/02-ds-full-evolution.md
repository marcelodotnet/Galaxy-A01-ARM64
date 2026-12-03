# DS Full evolution

## Candidate sequence

| Candidate | Purpose and retained outcome |
| --- | --- |
| Reference | Official-source configuration/module comparison |
| Stability | Reclaim-only diagnostic/contingency; no required deployment |
| Root / partial DS | Isolate root/configuration effects; unqualified diagnostics |
| DS Full r1 | Full container config and rebuilt vendor; module, radio and installer risks |
| DS Full r2 | Installer/root hardening and reproducibility; port RF and runtime unresolved |
| r3 / r3b | Preserve stock kABI and v0.2.0 super; directed review still found blockers |
| r3c | Cgroup conversion, boot-only installer and root failure-path corrections; offline snapshot |
| r3d | Separate subsequent security work; excluded |

DS Full is the unique deployment line. Stability, Root and partial DS are not obligatory installations. None of that establishes daily-use qualification.

## Modules and audio

Early full configuration changed task/user, network and cgroup layouts. Signature/CRC checks alone could not resolve this. The first vendor experiment rebuilt audio and ported CAF Prima; stock/rebuilt boot-vendor crossings were incompatible normal-boot choices.

The Platform source needed recovered CAF headers; fs16xx/tfa98xx sources were unavailable. Earlier experiments removed their init requests and fixed module dependency order. Failed amplifier probes and route observations did not prove a universal hardware profile.

Read-only audio investigation examined I²C associations, ALSA and routes without active probing. r3c avoids depending on a broad absence-of-dependency claim: it retains all 28 originally signed modules in unchanged vendor, including the unavailable amplifier drivers. B3 audio/calls still need runtime tests.

## Wi-Fi and SAR

Samsung pronto_wlan source was absent. Public CAF/Prima did not include Samsung EFS/calling-power behavior. The port researched that behavior, exact commands, limits, errors, firmware acknowledgments and retries.

The port tracked per-band power limits in the firmware interface's declared dBm representation and reconstructed the stock restoration behavior. The physical meaning/effect of all firmware values, including the restoration constant, was not independently measured. Host mutexes, bounded retries and firmware acknowledgment reduce software failure modes without establishing physical exposure limits.

Logical equivalence, RSSI, throughput and operator risk acceptance do not establish RF/SAR compliance. The port is historical research, not r3c's radio candidate.

r3c reuses Samsung-signed pronto_wlan and unchanged v0.2.0 vendor. Static ABI matches do not prove unchanged timing, power management or firmware interaction.

The vendor is a **Galaxy M01 M015G AUC2 donor**, not an identical CWI3 vendor. The corrected 95-file comparison found **12 SAME, 31 DIFFERENT, 30 ONLY-STOCK, 22 ONLY-V020**.

- The module, selected WCNSS NV/configuration data and grippower.info match CWI3.
- HALs/userspace and the firmware-path INI include donor differences. An identical etc/wifi INI does not prove the driver reads it.
- Indoor-channel files differ; the Brazil row matches. The retained service observation did not advertise 5 GHz.
- WCNSS firmware in the modem partition is outside the boot-only write.

Samsung MobileAP framework behavior is absent from crDroid. **INFERRED:** the hotspot/voice calling-power request may not be emitted even with the original module. This is preexisting integration uncertainty in v0.2.0, not a demonstrated r3c regression.

| Use | Conclusion |
| --- | --- |
| Client Wi-Fi | Mandatory; historically functional v0.2.0; new-kernel association/suspend/reconnect pending |
| Hotspot | Qualification pending |
| Hotspot during voice calls | Trigger/coexistence unresolved; not qualified |
| RF/SAR | No physical compliance conclusion; laboratory evidence required |
| Final functional qualification | File identity cannot substitute for radio behavior and measured limits |

Removing Wi-Fi is not the final solution.

## kABI: layouts and semantics beyond CRCs

Patch 0005 preserves stock offsets and adds extensions to task/user/network and cgroup state. Stock cgroup IDs 0–5 stay unchanged; devices/pids use 6–7. Cgroup extension allocation follows the complete ancestor_ids array with alignment accounted for. Accessors choose stock/extension storage. The review examined sizes, alignment, sizeof-dependent allocations, embedded structures and arrays, module-used inline consumers and subsystem masks/limits, not just field offsets. Extension access retains the original reference, RCU and locking contexts; those observations are not a concurrency stress test.

Controlled GENKSYMS views preserve symbol versions but alone prove no binary compatibility. Checks also inspect real vmlinux CRCs, DWARF, modules and consumer expressions. MODULE_SIG_FORCE and MODVERSIONS remain enabled; no fabricated Module.symvers or forced load is used.

r3b exposed a semantic error despite matching CRCs: the task iterator reconstructed css_set from the wrong embedded node array for new controllers, producing a 56-byte displacement. Patch 0007 provides the symmetric conversion and regression test. Runtime creation/destruction/migration, locking/RCU, fork/exit and namespaces remain pending.

## BakaSU and Enforcing

The kernel component is BakaSU 239e1e8871b8fcd51a6e5b3002e0ba522fdd99fb. Patches 0003/0004/0006/0008 address domain permissiveness, failure propagation, runtime permissive requests and transactional credential/policy changes. The selected manager identity requires authentication.

Static checks establish those mechanisms, not complete runtime security. Broad allow ksu * * *, ioctl xperms and module-related rules retain substantial authority. Global/domain Enforcing is not least privilege; App Profile is not assumed to contain every privileged action.

The independent r3c follow-up retained concerns about indirect administrative authority associated with UID 0, and failure cleanup/locking around policy requests. These are high-level known issues without exploit reproduction. r3d work is not attributed to this snapshot.

## Installer and recovery

The coordinated installer evolved locks, early one-use preflight reservation, durable journals, full readback, partial-write recovery and reconciliation. r3b still allowed a legacy journal to plan a super write and incompletely bound configuration.

r3c explicitly enforces boot-only, schema-3 full configuration binding and a preflight-specific authorization digest. Unknown super, legacy journal, changed config or unexpected write target must stop. Shared super does not authorize writing it.

A dd fixed-count receiver could silently accept short reads. Bounded head/tee/sha256sum now validates status/hash, flushes and reads back. Full-size no-write transport proof targets a non-partition sink; it does not prove eMMC flush/persistence.

| Route | Configuration |
| --- | --- |
| A→B3, B3→A | B3/A |
| B3→A2 | B3/A2 |
| A2→A | A2/A emergency |

Unfinished transactions require their original config; completed journals are archived. The emergency config fixes the prior unrecognized-A2 route. A remains stock with compaction disabled; A2 is unbooted. Boot restoration does not undo Android runtime data/metadata writes. No extra real rollback cycle is required for snapshot publication.
