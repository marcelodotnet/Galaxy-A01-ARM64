# GSC Adaptive Memory Management

Adaptive Memory Management (AMM) is the planned memory subsystem of **GSC Memory & Performance**, consolidated in v0.7.0. Its goal is to retain more applications and light Linux services while preserving Android responsiveness, confidentiality and storage durability. GSC manages its policy and lifecycle through the central API. AMM has no dedicated resident daemon. All capabilities, tuning and storage expansion described here await implementation and qualification.

The reference Galaxy A01 has nominal 2 GB RAM and 32 GB eMMC. Its existing ZRAM has 2 GiB of logical capacity. Those observations do not establish support for a storage-swap backend, live resizing, microSD swap, PSI or ZRAM Writeback on Samsung Linux 4.9.227. Each backend and adapter requires evidence on the exact ROM, kernel, filesystem, encryption and media combination.

See the [GSC architecture](../../README.md), [GSM interface](../../../server-manager/README.md) and [official roadmap](../../../../ROADMAP.md).

## Memory architecture and capability inventory

Use physical RAM for active pages, ZRAM for compressed pages, and qualified storage swap as a complementary layer. Storage swap increases virtual-memory backing capacity. Its latency and bandwidth differ from physical RAM. ZRAM itself consumes physical memory for compressed pages and metadata, so its logical capacity must never be added to physical RAM as independent physical capacity.

Inventory the running kernel configuration, effective interfaces, available algorithms and supported operations before proposing a profile. Evaluate LZ4, ZSTD and other algorithms actually exposed by that platform. Investigate PSI, LMKD, swappiness, memory cgroups, swap priorities, ZRAM Writeback and compatible alternatives individually. A version string or a configuration symbol alone supplies insufficient evidence for an operational control.

The future adaptive policy must combine memory pressure, application retention, LMKD/OOM events, service limits, CPU use, I/O contention, temperature, energy and observed thrashing. Apply per-service memory and CPU limits through qualified adapters. Avoid conflicting ownership with Android's LMKD, cgroups or existing memory policies. Report unavailable and unknown capabilities explicitly.

## Capacity policy and units

Storage expansion is **experimental and disabled by default** until qualification. The configured maximum is a ceiling, with the chosen size justified by workload and device evidence.

All capacity calculations use integer bytes. In this specification **1 GB = 1,000,000,000 bytes** and **1 GiB = 1,073,741,824 bytes**. The selector exposes integer GB in steps of 1 GB. Convert any source measurement explicitly before calculation. Record the nominal installed-RAM source and its unit convention in the device profile. Physical-RAM capacity comes from trustworthy device inventory or validated hardware information. MemAvailable measures instantaneous availability and cannot define that capacity. MemTotal may help establish a conservative lower bound when installed capacity cannot be established, with reserved-memory and unit limitations recorded.

Use the installed physical RAM as the policy reference, independent of currently free RAM. Where the source leaves installed capacity uncertain, choose a documented conservative bound and reduce or suppress unqualified choices.

| Symbol | Meaning in bytes |
| --- | --- |
| R | Validated installed physical-RAM capacity, or the documented conservative policy bound |
| I | Total internal-storage capacity, with the source and capacity scope recorded |
| S | Effective usable capacity of the identified microSD |
| F | Storage actually available for expansion after existing use and minimum safety reserves |
| F_internal / F_microSD | The corresponding available budgets on each individual medium |

Reserve space for normal Android and Linux operation, updates, filesystem metadata and the qualified recovery policy. Compute separate budgets for separate media. A free-space budget on one medium cannot cover a shortage on another. Revalidate those budgets immediately before any future application operation.

Define the integer-GB selector conversion as:

~~~text
GB = 1,000,000,000 bytes
selectable_bytes(limit) = floor(max(0, limit) / GB) * GB

internal_limit = selectable_bytes(min(R, floor(I / 10), F_internal))
microSD_limit = selectable_bytes(min(R, S, F_microSD))

0 <= swap_internal <= internal_limit
0 <= swap_microSD <= microSD_limit
swap_internal + swap_microSD <= selectable_bytes(R)
swap_internal + swap_microSD <= F
swap_internal <= floor(I / 10)
~~~

