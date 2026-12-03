# Sanitized findings and qualification limits

Severity applies to the affected revision/action. A corrected historical blocker is not a current failure. Offline fixes are not passed runtime tests. Patch references map to candidate-r2 0001–0004, candidate-r3 0005–0006, candidate-r3c 0007–0008.

| ID | Revision | Severity | Finding / cause | Correction or reference | Evidence | State / limit |
| --- | --- | --- | --- | --- | --- | --- |
| PANIC-1 | Stock/v0.1–v0.2 | HIGH | Reclaim walker pointer contract mismatch | Candidate reclaim fix; compaction mitigation | Source, disassembly, historical panic | Offline fix; mitigation retained; runtime pending |
| INS-1 | r1 | BLOCKER | Concurrency/durability/preflight claim gaps | Locks, durable journal, early reservation | Interruption/persistence tests | Corrected offline; physical power loss untested |
| INS-2 | r1 | HIGH | Occupancy read failures could mean no users | Fail-closed scans | Negative/parser tests | Real recovery scan gate pending |
| ROOT-1 | r1 | HIGH | Permissive root domain and ignored errors | 0003/0004 | Source/build/static tests | Corrected offline; runtime pending |
| WIFI-1 | r1/r2 port | BLOCKER for unrestricted radio qualification | Reconstructed calling-power behavior lacked physical RF proof | Port checks improved; r3 selects original module | Source/disassembly | Port not selected; no RF/SAR compliance claim |
| AUDIO-1 | r1/r2 vendor | HIGH | Missing amplifier modules/init and dependency-order problems | Historical init/dependency fixes; r3 retains 28 originals | Init simulation/module matrix | Device routes still need B3 tests |
| REPRO-1 | r1 | MEDIUM | Paths/metadata changed output | Deterministic mappings/metadata | Two-directory comparisons | Local repeatability only |
| ABI-1 | r3/r3b | HIGH | New options changed stock-consumed layouts | 0005 extensions/accessors | DWARF/modules/CRCs | Static support; semantic runtime pending |
| CGROUP-1 | r3b | BLOCKER for validation | Wrong extension embedded-node conversion | 0007 | Reproduced 56-byte error; fixed test | Corrected offline; lifecycle pending |
| INS-3 | r3b | BLOCKER for boot-only validation | Legacy journal could plan super write | Explicit boot-only policy/gates | Negative planning/write tests | Corrected offline; unknown super stops |
| INS-4 | r3b | HIGH | Incomplete configuration/authorization binding | Schema-3 full config digest | Legacy/mutation/config-switch tests | Corrected offline; no implicit journal migration |
| INS-5 | r3b | HIGH | A2 absent from proposed A recovery config | A2/A emergency config | Emergency/chained simulation | Corrected offline; A2 unbooted |
| INS-6 | r3b | HIGH | Fixed-count receiver could accept short reads | Bounded head/tee/hash | Fragmentation/truncation tests | Local proof; TWRP proof pending |
| ROOT-2 | r3b | HIGH | Partial credential/policy failure effects | 0008 transactions | 19 static checks/source review | Improvements confirmed; not comprehensive assurance |
| ROOT-3 | r3c | HIGH | Indirect UID-0 administrative authority concern | Separate r3d work, excluded | Independent source inspection | Unresolved in snapshot; restrict root/policy use |
| ROOT-4 | r3c | HIGH | Policy-request failure cleanup/locking concern | Separate r3d work, excluded | Independent source inspection | Unresolved; no exploit reproduction published |
| WIFI-2 | v0.2/r3c docs | MEDIUM | Module equality generalized to full vendor | Corrected 95-file comparison | 12/31/30/22 categories | Documentation corrected; donor preserved |
| WIFI-3 | v0.2/r3c | HIGH for hotspot/call qualification | OEM calling-power trigger may be absent | Investigation only | Framework mismatch; inference | Not confirmed new regression; unqualified |
| SEC-1 | CWH2-derived | HIGH uncertainty | Full later-CWI3 security equivalence unproved | Targeted backports, stated limit | Source deltas | Complete security audit absent |
| GOOGLE-1 | v0.2 | MEDIUM | Uncertified device; DroidGuard ABI error | No spoofing/bypass | Operator/loader evidence | Certification/attestation unresolved |
| FRP-1 | v0.2 | HIGH qualification limit | Effective overlay has no authorized FRP app UID | Configuration preserved | Runtime overlay/service evidence | Stock-equivalent FRP not demonstrated |
| CONTAINER-1 | r3c | MEDIUM | Configuration is not functioning container stack | Future functional testing | Offline config | Droidspaces/Docker pending on Linux 4.9 |
| ROLLBACK-1 | Experiments | HIGH qualification limit | Boot replacement does not reverse runtime data | Original-config recovery; compaction mitigation | Scope/model | No real rollback claimed |

## Remaining qualification

First r3c boot, modules, cgroup concurrency, namespaces, root authorization/failure handling and App Profiles remain pending. So do Wi-Fi association/suspend/reconnect on B3, hotspot/voice coexistence and physical RF/SAR measurements.

Calls/data/Dual SIM need actual SIM tests. Remaining hardware, storage, charging, power and thermal behavior require functional checks. Droidspaces userspace and Docker/network/storage behavior need runtime evidence. Security issues, Google certification and FRP remain explicit limitations.

Working cameras/microphone or Store login do not close unrelated items. Normal-use stability tracking continues without a mandatory fixed publication wait. This offline work leaves the functional v0.2.0 installation untouched.
