# r3c validation evidence

**Offline validated** describes source, private artifacts and simulations inspected in the 3 December 2026 directed follow-up. No successful r3c flash/boot is claimed. The functional installed reference remains v0.2.0. Unchanged earlier findings were explicitly reused, without implying a second full review or new build.

## Private artifact identities

Payloads are not published; these hashes provide traceability.

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| B3 r3c boot | 67,108,864 | 446d007a0637172bfa945dd2400f57e4a10e394be44368f783dbc15ae17e4db6 |
| Shared v0.2.0 super | 3,949,985,792 | b8a15295e1105a8c44e79c9af1e9d3f90a937621f4887239010a450e7711af09 |
| Vendor extracted from super | 622,346,240 | f901af3021aaf1e5940d35fb7e35ad1e8c6538b563ecf98eed77bb48a0857796 |

## Confirmed offline checks

| Check | Retained independent result | Limit |
| --- | --- | --- |
| Frozen manifest | 78/78 hashes matched after resolving the retained A boot path | Not current device contents |
| Modules | 28/28 original Samsung modules statically accepted; signatures retained | Not actual initialization |
| Required versions | 1,942/1,942 stock-required CRCs matched | Not semantic proof alone |
| Actual kernel CRCs | 9,994/9,994 vmlinux values matched Module.symvers | Not all possible ABI consumers |
| Layout audit | 10,657 types: 10,648 identical, five append-only, four private scheduler; zero public breaks in scope | Not comprehensive semantic safety |
| Configuration | Same .config/Module.symvers as r3b; signature enforcement and MODVERSIONS enabled; forced load disabled | Runtime pending |
| Cgroup regression | Old extension-node conversion reproduced; fixed expression/allocation bounds passed | No concurrent device lifecycle test |
| Boot envelope | Ramdisk, DTB and command-line data preserved from A | Not boot handoff |
| Super/vendor | Original v0.2.0 super retained; actual vendor extent identity checked | Not identical to stock CWI3 vendor |
| Reproducibility | Two retained separate-directory kernel builds matched | No fresh/cross-machine build |
| Installer | 102 normal, 102 -O, 102 -OO tests passed: 306 executions | Simulated device; no physical power failure |
| BakaSU | 19/19 static checks passed | Not all security issues resolved |
| Local transport | Complete 64 MiB fragmented input accepted; truncation rejected; timeout paths rejected and local child terminated | No real TWRP/eMMC flush proof |
| Transition simulation | A→B3→A2→A under complete/reconciled/rebooting prior states: three boot writes, two archives; direct B3→A: two writes, one archive | No real recovery/rollback |

Transition counts describe the complete simulated route, not a requirement to perform extra writes. Suite counts are test executions, not independent physical trials. Reproducibility compares retained outputs; builds were not repeated to extend the review.

## Reproducible public checks

The snapshot includes the relevant consumers and checks:

- [kABI layout audit](../../scripts/15-kabi-layout-audit.py): compare DWARF type layouts rather than relying on version CRCs.
- [Cgroup extension regression](../../tests/kabi/cgroup_ext_regression.py): distinguish stock and extension list-node conversions.
- [BakaSU static checks](../../tests/kabi/bakasu_static_checks.py): verify the intended source guards, without claiming runtime containment.
- [Installer](../../scripts/flash_pair.py) and [offline installer tests](../../tests/test_flash_pair.py): test write policy, transaction/configuration binding, interruptions and transport errors.

Artifact-dependent checks require the matching private builds; absence of these payloads from the repository is intentional.

## Runtime prerequisites

Before any separately authorized first validation:

- Establish TWRP state and pass the full-size no-write transport proof on that recovery.
- Pass fresh preflight with exact private identities and no conflicting mounts/mappings/holders/descriptors.
- Confirm shared super/protected-state references; preserve recovery artifacts and original transaction configs.
- Keep compaction disabled; restrict root trust and do not incidentally exercise runtime policy editing.

An authorized write must still pass full boot readback, then boot completion, ARM64, global/domain Enforcing, signed modules, CE, graphics, Wi-Fi and hardware checks. Publishing prerequisites authorizes none of those device actions.

## Decision boundaries

Publication as an experimental source/documentation snapshot is separate from deployment authorization.

The directed follow-up supported a **conditional GO for one authorized boot-only B3 validation**, subject to real-TWRP no-write proof, fresh safety gates and restricted root/policy use. It did not establish production readiness or authorize flashing. BakaSU concerns remain high-priority security/qualification work.

There is no mandatory 24–72-hour wait for publishing this snapshot. Historical duration-based suggestions remain history, not a new publication gate. Normal-use stability tracking continues; no uptime milestone is invented.