For a single medium these are the requested formulas min(R, I × 0.10, F) for internal expansion and min(R, S, F) for microSD expansion, rounded down to whole GB. In hybrid mode, F is the total usable budget for the selected combination, with both per-medium limits enforced. Any shared storage accounting must avoid counting the same free bytes twice. Existing active expansion is accounted for when evaluating a change.

The combined expansion in storage is capped at **100% of installed physical RAM**. Physical RAM plus nominal storage expansion therefore reaches at most twice the physical-RAM reference. ZRAM is reported separately and does not consume this storage-expansion allowance. This policy supersedes earlier proposals permitting storage expansion equal to 200% of physical RAM.

The internal contribution is capped at an additional 10% of total internal-storage capacity. The microSD contribution has no 10% percentage ceiling and remains subject to its usable space, reserves and the global RAM cap. Hybrid expansion respects both the internal ceiling and the combined cap. Reduce all theoretical ceilings when encryption, filesystem behavior, temperature, performance, media health or safety requires it.

## Required theoretical examples

All table values use decimal GB and assume sufficient qualified free space on the chosen medium. They are theoretical ceilings.

| Physical RAM | Total internal storage | Maximum internal expansion | Maximum microSD expansion |
| --- | --- | --- | --- |
| 2 GB | 32 GB | 2 GB | 2 GB |
| 4 GB | 32 GB | 3 GB | 4 GB |
| 4 GB | 64 GB | 4 GB | 4 GB |
| 8 GB | 64 GB | 6 GB | 8 GB |
| 8 GB | 128 GB | 8 GB | 8 GB |
| 12 GB | 128 GB | 12 GB | 12 GB |
| 16 GB | 128 GB | 12 GB | 16 GB |
| 16 GB | 256 GB | 16 GB | 16 GB |

For the nominal Galaxy A01 reference, the future selector offers **Off, 1 GB and 2 GB** only when the chosen backend can safely provide them. The maximum hybrid expansion is 2 GB combined. Valid examples are 1 GB internal plus 1 GB microSD, 2 GB internal plus 0 GB microSD, or 0 GB internal plus 2 GB microSD. A configuration of 2 GB internal plus 2 GB microSD exceeds the global cap and must be rejected. The separately reported existing 2 GiB logical ZRAM is 2,147,483,648 bytes and remains distinct from these decimal-GB choices.

## Capacity changes and Hot Swap

GSC automatically detects whether dynamic capacity changes are supported and safe. Detection covers swapon/swapoff support, kernel and filesystem behavior, media compatibility and identity, available memory for page relocation, current memory pressure, I/O integrity, free space, encryption, thermal state and service availability. A UI setting cannot establish Hot Swap support.

Track **desired**, **pending** and **effectively active** configuration independently. Bind changes to the authenticated caller, selected medium, policy revision and observed configuration. Serialize conflicting requests. Record each completed step and any partial effects so interrupted operations can be reconciled against runtime state without assuming that the desired state became active.

A future qualified live change may increase capacity, reduce it when pages can be safely relocated, or migrate between media. Every transition must preserve the combined storage-expansion cap, including any overlap of active backends. Temporary allocation also needs its own free-space and reserve checks. If a migration cannot keep the cap and sufficient relocation headroom, use the pending-next-boot path.

Never force swapoff when page relocation risks OOM or loss of Android or service availability. Revalidate conditions before each consequential step. Verify the active backend identities, sizes, priorities and encryption after the operation. Mark partial or failed outcomes accurately. Only offer rollback where the reverse transition is itself supported and safe.

When live application is unavailable or unsafe, retain the active configuration and prepare a validated pending configuration for the next boot. Inform the operator that reboot is required and obtain specific authorization. Apply the pending change during that authorized initialization, recheck media and dependencies, then verify the effective result. Configuration persistence and a queued operation cannot authorize an automatic device reboot.

## Internal storage and microSD

Investigate swapfile support specifically in the Samsung F2FS implementation and its interaction with the intended encryption layer. Modern F2FS or upstream Linux support must not be assumed to exist in the reference kernel. Investigate encrypted block backends and qualified alternatives separately. FBE protecting application files does not establish confidentiality for every swap backend.

A microSD backend requires unequivocal media identification, qualified filesystem support, adequate capacity, encryption of swapped pages, integrity and I/O-error monitoring, wear controls, appropriate swap priority and availability checks. Public reports must sanitize media identifiers.

Block normal logical ejection while the card contains active swap. Safe ejection requires successful removal of the swap dependency with sufficient memory and continued service availability. Physical card removal remains possible despite the UI guard. Detect unexpected removal and preserve diagnostic evidence. Treat lost active swap as a serious availability event, report the affected state and follow a qualified contingency procedure. Recovery success cannot be assumed.

Capacity Hot Swap does not grant permission to remove a card with active swap. Do not format media automatically. Partition creation or changes require specific authorization. Suppress the microSD option when its safety, encryption, integrity or performance criteria are unmet.

In automatic hybrid mode, GSC distributes the selected total between qualified media using measured performance, compatibility, security and availability. The policy must report the actual allocation and respect every per-medium and combined bound.

## Confidentiality, durability and operating safeguards

Preserve SELinux Enforcing, FBE, Android availability, Linux-service stability, thermal protections and storage integrity. Qualify encryption, key custody, DE/CE lifecycle and key loss behavior for each swap path. Sensitive pages must not persist in storage through an unqualified plaintext backend. Before-unlock activation must respect the actual availability of keys and approved DE configuration.

Measure swap-in/out latency and volume, ZRAM use, write amplification, eMMC/microSD wear, I/O contention, thermal pressure and energy. Investigate bounded write budgets, rate limits and policies that stop further expansion or degrade gracefully when storage health or available reserves deteriorate. Safe deactivation still depends on relocation headroom.

Investigate ZRAM Writeback separately, including backing-store encryption, supported kernel interfaces, accounting and write limits. Ensure it cannot bypass the global storage-expansion policy or conceal storage consumption behind the separately reported ZRAM size. Its interaction with explicit storage swap requires a documented accounting design before qualification.

The adaptive controller must detect thrashing and reject a profile that gains nominal capacity at the cost of substantial responsiveness, safety, stability or storage durability. Protect critical thermal and electrical controls independently of the central daemon. The maximum allowable expansion is never an automatic recommendation.

## GSM interface plan

The planned native navigation is **Configurações > Memória e desempenho > Expansão de RAM**. GSM displays capability results and submits an explicitly confirmed operation to GSC through its authorized API.

~~~text
Expansão de RAM
RAM física: 2 GB
Desligado         1 GB         2 GB
    ●──────────────●────────────●
Local da expansão:
( ) Armazenamento interno
( ) Cartão microSD
( ) Automático — híbrido
Expansão selecionada: 2 GB
Método de aplicação:
Automático
[ Aplicar ]
~~~

The slider has discrete 1 GB increments and displays **Desligado** at zero. Size its range from the current device profile and qualified backend. Hide or disable unavailable positions and show the reason for a limitation. The selection may change when the medium changes. No offered position may exceed the combined cap.

Display physical RAM, logical ZRAM and its actual memory consumption, selected expansion, effectively active expansion, source media, hybrid allocation and pending settings separately. State whether the validated change can apply live or needs an authorized reboot. Show the detected application method and actual result.

Dragging the slider changes only the selection. Apply only after explicit operator confirmation. GSC detects Hot Swap automatically, and GSM must not present it as a manually guaranteed capability. After submission, show progress, partial effects, failure or verified completion using the same state model as the CLI.

## Milestones AMM-01–23

| Milestone | Planned objective |
| --- | --- |
| AMM-01 | Inventory actual kernel capabilities |
| AMM-02 | Benchmark RAM and ZRAM |
| AMM-03 | Qualify compression algorithms |
| AMM-04 | Investigate swap compatibility with Samsung F2FS |
| AMM-05 | Investigate ZRAM Writeback |
| AMM-06 | Qualify encrypted swap |
| AMM-07 | Develop adaptive management |
| AMM-08 | Integrate with LMKD and cgroups |
| AMM-09 | Protect against wear and thrashing |
| AMM-10 | Benchmark and qualify behavior |
| AMM-11 | Qualify dynamic capacity changes |
| AMM-12 | Enforce the 100% physical-RAM cap |
| AMM-13 | Enforce the 10% internal-storage cap |
| AMM-14 | Qualify microSD expansion |
| AMM-15 | Qualify hybrid expansion |
| AMM-16 | Qualify safe migration between media |
| AMM-17 | Protect normal logical ejection |
| AMM-18 | Integrate with GSM |
| AMM-19 | Provide integer selection and the discrete slider |
| AMM-20 | Detect Hot Swap automatically |
| AMM-21 | Provide the authorized next-boot alternative |
| AMM-22 | Persist pending configuration safely |
| AMM-23 | Verify the effectively active capacity |

## Qualification evidence

Compare the same workload with storage expansion off and with each proposed profile. Record the exact ROM, kernel, memory policy, backend, encryption, medium and reserve configuration. Distinguish planned, configured, exposed, functionally tested and qualified features. The [G0–G5 gates](../../../server-manager/README.md#acceptance-criteria-g0g5) and [S0–S7 tracks](../../README.md#security-stages-s0s7) continue to govern the applicable functional and security evidence.

Measure application retention, LMKD terminations, OOM events, memory pressure, cold/warm application launch times, UI responsiveness, I/O latency, swap-in/out, ZRAM utilization, writes, temperature, energy and Linux-service stability. Include Doze, safe capacity reduction, media migration, authorized next-boot application, interruption/reconciliation, exhausted reserves, missing keys, I/O failure and unexpected microSD removal. Device reboot and destructive or state-changing failure injection require their own authorization.

Reject configurations that increase nominal backing capacity while materially compromising responsiveness, confidentiality, stability or durability. Publish measured limits and unresolved failures with the evidence. No AMM implementation, activation, tuning, media change or runtime qualification is performed by this document.

## Planejamento em português

O AMM integra o **GSC Memory & Performance**, com consolidação prevista na v0.7.0 e sem daemon residente próprio. O planejamento prioriza RAM física e ZRAM, adicionando swap interno, microSD ou híbrido somente após homologação da combinação exata de kernel, mídia, sistema de arquivos e criptografia. Linux 4.9.227 exige inventário específico de recursos como PSI, algoritmos, F2FS e ZRAM Writeback.

Todos os cálculos usam bytes inteiros, com **1 GB = 1.000.000.000 bytes** e **1 GiB = 1.073.741.824 bytes**. A capacidade física vem de uma fonte confiável e documentada do aparelho, com limite conservador quando houver dúvida. MemAvailable não define a RAM instalada. A expansão combinada em armazenamento fica limitada a **100% da RAM física**. A contribuição interna também fica limitada a **10% da capacidade total interna**, com arredondamento sempre para baixo. MicroSD respeita o limite global, o espaço utilizável e as reservas. ZRAM aparece separadamente e consome RAM real conforme o uso.

No Galaxy A01 nominal de 2 GB/32 GB, as opções condicionais são **Desligado, 1 GB e 2 GB**. O máximo híbrido é 2 GB combinados. A ZRAM existente de 2 GiB lógicos conserva sua unidade própria. Os oito exemplos da tabela são tetos teóricos e devem ser reduzidos conforme espaço, segurança, criptografia, temperatura e desempenho.

O Hot Swap é detectado pelo GSC. Estados desejado, pendente e efetivamente ativo ficam separados. A aplicação deve ser serializada, verificável e capaz de informar efeitos parciais. Redução e migração exigem memória de realocação suficiente. Quando a transição não for segura, preservar a configuração ativa e preparar a alternativa para o próximo boot autorizado. Nunca forçar swapoff com risco de OOM nem reiniciar automaticamente.

A expansão em microSD exige identidade inequívoca, criptografia, integridade, monitoramento de erros, desgaste e prioridade qualificada. Bloquear a ejeção lógica normal com swap ativo, reconhecendo que a remoção física ainda é possível. Não formatar nem particionar automaticamente. FBE não comprova proteção de todos os backends de swap. Páginas sensíveis precisam de proteção qualificada.

A interface **Configurações > Memória e desempenho > Expansão de RAM** usa a barra discreta em passos de 1 GB do esboço acima. Zero mostra Desligado. Seleção, capacidade ativa, ZRAM, mídia, limitações e alterações pendentes ficam visíveis. Arrastar a barra não aplica mudanças. O botão Aplicar exige confirmação explícita e informa quando será necessário reboot autorizado.

Os marcos AMM-01–23 e a matriz de medição cobrem capacidade, segurança, LMKD/cgroups, compressão, desgaste, thrashing, uso em Doze, falhas de mídia e recuperação. A expansão permanece experimental e desativada por padrão até homologação. O teto máximo permitido não é recomendação automática.
