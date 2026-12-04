# Galaxy A01 ARM64 — relatório de contexto técnico

- **Data de referência** — diagnóstico histórico em 27/11/2026, reinstalação em 01/12/2026 e primeiro boot B3 com validação parcial em 03/12/2026.
- **Estado** — B3 DS Full r3d em execução com a super v0.2.0 preservada, crDroid 10.13 ARM64 e NikGapps Core. A homologação permanece parcial. O primeiro boot ARM64 da v0.1.0 ocorreu em 01/12/2026. Os artefatos funcionais e registros detalhados ficam em armazenamento privado.
- **Snapshot público** — v0.3.0-r3d (03/12/2026), Development Snapshot com primeiro boot B3 e evidências parciais de runtime. A r3c histórica permanece rastreável. A v0.3.0 final exige completar a homologação funcional e de segurança.
- **Finalidade** — contexto técnico público e sanitizado para desenvolvimento incremental.
- **Escopo** — Samsung Galaxy A01 SM-A015M/DS, smartphone + minicomputador Linux + microservidor.

> As evidências combinam diagnósticos históricos, engenharia offline e leitura autorizada via ADB/TWRP. A instalação autorizada gravou somente boot/super e limpou userdata/metadata, com readback e verificações de preservação. As seções 5.7 e 5.8 distinguem os resultados históricos da validação do primeiro boot completo.

## 1. Resumo executivo

O projeto pretende reaproveitar um Galaxy A01 brasileiro de 32 GB e 2 GB de RAM, transformando-o em um dispositivo híbrido totalmente ARM64. A interface Android deverá ser moderna, completa, visualmente refinada e funcional como smartphone. Um ambiente Linux nativo em contêiner deverá permitir administração local pelo touchscreen, desktop gráfico sob demanda e serviços de rede contínuos, preservando a Play Store.

O Android original é de 32 bits, embora o processador e o kernel sejam de 64 bits. Uma GSI ARM64 não é substituição direta para o ambiente stock: precisamos de um vendor e de uma cadeia de inicialização compatíveis. O kernel stock também não possui recursos essenciais para o Droidspaces, como PID namespaces. A estratégia é estudar o vendor original e uma base ARM64 comunitária, reconstruir a imagem lógica `super` quando possível e desenvolver um kernel compatível com o modelo exato.

**Ponto de retomada.** A v0.1.0 reiniciava por kernel panic a cada ~21 minutos porque a compactação de apps do Android 14 recorre a `/proc/<pid>/reclaim` no kernel 4.9. Na v0.2.0, a mitigação temporária `activity_manager/use_compaction=false` permaneceu ativa após a instalação. A gravação exclusiva da `super` passou pelo readback integral e pela comparação das partições protegidas antes do reboot. Login Google, Play Store, FBE com CE desbloqueado, Wi-Fi em 2,4 GHz, Adreno 505 e SELinux Enforcing foram observados. A Play Store informa aparelho não certificado. Telefonia com SIMs, homologação de FRP e estabilidade em uso seguem em aberto. Consulte os registros da [v0.1.0](docs/arm64-bring-up-v0.1.0.md) e da [v0.2.0](docs/v0.2.0-hardware-gapps.md).

**Trilha do kernel.** O [histórico técnico](docs/development-history/README.md) cobre reclaim, ABI dos módulos assinados e limites de RF/SAR, cgroups e root. A implantação autorizada do B3 r3d gravou exclusivamente boot, com readback integral e preservação da super v0.2.0 e das partições verificadas. O [registro da r3d](docs/development-history/v0.3.0-r3d.md) distingue capacidades compiladas, interfaces expostas e funções homologadas. O Android iniciou com Enforcing, FBE/DE/CE, 28/28 módulos Live, Wi-Fi cliente e Adreno 505. A observação chegou a 46 min 43 s de uptime. A compactação permanece desativada com configuração persistente. Homologação física, root, contêineres, RF/SAR e recuperação real seguem pendentes.

**Planejamento aprovado.** DS Full fornece a infraestrutura de kernel, o [GSC](docs/security-core/README.md) centraliza a operação e a segurança, e o [GSM](docs/server-manager/README.md) é a interface nativa. O [roadmap](ROADMAP.md) consolida Runtime & Network na v0.4.0, Security, Trust & Hypervisor Protection na v0.5.0, Boot & Power na v0.6.0 e Memory, Performance & Portability na v0.7.0. O GSM permanece na v0.8.0, seguido pelo Release Candidate e pela versão estável. G0–G5 e S0–S7 continuam aplicáveis.

## 2. Requisitos e decisões

| ID | Requisito / decisão | Prioridade e estado |
|---|---|---|
| R01 | Android, vendor compatível e ambiente Linux em ARM64 (AArch64) | Obrigatório para o resultado final; Android ARM32 não é candidato à ROM definitiva |
| R02 | Interface Android moderna, completa e agradável, com recursos nativos de personalização | Obrigatório; não remover funções visuais apenas para reduzir RAM |
| R03 | Play Store oficial e Google Play Services | Obrigatório; GApps Core ou pacote Slim equivalente é a preferência inicial |
| R04 | Funcionar como smartphone: chamadas, SMS, dados móveis, Wi-Fi, Bluetooth, câmera, áudio, sensores e GPS | Obrigatório como meta; todos precisam de testes no aparelho |
| R05 | Dual SIM, VoLTE e demais funções de telefonia | Preservar quando tecnicamente possível; não considerar resolvido |
| R06 | Linux ARM64 em contêiner nativo, com administração local e remota | Obrigatório como meta; Droidspaces é a solução preferencial |
| R07 | Desktop Linux acessível na tela, com teclado/mouse quando suportados | Obrigatório como meta; XFCE ou LXQt sob demanda |
| R08 | Operação de serviços com tela apagada, reinicialização previsível e controle energético | Obrigatório como meta de servidor |
| R09 | SELinux Enforcing; preservar proteções térmicas e controle de acesso | Critério de segurança da versão final; não desabilitar para mascarar bugs |
| R10 | Preservar espaço em `/data` e evitar alteração física da GPT se viável | Preferência técnica; dimensionar após inspeção das imagens reais |
| R11 | Versionamento Git e desenvolvimento assistido pelo Codex | Decisão do operador; repositório deve guardar código e documentação, não dumps privados |
| R12 | Controle explícito de atualizações Android/kernel/vendor, com validação e rollback | Preferência para estabilidade; não depender de OTA não comprovada |

**Decisão de arquitetura:** Custom Vendor ARM64 como linha de desenvolvimento, sem dependência obrigatória do pacote de 7 GB. O objetivo é reaproveitar componentes compatíveis de uma base funcional, não converter binários proprietários ARM32 por simples troca de propriedades.

**ROM de referência.** crDroid 10.13 ARM64 (Android 14), a partir da GSI Vanilla com integração NikGapps Core na v0.2.0. LineageOS 21 ARM64 e Evolution X 9.9.3 ARM64 continuam como alternativas a validar por compatibilidade, manutenção, desempenho e qualidade visual.

## 3. Inventário confirmado do aparelho

Dados obtidos do diagnóstico ADB inicial, antes do desbloqueio, e dos logs subsequentes.

| Propriedade | Valor |
|---|---|
| Modelo | SM-A015M/DS (ADB: `SM-A015M`) |
| Codename | `a01q` |
| SoC / GPU | Qualcomm Snapdragon 439 / Adreno 505 (especificação do modelo) |
| CPU | ARMv8-A / ARM64, Cortex-A53 |
| RAM nominal | 2 GB |
| RAM utilizável (`MemTotal`) | 1.880.492 kB |
| RAM disponível na amostra stock (`MemAvailable`) | 505.180 kB |
| SwapTotal na amostra stock | 3.145.724 kB; tipo não confirmado por `/proc/swaps` (acesso negado) |
| Armazenamento | Variante de 32 GB eMMC; `/data` com aproximadamente 24 GiB e 20 GiB livres na amostra anterior ao reset |
| Android stock | 12 / One UI Core |
| Firmware, BL e baseband | `A015MUBS5CWI3` |
| Build | `SP1A.210812.016.A015MUBS5CWI3` |
| CSC | `ZTO` (Brasil) |
| Bootloader binary | 5 |
| Patch de segurança stock | 2023-08-01 |
| Kernel stock | `4.9.227-24347433`, compilado em 22/09/2023 |
| ABI Android stock | `armeabi-v7a,armeabi`; ABI64 não anunciada |
| `uname -m` no Android stock | `armv8l` |
| `getconf LONG_BIT` stock | 32 |
| Configuração real do kernel | `CONFIG_ARM64=y`, `CONFIG_COMPAT=y` |
| Vendor SDK / VNDK stock | 31 / 31 |
| Project Treble | `true` |
| Partições dinâmicas | `true` |
| SELinux stock | `Enforcing` |
| Recovery no último registro | TWRP `3.7.0_12-smiley` |
| Último estado validado | B3 DS Full r3d com super v0.2.0, Android ARM64, Enforcing, FBE/DE/CE, 28 módulos e homologação parcial |

**Interpretação:** `armv8l` é a visão do ambiente de 32 bits e não contradiz `CONFIG_ARM64=y`. O kernel é ARM64; o userspace Android stock é ARM32. Um Android ARM64 exige compatibilidade de HALs, linker, VNDK, SELinux, init, módulos e firmware. A disponibilidade de uma GSI ARM64 não comprova compatibilidade com o A01.

### 3.1 Estado do desbloqueio e recovery

O operador concluiu o desbloqueio após inicialmente entrar em Fastboot/Recovery/Download Mode. O ADB confirmou:

```text
ro.boot.flash.locked          = 0
ro.boot.vbmeta.device_state   = unlocked
ro.boot.verifiedbootstate     = orange
sys.oem_unlock_allowed       = 1
ro.boot.kg                   = (sem retorno)
```

O Odin 3.14.1 gravou com `PASS!` o pacote `twrp_3.7_a01q_m01q.tar`, contendo `recovery.img` (47.702.032 bytes) e `vbmeta.img` (8.640 bytes). O TAR tinha 47.713.280 bytes. Foi usado o campo AP, Auto Reboot desmarcado e sem reparticionamento. A inicialização do TWRP foi confirmada visualmente e o ADB no recovery confirmou `uid=0(root)`.

O root do recovery **não significa que o Android instalado tenha root**. Knox Warranty Bit e KG permanecem sem confirmação. O desbloqueio causou restauração de fábrica. Não presumir que os dados pessoais anteriores estejam recuperáveis.

Na leitura de 30/11/2026, ADB confirmou `recovery`, TWRP 3.7.0_12-smiley e acesso `uid=0`. O boot informa SM-A015M e `A015MUBS5CWI3`; o recovery anuncia propriedades SM-M015G/m01q. O recovery executa SELinux Permissive, com essa opção na sua linha de comando. Isso não descreve o boot stock preparado, cuja linha de comando não contém essa opção. O estado AVB ativo é `orange`; as propriedades específicas de lock não retornam valor nesse recovery.

O operador confirmou conexão direta à porta USB do PC. `usb/present=1` e `pc_port/online=1` confirmam conexão elétrica apesar de `usb/online=0`. Em 13 amostras durante leitura integral da super, a bateria variou de 3,911 a 3,998 V, a temperatura de 28,0 a 28,2 °C e VBUS de 4,114 a 5,070 V. Houve uma interrupção ADB no primeiro ensaio e retorno com uptime contínuo. SOC QG permanece 0%, com OCV salvo de 3 V divergindo da tensão instantânea. Falta de atualização do estimador em recovery é hipótese; não se concluiu bateria descarregada nem reserva de energia suficiente. Estabilizar cabo/porta/alimentação antes de gravar, sem falsificar SOC ou alterar proteções. Repetição de leitura após a reconexão: 19 amostras em 100,3 segundos, incluindo uma leitura integral da super concluída em aproximadamente 18 segundos (não carga contínua por 100 segundos), VBUS de 4,236 a 5,086 V, bateria de 3,916 a 4,001 V e 27,5 a 27,6 °C. Não houve interrupção ADB nesse ensaio e o hash integral da super coincidiu com o backup. O transporte passou no intervalo observado; reserva da bateria e alimentação suficiente continuam sem comprovação. Esse diagnóstico antecedeu a autorização expressa para instalar, formatar e reiniciar, com aceite do risco da leitura inconclusiva da bateria. Não foram alteradas proteções térmicas ou elétricas.

### 3.2 Recursos do kernel stock

| Recurso | Estado observado | Consequência |
|---|---|---|
| `CONFIG_ARM64`, `CONFIG_COMPAT` | y | Kernel 64 bits com suporte a binários 32 bits |
| `CONFIG_NAMESPACES`, `CONFIG_UTS_NS`, `CONFIG_NET_NS` | y | Suporte parcial a isolamento |
| `CONFIG_PID_NS`, `CONFIG_USER_NS` | não habilitados | PID namespace ausente é bloqueador para Droidspaces |
| `CONFIG_IPC_NS` | não apareceu no diagnóstico | Verificar diretamente no arquivo de configuração exportado |
| `CONFIG_CGROUPS`, `CONFIG_MEMCG`, `CONFIG_MEMCG_SWAP` | y | Controle de recursos parcial |
| `CONFIG_CGROUP_PIDS`, `CONFIG_CGROUP_DEVICE` | não habilitados | Necessário avaliar para contêineres e Docker |
| `CONFIG_OVERLAY_FS`, `CONFIG_SECCOMP`, `CONFIG_SECCOMP_FILTER` | y | Recursos já presentes |
| `CONFIG_BRIDGE` | y | Bridge disponível |
| `CONFIG_BRIDGE_NETFILTER` | m | Módulo; confirmar existência e carregamento |
| `CONFIG_VETH`, `CONFIG_MACVLAN`, `CONFIG_NF_TABLES` | não habilitados | Redes virtuais e nftables não disponíveis na configuração stock |
| `CONFIG_TUN`, `CONFIG_ZRAM` | y | Potencial para VPN e memória comprimida |

O arquivo `kernel-stock-config.gz` foi exportado integralmente. Usá-lo como fonte para o diff de configuração, não apenas esta tabela. Um kernel 4.9 antigo não se torna seguro ou moderno somente com a troca do Android. Docker, WireGuard, cgroups e nftables exigem verificação de implementação e versões, não apenas ativar símbolos Kconfig. Não prometer suporte a Docker atual em Linux 4.9 sem teste real.

## 4. Partições, recuperação e backups

### 4.1 Layout stock

A `super` física aponta para `/dev/block/mmcblk0p72`. O diagnóstico histórico e a leitura offline da cópia stock com `lpdump` confirmaram:

| Campo | Valor |
|---|---|
| Metadata version | 10.0 |
| Metadata max size | 65.536 bytes |
| Metadata slot count | 2 |
| Header flags | none |
| Primeiro setor lógico na `super` | 2048 |
| Alinhamento, deslocamento e bloco lógico | 1.048.576 bytes, 0 bytes e 4.096 bytes |
| Tamanho físico `super` | 3.949.985.792 bytes (3.767 MiB) |
| Grupo | `qti_dynamic_partitions` |
| Limite do grupo | 3.945.791.488 bytes |
| Partições lógicas | `system`, `vendor`, `product`, `odm` |
| Atributos | `readonly` |

Os slots 0 e 1 da imagem stock têm mapas de extents distintos. O mapa físico apresenta `boot`, `recovery`, `super` e `vbmeta` sem sufixos. A quantidade de slots LP, por si só, é insuficiente para determinar a seleção no boot ou o suporte a OTA A/B. O sufixo `b` em nomes de GSIs pode indicar system-as-root, conforme a convenção do projeto que publicou a imagem.

A `super.img` stock é uma cópia binária integral da partição física e deve permanecer intacta. Ela contém as partições lógicas stock, mas não a tabela GPT da eMMC.

### 4.2 Backups já realizados

O script PowerShell usou `adb exec-out cat` com redirecionamento binário por `cmd.exe`, validou o tamanho de cada partição com `blockdev --getsize64` e comparou SHA-256 local e remoto. Resultado registrado: **11/11 partições verificadas, 3,9 GiB no total (arredondado)**.

| Imagem | Tamanho em bytes | Resultado |
|---|---:|---|
| `efs.img` | 16.777.216 | SHA-256 igual |
| `sec_efs.img` | 16.777.216 | SHA-256 igual |
| `modemst1.img` | 4.194.304 | SHA-256 igual |
| `modemst2.img` | 4.194.304 | SHA-256 igual |
| `fsg.img` | 10.485.760 | SHA-256 igual |
| `fsc.img` | 3.407.872 | SHA-256 igual |
| `persist.img` | 33.554.432 | SHA-256 igual |
| `modem.img` | 71.823.360 | SHA-256 igual |
| `boot.img` | 67.108.864 | SHA-256 igual |
| `dtbo.img` | 8.388.608 | SHA-256 igual |
| `super.img` | 3.949.985.792 | SHA-256 igual |

Os dumps permanecem fora do checkout. Na migração para D:, a inspeção local confirmou a presença e os tamanhos das 11 imagens e recalculou seus SHA-256. Os 11 resultados coincidiram com os pares de hashes local e remoto do registro histórico. Os arquivos e os hashes individuais permanecem privados. A restauração ainda não foi testada.

Em 30/11/2026, os estados ativos de `boot`, `dtbo`, `super`, `vbmeta`, `vbmetabak`, `recovery` e `metadata` foram conferidos por tamanho e SHA-256 remoto antes e depois da leitura, com igualdade local. Os três primeiros reutilizam backups de identidade binária comprovada; os quatro restantes têm novas cópias privadas. Esse conjunto não inclui backup consistente de `userdata` nem prova de restauração.

Na preparação limpa, o operador dispensou preservação/migração dos dados pessoais. A limpeza autorizada de userdata/metadata foi executada. Os hashes de 15 partições críticas, incluindo EFS/NV/persist, keydata, keyrefuge, keystore e vbmeta, e das duas cópias da GPT permaneceram iguais antes do reboot e após o primeiro retorno ao recovery. Esse resultado refere-se à sessão de 30/11; não representa identidade binária entre todas as sessões posteriores.

A inspeção local confirmou a presença dos diagnósticos originais de configuração do kernel, propriedades Android, partições e saída de `lpdump`. As exportações brutas permanecem privadas.

Os backups de EFS, NV, persist e logs brutos podem conter identificadores e dados exclusivos do aparelho. Armazenar privadamente, de preferência com uma segunda cópia offline criptografada. Não enviar para GitHub, Codex Cloud ou serviços externos. Não restaurar EFS de outro aparelho.

### 4.3 GPT original e firmware de recuperação

| Campo | Resultado |
|---|---|
| Dispositivo físico | `/dev/block/mmcblk0` |
| Contagem e tamanho de setores | 61.071.360 setores. Setores lógicos e físicos de 512 bytes conforme o diagnóstico do operador. |
| Partições físicas | 78 |
| `super` | setores 2.017.280–9.732.095, inclusive |
| `userdata` | setores 10.530.816–61.071.319, inclusive |

O operador verificou os SHA-256 entre a origem e a cópia dos três backups GPT. No PC, os CRC32 dos dois cabeçalhos e das tabelas de entradas passaram. Os bytes do backup do `sgdisk` corresponderam ao MBR protetor, aos dois cabeçalhos e à tabela. `sgdisk --verify` retornou `No problems found` sobre uma reconstrução esparsa offline. Os hashes locais foram recalculados e guardados junto às evidências privadas.

O pacote de recuperação `A015MUBS5CWI3` / `A015MOWO5CWI3`, ZTO, Binary 5, está no acervo privado. O ZIP coincide com o SHA-256 do catálogo FWAtlas. Os cinco arquivos Odin (`AP`, `BL`, `CP`, `CSC` e `HOME_CSC`) passaram na verificação de CRC do ZIP e de MD5 dos TARs.

O `AP` forneceu `recovery` e `vbmeta` stock. `boot`, `dtbo` e as quatro partições lógicas do slot 0 coincidem byte a byte com os backups. A `super` do pacote usa extents contíguos e repete o mapa nos dois slots. O dump do aparelho preserva os mapas distintos observados no diagnóstico.

A verificação AVB com a chave embutida passou para o `vbmeta` principal e seus descritores de `boot`, `system`, `vendor`, `product` e `odm`. `recovery` e `dtbo` também passaram na verificação encadeada. Em `prism` e `optics`, a divergência do `avbtool` nos arquivos originais ficou restrita ao bloco zero. Normalizar a área de assinatura Samsung (bytes 0 a 255) apenas em memória reproduziu toda a árvore armazenada e a raiz assinada de ambas as imagens. Os payloads CSC/HOME_CSC coincidem e estão intactos. A autenticação independente da assinatura Samsung, FEC e o uso do pacote no aparelho seguem sem validação.

A restauração e o fastbootd seguem por validar. Quando houver autorização para verificar o aparelho, `fastboot getvar is-userspace` pode confirmar o modo fastbootd com a resposta `yes`. Antes de qualquer gravação, confirmar o plano de reversão, o estado do boot/recovery e a cópia independente dos backups. Preserve os dumps originais. Qualquer gravação ou reparticionamento exige autorização explícita.

### 4.4 Baseline stock offline

A `super.img` original e sua cópia no ext4 coincidiram com o SHA-256 histórico. `lpdump` leu os dois slots. `lpunpack` extraiu as quatro partições do slot 0, e `e2fsck -f -n` passou em todas. `avbtool verify_image` passou nos quatro rodapés com as chaves embutidas (`SHA256_RSA4096`). Esses testes verificam as imagens extraídas e deixam a cadeia de confiança no aparelho por validar.

O sistema stock lê como Android 12/SDK 31, com `linker` e `app_process32` ARM32 na amostra. O vendor identifica `a01q` e `SM-A015M`, declara SDK/VNDK 31 e não anuncia ABI64. As bibliotecas e os binários ARM amostrados são ELF32, com contratos VINTF para telefonia, câmera, áudio, sensores, GNSS, Wi-Fi e outros subsistemas.

## 5. Estratégia ARM64 e engenharia do vendor

### 5.1 Candidatos comunitários

| Base | Evidência anterior / característica | Estado para o projeto |
|---|---|---|
| A03CoreRooted Custom Vendor / Super 7 GB | Relatos de ARM64, Enforcing, correção posterior de baseband e limitação no segundo SIM | A publicação requer reparticionamento. Binários não inspecionados e compatibilidade Binary 5 em aberto. |
| Atul VNDK 30 / Super 5 GB | Referência histórica a vendor Android 11 ARM64 com boot correspondente | O link atual descreve um port para A11/M11 SDM450. Compatibilidade com SM-A015M Binary 5 em aberto. |
| Projeto de TI / Super Vendor ARM64 | Publicação para A015M/DS com suporte anunciado ao Android 14 | Imagem disponível e inspecionada offline. A seção 5.3 registra o conteúdo e as lacunas de compatibilidade. |
| Smiley / vendor ARM64 A015M/F/G | Referências em fórum | Arquivo e compatibilidade precisam de verificação |
| Device tree / ROM builder A01/M01 | Referências de configuração e fontes do donor | A árvore depende de vendor proprietário. O arquivo de entrada do builder e o upstream referenciado pelo workflow ficaram indisponíveis nesta verificação. |

Os nomes dos arquivos de 7 GB reportados anteriormente são `super7gb.zip`, `repartitioner-A01-7gbsuper.zip` e `repartitioner-A01-StockGPT.zip`. Não há mirror funcional confirmado. O projeto **não depende** de recuperar exatamente esses arquivos: podemos obter uma ROM ARM64 funcional para `a01q`, extrair suas partições e estudar uma base compatível, respeitando a procedência e licenças dos componentes.

### 5.2 Método de análise e construção

1. Extrair uma **cópia de trabalho** da `super.img` stock usando ferramentas AOSP verificadas (`lpdump`, `lpunpack`). Identificar imagens raw/sparse e o sistema de arquivos (EXT4/EROFS/outro) antes de manipulá-las.
2. Inventariar `vendor`, `odm`, `product` e elementos relevantes de `system`: build properties, VNDK/SDK, VINTF, HAL manifests e matrizes, scripts init, fstab, políticas SELinux, módulos, firmware e bibliotecas ELF.
3. Localizar e adquirir um donor ARM64 confiável para `a01q`, preferencialmente SM-A015M/DS. Registrar origem, licença, versão, hash e layout de partições.
4. Comparar arquiteturas ELF (`readelf`), dependências dinâmicas, manifests VINTF, HALs de telefonia, câmera, áudio, GPU, sensores, Wi-Fi, Bluetooth, GNSS e energia. Não substituir bibliotecas de forma indiscriminada nem misturar ABI incompatíveis.
5. Analisar o `boot.img` donor e stock, DTB/DTBO, fstab, ramdisk, AVB e dependências de módulos. Definir um conjunto coeso de imagens.
6. Calcular o tamanho efetivo de cada partição lógica, incluindo metadados, alinhamento, filesystem e folga. Só definir 3.767 MiB, 5 GB ou 7 GB após medir. O tamanho compactado de uma GSI não é tamanho de filesystem nem consumo de RAM.
7. Reconstruir uma `super` experimental em diretório de build, validar novamente com `lpdump`/`lpunpack`, checar tamanhos, hashes e compatibilidade, documentar alterações e rollback. Não gravar diretamente a partir de uma etapa de build.
8. Testar uma configuração de referência conhecida antes de adicionar kernel, root, otimizações ou GApps. Não combinar vários componentes desconhecidos na primeira gravação.

### 5.3 Candidato inspecionado e capacidade sem reparticionar

O arquivo do Projeto de TI tem formato Android sparse (3.125.411.136 bytes) e expande para a capacidade física stock. A metadata LP 10.0 do candidato tem um slot e usa o grupo `main`, ocupado exatamente pelas quatro partições. Os quatro ext4 passaram em `e2fsck -f -n`.

| Partição | Stock slot 0 (bytes) | Candidato (bytes) |
|---|---:|---:|
| `system` | 2.554.777.600 | 3.250.585.600 |
| `vendor` | 458.797.056 | 613.957.632 |
| `product` | 870.879.232 | 1.294.336 |
| `odm` | 4.349.952 | 4.349.952 |
| Total lógico | 3.888.803.840 | 3.870.187.520 |

O `system` do candidato é Android 12/SDK 32, com runtime `linker64` e `app_process64` AArch64. O vendor declara modelo/dispositivo genérico SDM439, SDK/VNDK 29 e ABI64 vazia na propriedade dedicada, embora contenha 591 bibliotecas em `lib64` e sete binários em `bin/hw` AArch64. A comparação estática encontrou versões VINTF de áudio 5.0 e Wi-Fi 1.3, ante 6.0 e 1.5 no stock. Os 28 módulos `.ko` do candidato declaram kernel `4.9.186-21117856`, ante `4.9.227-24347433` nos 28 módulos stock. As imagens lógicas do candidato carecem dos rodapés AVB observados no stock, e seu `fstab` contém opções AVB. Permanecem sem comprovação a procedência dos componentes, a cadeia de boot/AVB e a compatibilidade de HALs no SM-A015M/DS Binary 5.

Com `lpmake`, imagens esparsas sintéticas com payload vazio preservaram a capacidade física, o alinhamento, o limite do grupo stock e dois slots legíveis por `lpdump`. O conjunto candidato coube com 75.603.968 bytes de folga no grupo stock. A troca isolada do vendor foi rejeitada e excede o grupo em 98.172.928 bytes. As provas repetem a mesma estrutura nos dois slots gerados. Os dois mapas originais distintos permanecem no backup, e o resultado prova apenas alocação.

### 5.4 Primeiro empacotamento da v0.1.0 (histórico)

A imagem esparsa reúne o [crDroid 10.13 ARM64 Vanilla](https://github.com/naz664/crDroid_gsi/releases/tag/v2025.03.08) (Android 14, SDK 34) e as partições `vendor`, `product` e `odm` do candidato. Os 3.494.436.864 bytes de payload deixam 451.354.624 bytes no limite do grupo stock. A imagem expandida preserva 3.949.985.792 bytes de tamanho físico, parâmetros de alinhamento stock, LP 10.0 e dois slots. As cópias primárias e secundárias dos slots contêm o mesmo mapa gerado. A extração dos dois slots reproduziu as quatro entradas byte a byte, e todos os sistemas de arquivos passaram em `e2fsck -f -n`.

- **Kernel e init.** Os 28 pares de módulos AArch64 têm `vermagic` diferente, CRC incompatível para `module_layout` e chaves de assinatura divergentes. Onze pares mudam as dependências declaradas. `CONFIG_MODVERSIONS` e `CONFIG_MODULE_SIG_FORCE` estão ativos no config stock. Preservar o kernel exige testar os módulos stock assinados e adaptar a integração; módulos novos exigem ABI e assinatura aceitas. O donor tenta importar `init.SDM439.rc`, ausente na imagem, e solicita módulos em `/system/lib/modules` que o crDroid redireciona a `/system_dlkm/lib/modules`.
- **VNDK, HALs e SELinux.** O crDroid inclui o snapshot VNDK 29 para ARM32 e ARM64. A amostra de dependências ELF cobre áudio, câmera, composição gráfica, sensores, Wi-Fi e rádio, com os SONAMEs encontrados. Símbolos, namespaces, VINTF completo e HALs em execução continuam por validar. O vendor é FCM 4, e o exame das matrizes do crDroid não estabelece sozinho uma falha de compatibilidade. O `secilc` encontrou conflitos `genfscon` para `iso9660` e `udf`. Uma cópia CIL diagnóstica compilou sem as duas definições duplicadas. A política original ainda está na imagem empacotada.
- **AVB e recuperação.** O crDroid passou na verificação individual de assinatura e hashtree com a chave embutida. A raiz não coincide com `vbmeta` stock. As três imagens do donor não têm rodapés AVB, e o fstab ainda solicita AVB. O procedimento privado de instalação e reversão descreve as verificações e os limites para eventual teste autorizado.

### 5.5 Correções offline para a primeira tentativa de boot

A nova imagem inclui os 28 módulos assinados stock, com 754 CRCs de símbolos coerentes, arquivos de dependência stock e ordem resolvida. O `init` usa os caminhos e o import de `a01q`. ADSPRPC, QCE e QCEDEV são integrados ao kernel stock. A correção mantém ICE e F2FS e retira `formattable` de `metadata` no vendor e no ramdisk de boot. A comparação independente das 18 entradas CPIO confirma a preservação dos demais conteúdos e metadados, kernel e DTB. A limpeza será explícita, antes do primeiro Android; não se tentará abrir ou migrar o userdata antigo.

O formatter F2FS 1.14.0, mesma versão do recovery, foi compilado de fonte upstream e testado offline em arquivo de 25.876.738.048 bytes, com somente a feature `encrypt`. `fsck.f2fs --dry-run --no-kernel-check` passou. A metadata limpa de 33.554.432 bytes tem as mesmas features ext4 do estado ativo e passou em `e2fsck -f -n`. A reserva de footer FDE do fstab TWRP não é requisito do fstab Android ICE; o plano usa a capacidade integral de p78 e limpa seu footer antigo. Não inclui formato em keydata/keyrefuge/keystore. A análise do binário exato do vold confirmou o parser ICE/modo 127, seu consumidor em `/data` e policy v1 para API 29. A inicialização e instalação das novas chaves no TEE permanecem testes do primeiro boot, sem requisito de preservar dados anteriores.

A matriz FCM 4 stock corresponde aos sete HALs obrigatórios e a 229 requisitos aplicáveis do kernel. A análise estática de símbolos e namespaces não encontrou ausências nos fechamentos examinados. O `checkvintf --check-compat` oficial AOSP, build 16968706, retornou `COMPATIBLE`, código zero, com as extrações finais, configuração do kernel stock e 39 APEX reais, tanto com product físico quanto embarcado. Os 30 arquivos VINTF e 39 payloads APEX foram conferidos contra as imagens finais. Somente a matriz 4 stock foi adicionada; matrizes 5 e posteriores coincidem com o crDroid original. O checker não recebeu nível FCM do kernel e pula a etapa opcional de HALs não utilizados. O resultado não comprova execução dos HALs.

A política CIL corrigida compila com as opções do init e não contém domínios explicitamente permissivos no conjunto auditado. Foi retirada somente a permissão `phhsu_daemon → kernel:security setenforce`, preservando `compute_av` e os demais grants. A consulta ao binário confirma a negação e sete outras consultas sem mudança; CIL e digest foram integrados à imagem, preservando atributos/xattrs. O inventário de 8.906 entradas mostrou somente esses dois conteúdos alterados. Nenhum `neverallow` foi modificado. A verificação estrita ainda falha com 1.447 assertions, duas a menos e nenhuma nova; todas as restantes coincidem com a base anterior. A fonte oficial Android 14 confirma `-N` no init e aplicação de Enforcing em função separada. Esse resultado não impede por si só o ensaio, mas tampouco aprova a política estrita ou privilégios mínimos.

Foram desativados pontualmente quatro arquivos de init opcionais: controle remoto PHH, OTA que executava `delete-other-slot`, startup TWRP e `adb_root`. O script TWRP continha `setenforce 0`. Os consumidores PHH de hardware foram preservados; não se deve alegar que toda capacidade privilegiada herdada foi eliminada. Não foram adicionados GApps, root ou Droidspaces.

As quatro imagens lógicas foram assinadas com hashtrees SHA-256. A raiz experimental RSA4096 flags 0 é usada somente para integridade offline dos novos payloads; não é candidata ao flash deste plano. A imagem ocupa 3.507.707.904 bytes lógicos, deixando 438.083.584 bytes no grupo. A GPT não mudou, e as quatro entradas foram reextraídas e verificadas nos dois slots, com `e2fsck -f -n` bem-sucedido nas oito extrações.

O `vbmeta` ativo usa `flags=3`: sua assinatura só valida após normalização dos flags para zero em memória. Sua identidade binária foi reconfirmada via ADB e o operador o selecionou como candidato temporário, mantendo o arquivo ativo sem regravação. Isso desabilita verificação e hashtrees e evita introduzir uma raiz customizada no primeiro ensaio. O fluxo AOSP ignora descritores/chains nesse modo. A análise da libfs_mgr exata do GSI confirmou o reconhecimento de `orange`, a aceitação de erro AVB nesse estado sem o override `/metadata/gsi/dsu/avb_enforce` e o retorno disabled sem dm-verity. A metadata limpa elimina esse override. Essas evidências sustentam o candidato, sem comprovar o boot experimental Samsung. O `vbmetabak` zerado não é substituto de recuperação. Não relockar o bootloader nem instalar a raiz flags 0 das entregas anteriores.

Os artefatos, hashes, comandos de instalação, captura e rollback permanecem privados. Após autorização expressa, o staging foi criado em uma pasta nova na raiz do userdata: o caminho original em local/tmp retornou ENOKEY por depender das chaves anteriores. Boot p62 e super p72 foram gravados com código zero; SHA-256 integral de readback coincidiu e lpdump leu os dois slots LP. Após desmontagem dos aliases/MTP, somente userdata p78 foi formatado em F2FS com encrypt e metadata p71 recebeu o ext4 limpo. Fsck dry-run de userdata, e2fsck de metadata e hash integral de metadata passaram. Vbmeta não foi regravado.

A primeira reinicialização retornou ao TWRP. Last_kmsg e LK mostram o motivo reboot,shell seguido de seleção direta da partição recovery, com teclas de volume não pressionadas no registro; BCB estava vazio. Isso não prova falha do kernel crDroid. Dmesg, last_kmsg e os dois arquivos pstore disponíveis foram capturados. Os hashes de boot/super, metadata, vbmeta, 15 partições críticas e GPT permaneceram iguais nesse retorno. A [fonte de referência Samsung](https://github.com/Kernels-by-ravindu644/samsung_kernel_a015f/blob/32eae68b744b67696bcf5072816021c4ea801394/drivers/samsung/debug/sec_debug.c) sugere retenção do motivo PON para comandos não reconhecidos; ela não foi comprovada idêntica ao kernel recovery. O [caminho normal do TeamWin](https://github.com/TeamWin/android_bootable_recovery/blob/android-12.1/twrp-functions.cpp) usa motivo vazio.

O TWRP remontou userdata e recriou pastas; antes da segunda tentativa, p78 foi novamente formatado e verificado, sem remontagem posterior. Metadata limpa e boot/super idênticos foram reutilizados. O pedido explícito de reboot normal com motivo vazio foi aceito. **Boot do crDroid ainda não confirmado**: o segundo monitor encerrou cerca de 12 minutos sem detectar ADB; o inventário sem filtro também retornou zero dispositivos. A tela do aparelho ainda não foi informada. Logcat do Android, execução ARM64 e Enforcing permanecem sem verificação. ARM64 e Permissive observados no primeiro retorno pertencem ao recovery; não comprovam arquitetura ou SELinux do crDroid.

### 5.6 Reinstalação autorizada em 01/12/2026

Antes de qualquer nova gravação, a leitura confirmou ADB recovery, SM-A015M e Binary 5. EFS, SEC_EFS, persist, keydata e keyrefuge já diferiam dos hashes de 30/11; a causa permanece indeterminada. Cópias privadas do estado atual conferiram com a origem antes e depois da leitura e os cinco ext4 passaram em e2fsck somente leitura. Isso prova consistência estrutural, não integridade semântica de NV/chaves. Os originais foram preservados; essas cinco partições não foram restauradas nem modificadas por comandos desta instalação.

Os oito hashes da entrega e os três arquivos transferidos ao celular conferiram. Os quatro mappings LP estavam sem mounts, holders ou arquivos abertos nos destinos, incluindo namespaces dos processos. Somente boot p62 e super p72 receberam as imagens aprovadas. O readback SHA-256 integral passou e ambos os slots LP foram lidos diretamente da super física. Depois da desmontagem normal de userdata/MTP e confirmação de ausência de uso de p78/p71, userdata recebeu F2FS encrypt na capacidade integral, com fsck dry-run sem erros, e metadata recebeu o ext4 limpo, com e2fsck e SHA-256 integral aprovados.

Antes do reboot, boot/super/metadata e vbmeta foram novamente conferidos integralmente, userdata/metadata permaneciam desmontados, e as 15 partições críticas e ambas as GPTs eram idênticas ao baseline do início desta sessão. Essa comparação não abrange todas as outras partições. Os comandos de escrita registrados atingem somente p62/p72/p78/p71; vbmeta flags 3, recovery, dtbo e as partições críticas não foram alvos de gravação. O BCB lido não solicitava recovery. Não foram adicionados GApps, root ou Droidspaces nem alteradas proteções de energia.

Foi emitido um único comando de reboot normal com motivo vazio. O operador confirmou repetição automática dos avisos de software não oficial, bootloader desbloqueado e logo Samsung; depois retornou manualmente ao TWRP. O ADB Android não respondeu. Last_kmsg, dmesg e os dois pstore disponíveis foram capturados. Os registros retidos mostram init Android e execução do netbpfload ELF64/AArch64, cuja identidade foi conferida diretamente no system verificado, além de compilação/carregamento de SELinux e AVCs com permissive=0; isso demonstra aplicação efetiva da política, sem consulta getenforce do Android completo. O vold aplicou política CE ICE v1 em /data/data.new e verificou DE após o conflito inicial em /data/data; esse conflito não demonstrou falha fatal de FBE. Desbloqueio CE posterior, boot completo e hardware permanecem sem validação.

O bloqueador imediato está registrado: netbpfload retorna ENOENT ao executar /apex/com.android.tethering/bin/netbpfload e init reinicia com bpfloader-failed. ART/odrefresh e outros módulos CAPEX também estão ausentes do ambiente ativo, enquanto APEX não comprimidos foram ativados. A causa exata dessa diferença de ativação ainda não foi comprovada; FBE e requisitos BPF do kernel não devem ser declarados responsáveis sem evidência. Um candidato privado foi reconstruído usando os original_apex intactos dos 20 CAPEX, sem alterar os executáveis, suas assinaturas, FBE, SELinux, serviços críticos ou kernel. Os 19 outros APEX e os demais conteúdos permaneceram iguais; 8.906 entradas e seus metadados foram conferidos. AVB/hashtree e assinaturas APK passaram nos 20 pacotes. O system lógico cresceu 121.307.136 bytes, restando 316.776.448 bytes no grupo, sem mudar a super física. Oito extrações/fsck e checkvintf completo nos dois layouts passaram. O candidato foi mantido como entrega separada para o teste registrado abaixo. Isso usa o [caminho normal de APEX pré-instalado na referência AOSP](https://android.googlesource.com/platform/system/apex/+/refs/tags/android-14.0.0_r75/apexd/apexd.cpp); com vbmeta flags 3, a proteção de leitura não deve ser descrita como idêntica à de CAPEX descomprimido em data com dm-verity.

No retorno, boot/super/vbmeta continuavam byte a byte iguais aos artefatos e ambas as GPTs permaneciam idênticas. Dez das 15 partições críticas mantiveram o baseline; EFS, SEC_EFS, persist, keydata e keyrefuge mudaram durante as tentativas de boot/entrada no recovery. Novas cópias privadas ficaram estáveis em duas leituras e passaram em e2fsck somente leitura. Serviços registraram escrita em persist, mas isso não explica comprovadamente todos os deltas. Nenhuma dessas partições foi destino de comando de gravação; não houve restauração automática nem novas gravações/formatações/reboots após o retorno. Não afirmar preservação binária de todas as partições através do boot.

### 5.7 Gravação da super com APEX pré-instalados em 01/12/2026

A autorização deste teste abrangeu a nova super. Os hashes da entrega sparse e raw conferiram. O envio da imagem raw foi direto ao bloco p72, com contagem limitada ao tamanho da partição e fsync. O readback integral e os dois slots LP conferiram. Boot, vbmeta, ambas as cópias GPT e as 15 partições críticas mantiveram seus hashes. Userdata e metadata mantiveram os hashes integrais medidos após desmontagem normal no TWRP, antes da gravação. As cinco partições com diferenças históricas permaneceram no estado do baseline atual.

O operador pediu para carregar e reiniciar manualmente. O aparelho ficou no TWRP com BCB sem pedido de recovery. A captura por ADB está preparada para a reconexão após o reboot. O operador relatou retorno direto ao TWRP. Nos registros recentes, o recovery pediu Fastboot uma vez e desligamento duas vezes. O bootloader carregou recovery em cada caso, com BCB vazio na leitura posterior. Boot, super e vbmeta passaram em nova conferência integral. Naquele ponto, ainda faltava observar a ativação dos APEX, bpfloader, framework e SELinux em um boot normal.

### 5.8 Primeiro boot completo em 01/12/2026

O candidato que corrigiu os rótulos do vendor eliminou a antiga negação de acesso ao EGL nos logs e revelou a falha de inicialização KGSL/IOMMU. Substituir o `a530_pfp.fw` do doador pelos bytes do firmware de recuperação stock permitiu completar o boot no mesmo kernel, com `sys.boot_completed=1`, Enforcing e Adreno 505/GLES 3.2. O readback integral de super e a comparação independente sustentam o delta. Um reboot normal subsequente retomou o Android com CE disponível e System Server estável durante 60 segundos. O segundo reboot foi solicitado antes do encerramento das rodadas. O resultado desse reboot ficou fora da janela observada.

O shell recebeu AVC ao ler `bpf.progs_loaded`. O consumidor de rede registrou os programas BPF carregados e a inicialização dos mapas. Permanecem negações de busca em `sysfs_kgsl` para quatro domínios, mesmo no boot funcional. Telefonia e Dual SIM ficaram sem teste por ausência de SIMs. O [registro da v0.1.0](docs/arm64-bring-up-v0.1.0.md) contém a matriz observada, limites e instruções para a correção offline.

## 6. Android e experiência visual

A comparação anterior incluiu cinco famílias com imagens GSI ARM64 reportadas. Nenhuma foi testada com o futuro vendor do projeto. As escolhas não se baseiam em benchmarks reais do A01.

| ROM | Papel planejado | Observação |
|---|---|---|
| crDroid 10.13 (Android 14) | Base ARM64 da referência, com homologação parcial | GSI Vanilla na v0.1.0, com NikGapps Core integrado pela v0.2.0 |
| LineageOS 21 ARM64 | Referência mais simples para isolamento de problemas | Variantes TrebleDroid e Pre-QPR2 a investigar; `Light` não garante menor RAM, pode significar menos patches de compatibilidade |
| Evolution X 9.9.3 ARM64 | Alternativa focada em visual Pixel e personalização | Avaliar manutenção do fork, estabilidade e RAM |
| PixelOS ARM64 | Alternativa visual Pixel | GApps integradas em variantes reportadas; avaliar Slim e manutenção |
| Project Elixir ARM64 | Alternativa secundária | Disponibilidade de versões e condições de acesso precisam ser revistas |

Arquivo escolhido: `crDroid-10.13-arm64_bvN-Unofficial.img.xz`, obtido, conferido localmente e integrado à imagem experimental descrita nas seções 5.4 e 5.5. O arquivo e seus hashes permanecem no acervo privado. `arm64` é obrigatório; `a64`/`arm_binder64` corresponde a userspace de 32 bits e não atende à meta final.

**GApps:** preferência por NikGapps Core ARM64 ou GApps Slim integradas, se compatíveis com a ROM. Começar com Vanilla para medir a base é desejável, mas instalação independente de GApps em uma GSI não é garantida: verificar recovery, filesystem gravável, espaço, formato de pacote, procedimento suportado e momento de instalação. Play Integrity, certificação Google e apps bancários podem falhar em um aparelho desbloqueado/com root. Não prometer certificação ou tentar mascarar incompatibilidades como parte do baseline.

**Interface a preservar:** Material You, temas, ícones, widgets, animações, central de controle, multitarefa, gestos, acessibilidade, configurações de rede e arquivos. Otimizar serviços de fundo e sincronizações desnecessárias sem mutilar a experiência Android.

**Atualizações:** o LineageOS oficial possui atualizador, mas as GSIs comunitárias não têm OTA garantida. Verificar segurança e manutenção de cada build; não assumir que Android 14 significa patch recente. Atualizar ROM, kernel e vendor separadamente apenas quando a compatibilidade da combinação for conhecida. Não habilitar atualização cega de firmware.

## 7. Arquitetura alvo

```text
Samsung Galaxy A01 SM-A015M/DS — Snapdragon 439, 2 GB RAM
|
+-- Kernel Linux ARM64 especifico do aparelho
|   +-- Drivers de hardware e gerenciamento de energia
|   +-- Namespaces, cgroups, redes virtuais, filesystem, ZRAM
|   +-- SELinux / Seccomp / root controlado
|
+-- Vendor ARM64 + ODM + componentes de compatibilidade
|
+-- Android ARM64 (candidato: crDroid)
|   +-- Interface Android completa, telefonia, Play Store
|   +-- Tailscale, gerenciador de arquivos, navegador
|   +-- Gerenciamento local e perfis de operacao (futuro)
|
+-- Droidspaces (conteinerizacao nativa, a validar)
    +-- Alpine Linux AArch64 / OpenRC
        +-- Modo servidor: SSH, cron, Python, Nginx etc.
        +-- Modo desktop: XFCE ou LXQt sob demanda
        |   +-- Termux:X11 ou backend grafico compativel
        +-- Docker / Portainer opcionais, se kernel suportar
```

O diagrama descreve a pilha técnica e as dependências planejadas. **DS Full** fornece o kernel usado pelo Android e pelos ambientes Linux. **GSC** administra essa pilha por oito subsistemas com isolamento seletivo. **GSM** apresenta o estado e solicita operações autorizadas pela API do GSC. O Droidspaces, o vendor e o Android compartilham o kernel. O modo desktop permanece sob demanda. Consulte a [arquitetura modular](docs/security-core/architecture/README.md).

### 7.1 Kernel e root

A referência comunitária mencionada é o kernel de `ravindu644` para a família SM-A015F/G, com recursos do Droidspaces e root. Não foi demonstrada compatibilidade com SM-A015M/DS Binary 5, com o vendor ARM64 escolhido ou com crDroid. O nome do repositório ou a semelhança entre modelos não basta.

Plano: partir do código-fonte que corresponda ao modelo/firmware, identificar defconfig, DTS, toolchain e módulos, compilar um baseline reproduzível e adicionar mudanças mínimas de conteinerização em commits separados. Se o kernel comunitário for utilizado, revisar diffs e licenças. Avaliar backports de segurança e recursos de rede sem prometer atualização para kernel mainline. Selecionar um único mecanismo de root depois de validar o boot e o suporte da combinação. Manter a integração do aplicativo independente do provedor.

### 7.2 Linux, desktop e perfis

| Modo | Recursos prioritários | Política de execução |
|---|---|---|
| Smartphone | Android, telefone, câmera, mensagens, Play Store | Linux gráfico desligado; serviços mínimos em segundo plano |
| Minicomputador | Alpine, terminal, arquivos, editor, ferramentas de desenvolvimento, desktop | XFCE/LXQt sob demanda; testar X11, teclado virtual/físico e aceleração |
| Servidor | SSH, DNS/HTTP ou automações selecionadas, VPN | Tela apagada, desktop desativado, startup controlado e monitoramento |

Alpine AArch64/OpenRC é a preferência inicial pela leveza; Debian ARM64 poderá ser avaliado se compatibilidade com aplicações glibc/desktop justificar. Alpine usa musl: não presumir que todo binário ARM64 feito para glibc funcione. VirGL, áudio integrado, USB OTG, Ethernet, Bluetooth HID e saída para monitor externo dependem dos drivers/hardware e precisam de teste. Não presumir saída de vídeo por Micro USB.

Serviços candidatos: OpenSSH, Nano, Crond, Python, Nginx, Git, monitoramento, Tailscale, AdGuard Home e outros serviços realmente necessários. Docker e Portainer são opcionais, não pré-requisitos para o funcionamento inicial. Priorizar serviços nativos do Alpine em 2 GB de RAM.

### 7.3 Galaxy Server Manager

O [Galaxy Server Manager](docs/server-manager/README.md) é o aplicativo nativo planejado para gerenciar estado, perfis, Linux e desktop, serviços, rede, VPN, armazenamento, energia, inicialização, expansão de RAM, atualização, logs, backup e diagnóstico. O GSM consome a API autorizada do GSC. O GSC autentica os clientes, limita as operações e usa adaptadores para outras ROMs ARM64, famílias de kernel e provedores de privilégios. Wi-Fi continua obrigatório para a plataforma de referência. O aplicativo terá SemVer independente da ROM, e G0–G5 registram evidência por combinação.

## 8. Energia, estabilidade e segurança

O diagnóstico stock identificou Qualcomm PMI632 / `qpnp-smb5` e medidor Qualcomm QG/BMS. Interfaces visíveis em `/sys/class/power_supply`: `battery`, `bms`, `main`, `otg`, `pc_port`, `usb`. A leitura do diretório da bateria foi negada sem root. A amostra mostrou 92%, 29,5 °C, 4.256 mV, USB powered e `health: 2` (Good); temperatura máxima salva: 40,1 °C. Isso não mede desgaste ou capacidade real. Recursos nativos de limite de carga/battery life extender não foram anunciados pelo firmware.

| Meta | Plano / restrição |
|---|---|
| Carga | Testar ACC (Advanced Charging Controller) com limites iniciais sugeridos 70–80%, somente se o driver suportar; preservar proteções stock |
| Battery bypass | Investigar; interromper a carga não prova alimentação direta do sistema pelo carregador |
| AutoBoot | Investigar inicialização quando a energia voltar após desligamento total; projetos Magisk/init não validados no A01 |
| Offline charging | Relato de tela que permanece acesa ao carregar desligado em GSI ARM32 Binder64; não comprovado no ARM64 |
| Tela apagada | Testar Doze, suspensão, wakelock mínimo e permanência dos serviços; evitar manter a tela ligada como solução |
| ZRAM | Medir pressão de memória e algoritmo antes de alterar; 1 GiB foi apenas proposta anterior, não configuração aprovada nem medida |
| Temperatura | Monitorar em carga e repouso; manter proteções térmicas. Se a bateria apresentar estufamento, dano ou aquecimento anormal, interromper operação |
| Rede | VLAN de teste/isolamento, SSH por chave, VPN Tailscale se adequada, sem exposição direta de serviços administrativos |
| SELinux | Enforcing na configuração final, análise de AVCs em vez de desabilitar controles indiscriminadamente |

O aparelho desbloqueado e o kernel antigo ampliam a superfície de risco. Dados sensíveis e uso na rede principal exigem controles qualificados. Contêineres compartilham o kernel e serviços privilegiados fazem parte da superfície do host.

A pesquisa [GSC Hypervisor Protection](docs/security-core/security/hypervisor/README.md) avaliará EL2 efetivamente disponível, fronteiras de confiança e proteção por hardware, sem presumir KVM, pKVM, AVF, RKP ou atestação no A01. A especificação [AMM](docs/security-core/memory-performance/adaptive-memory/README.md) prioriza RAM física e ZRAM. A expansão em armazenamento é experimental e começa desligada. O A01 tem teto teórico de 2 GB de expansão combinada, preservada a distinção da ZRAM lógica medida de 2 GiB. A mitigação da compactação da r3d permanece em vigor.

## 9. Ambiente de desenvolvimento e migração para D:

### 9.1 Ambiente verificado

| Componente | Estado verificado nesta etapa |
|---|---|
| Checkout | `D:\Galaxy-A01\Repo`, no NTFS, acessível no WSL por `/mnt/d/Galaxy-A01/Repo` |
| Windows | Git 2.51.0.windows.1; PowerShell 7.6.9 no host de validação; Windows PowerShell 5.1 disponível para compatibilidade |
| WSL 2 | Distribuição `Ubuntu-24.04` executada explicitamente; o Ubuntu reportou 24.04.5 LTS, arquitetura x86_64 e raiz ext4 |
| Disco virtual | Registro da distribuição e `ext4.vhdx` confirmados em `D:\Galaxy-A01\WSL\Ubuntu-24.04` |
| Distribuição escolhida pelo WSL sem argumento | `docker-desktop`, que estava parada na verificação; selecionar `Ubuntu-24.04` explicitamente |
| Ferramentas disponíveis no Ubuntu | Git 2.43.0, Python 3.12.3, `nano`, `file`, `readelf`, `debugfs`, `e2fsck`, `resize2fs` e `gdisk` |
| Ferramentas instaladas para a v0.1.0 | `simg2img`/`img2simg` do `android-sdk-libsparse-utils` 34.0.4, LZ4 e unzip do Ubuntu. `lpdump`, `lpunpack`, `lpmake` e `avbtool` 1.4.0 do pacote-fonte `android-tools` 37.0.0p1, compilados ou instalados no ext4 e testados nas cópias. |
| Ferramentas Android no Windows | ADB operacional no TWRP e no Android. A captura de boot confirmou ARM64, Enforcing e desbloqueio CE. |
| Backups e recuperação | 11 imagens no D: conferidas por tamanho e SHA-256. GPT e firmware de recuperação na seção 4.3. |

O Ubuntu x86_64 é o ambiente de engenharia no PC. A meta ARM64 se refere ao aparelho. Para usar ferramentas no Ubuntu a partir do PowerShell, selecione a distribuição:

```powershell
wsl.exe --list --verbose
wsl.exe --distribution Ubuntu-24.04 --cd /mnt/d/Galaxy-A01/Repo --exec git --version
```

### 9.2 Checkout público e armazenamento local

O workspace local no D: contém o checkout `Repo/` e, em diretórios irmãos, os backups, diagnósticos originais, ferramentas, imagens, componentes privados e o VHDX. Mantenha os diretórios irmãos fora do checkout e de qualquer serviço externo.

O checkout no NTFS atende à documentação e aos testes do repositório. Use o ext4 do Ubuntu para compilações, extrações e árvores que dependem de symlinks e permissões POSIX. Para uma futura árvore de build, prefira um clone dentro do ext4 e mantenha os binários localmente.

A estrutura da fundação inclui documentação e políticas na raiz, `scripts/` para verificações do repositório, `tests/` para testes offline e `.github/workflows/` para CI. Conforme surgirem entregáveis revisados, `docs/decisions/` pode guardar ADRs, `docs/hardware/` os inventários sanitizados, `config/` os fragmentos e patches autorizados e `manifests/` a procedência publicável. Imagens, dumps, logs brutos, dados pessoais e blobs proprietários ficam fora do Git e do Git LFS.

### 9.3 Ferramentas e fluxo de trabalho

Windows: ADB/Fastboot, Odin 3.14.1, PowerShell 5.1, Git e ferramentas de extração. Odin é ferramenta distribuída por terceiros; verificar procedência. Linux/WSL: `git`, `nano`, `python3`, `readelf`, `file`, `debugfs`, `e2fsck`, `resize2fs`, `gdisk`, `parted`, `simg2img`, `img2simg`, `lpdump`, `lpunpack`, `lpmake`, `avbtool`, `unpack_bootimg`, `mkbootimg`, `dtc`, `clang`, `llvm`, `lld` e utilitários auxiliares. Verificar a disponibilidade e a versão de cada ferramenta; não presumir que todos esses binários estejam nos repositórios Ubuntu ou que o Clang atual compile diretamente o kernel legado.

O operador prefere Nano no Linux e scripts PowerShell com saída ASCII detalhada, valores atuais/desejados, logs opcionais quando aplicável e confirmação para alterações de risco. Comandos ADB/Odin ficam preferencialmente no Windows neste estágio; WSL para engenharia offline das imagens. A passagem USB ao WSL não foi configurada e não é necessária para a primeira etapa.

## 10. Versionamento e colaboração

O repositório oficial é [marcelodotnet/Galaxy-A01-ARM64](https://github.com/marcelodotnet/Galaxy-A01-ARM64), público, com `main` como branch principal. A engenharia offline da v0.1.0 partiu da fundação publicada como `v0.0.1`.

- Trabalhar em mudanças focadas e manter `main` revisada. Usar branches por objetivo como `feat/stock-image-inspection`, `feat/arm64-vendor-analysis` e `docs/decisions`.
- Aplicar Conventional Commits e Semantic Versioning conforme [CONTRIBUTING.md](CONTRIBUTING.md). A configuração de CI verifica os títulos de pull requests e a consistência das tags com a versão e o changelog.
- Registrar decisões com trade-offs em ADRs. Registrar versões de ferramentas, fontes, hashes publicáveis, comandos e resultados. Distinguir observações, relatos externos, propostas e verificações.
- Revisar o diff, o índice e os commits candidatos antes de publicar. A [política de segurança](SECURITY.md) rege a divulgação e o tratamento de informações privadas.
- Separar produção de artefatos e aplicação no aparelho. Mudanças de risco exigem verificação prévia, confirmação específica e simulação quando viável.

`VERSION` identifica o Development Snapshot 0.3.0-r3d. O [changelog](CHANGELOG.md) registra os marcos versionados e suas datas. A [licença MIT](LICENSE) cobre o material original. A [política de licenciamento](LICENSING.md) explica a preservação das licenças upstream e as restrições de redistribuição.

## 11. Ordem de retomada

### Próxima etapa — hardware e estabilidade

A r3d completou o primeiro boot B3 com a super v0.2.0 preservada. O [registro da r3d](docs/development-history/v0.3.0-r3d.md) complementa a [baseline v0.2.0](docs/v0.2.0-hardware-gapps.md). Em futuras rodadas autorizadas, observar estabilidade no uso normal e verificar chamadas, dados por SIM e os demais itens físicos em aberto. Preservar a mitigação temporária do kernel enquanto ela for necessária. Tratar avisos de GPU, FBE, FRP e certificação como diagnósticos separados das funções já observadas.

### Antes de qualquer trabalho que altere o aparelho

Confirmar disponibilidade e integridade do firmware de recuperação, geometria e backup da GPT, cópia independente dos backups e plano de reversão. Reconfirmar o estado do aparelho e recovery imediatamente antes de uma operação autorizada; fastbootd ainda não foi comprovado. A [matriz de validação](#13-matriz-de-validação-proposta) registra as evidências necessárias para as fases seguintes.

## 12. Roadmap com critérios de avanço

| Fase | Entregável | Estado / gate |
|---|---|---|
| 0 | Diagnóstico, desbloqueio, TWRP | Concluído conforme logs |
| 1 | Backups de 11 partições com hash | 11 imagens migradas e conferidas no D:; redundância e restauração pendentes |
| 2 | Ambiente WSL 2, Git e ferramentas | Ubuntu, ext4, checkout e ferramentas AOSP de imagem verificados |
| 3 | GPT original e plano de recuperação | GPT validada, firmware obtido e divergência AVB explicada. Plano privado preparado. Restauração no aparelho pendente. |
| 4 | Extração stock e inventário | Extração, ext4, ABI e AVB local verificados na cópia |
| 5 | Obtenção e engenharia de donor ARM64 | Candidato baixado e ABI AArch64 observada. Compatibilidade Binary 5 pendente. |
| 6 | Imagens ARM64 coerentes e dimensionamento | Boot/super gravados e readback verificado; userdata/metadata limpos; vbmeta ativo preservado. Operador aceitou risco de bateria inconclusiva. Runtime ICE/TEE e hardware pendentes. |
| 7 | Boot Android ARM64 e teste de hardware | Primeiro boot completo, Adreno 505 e um reboot normal verificados. Telefonia, hardware detalhado e estabilidade prolongada pendentes. |
| 8 | crDroid/GApps e escolha de interface | v0.2.0 com NikGapps Core instalada e readback confirmado. Login, Play Store e instalação de app verificados. Homologação parcial. |
| 9 | Kernel personalizado, root, Droidspaces | B3 r3d iniciou com evidências parciais. Root, isolamento e uso do Droidspaces pendentes. |
| 10 | Alpine AArch64, SSH e serviços básicos | Pendente |
| 11 | Desktop, X11, periféricos e perfis | Pendente |
| 12 | Energia, AutoBoot, estabilidade e segurança | Pendente |
| 13 | Galaxy Server Manager e documentação de manutenção | Especificação proposta. Implementação e gates G0–G5 pendentes. |

A tabela acima preserva as fases históricas. A sequência oficial de versões está no [roadmap](ROADMAP.md). A integração de microservidor cabe à v0.4.0, GST à v0.5.0, GCB/energia à v0.6.0 e GSM à v0.8.0. Os gates G0–G5 e S0–S7 acompanham evidências por combinação.

A baseline inicial GCB registra ADB em 52,7 s e boot completo em 71,0 s após a desconexão do ADB recovery. Os uptimes do kernel nessas leituras foram 33,95 s e 52,0 s. Eventos internos do Android têm sua própria origem temporal. O [plano de benchmark](docs/clean-boot/BENCHMARK.md) exige preservar essas diferenças. A meta exploratória de redução de 25%–40% aguarda implementação e comparação controlada.

Não usar percentual arbitrário como prova de progresso. A complexidade e o esforço restantes não são proporcionais ao número de etapas.

## 13. Matriz de validação proposta

| Área | Critério de aceitação / método |
|---|---|
| Boot | Vários boots e reinicializações bem-sucedidos; recovery ainda acessível; sem bootloop ou erros AVB inesperados |
| ARM64 | Android com ABI `arm64-v8a`, binário Android de 64 bits efetivamente executado e Linux `aarch64`; não se limitar a `uname` |
| Vendor | VINTF/HALs carregando, ausência de falhas críticas em logcat/dmesg, SELinux Enforcing |
| Telefonia | Chamadas recebidas/efetuadas, SMS, dados, cada SIM separadamente e simultaneamente conforme suporte; VoLTE a validar com operadora |
| Hardware | Câmeras, flash, microfone, alto-falante, áudio Bluetooth, sensores, GPS, Wi-Fi, USB e carregamento |
| Interface | Launcher, temas, widgets, gestos, multitarefa, teclado, Play Store; medir fluidez e travamentos com a mesma carga de teste |
| Memória | MemAvailable, PSS dos processos principais, ZRAM e eventos de LMK/OOM, após período padronizado de repouso e sob carga |
| Armazenamento | Espaço efetivo em `/data`, uso do contêiner e I/O; comparação com baseline stock |
| Contêiner | Check de kernel do Droidspaces, start/stop, namespaces, rede, persistência após reboot, acesso SSH e serviços OpenRC |
| Desktop | Terminal gráfico, navegador/arquivo leve, toque, teclado/mouse, áudio; avaliar software rendering/virgl separadamente |
| Energia | Tela apagada, Doze, perda/retorno de alimentação, temperatura e comportamento da bateria; AutoBoot somente com suporte comprovado |
| Rede e segurança | SSH por chave, serviços limitados à rede autorizada/VPN, firewall efetivo, root e permissões revisados |
| Estabilidade | Carga leve e combinada, teste de 24 h e posteriormente 72 h sem reinicialização inesperada, perda de serviço ou anomalia térmica |
| Recuperação | Firmware stock disponível e procedimento documentado; não testar restauração destrutiva sem autorização e necessidade |

Esses critérios são propostas de engenharia, não resultados já obtidos. Os cenários de desempenho devem usar as mesmas configurações de Google Apps, serviços e condições de teste ao comparar ROMs, quando tecnicamente possível.

## 14. Registro de riscos e bloqueadores

| Risco | Impacto | Mitigação |
|---|---|---|
| Donor ARM64 indisponível ou incompatível | Alto | Buscar base para SM-A015M/DS, analisar origem/ABI e layout antes do flash |
| GPT física e scripts de 5/7 GB | Crítico | Backup GPT, inspeção dos scripts, evitar alteração física se viável |
| Kernel comunitário de outro modelo | Alto | Confirmar fonte, DTS, defconfig, BL e módulos; build baseline, testes incrementais |
| HALs proprietários ARM32 / VNDK incompatível | Alto | Donor coerente, análise ELF/VINTF/SELinux; não simular ARM64 com propriedades |
| Perda de Dual SIM, VoLTE, câmera ou GPU | Alto | Testes de smartphone como gate; preservar configurações e usar alternativas se necessário |
| Kernel 4.9 e patches antigos | Alto | Avaliar backports e manutenção; isolamento de rede e revisão de segurança |
| 2 GB RAM | Alto | Desktop sob demanda, serviços mínimos, medir ZRAM, evitar Docker obrigatório |
| Play Integrity / Knox / root | Alto | Aceitar restrições documentadas; não prometer compatibilidade com apps sensíveis |
| Bateria antiga e operação 24/7 | Alto | Inspeção física, monitoramento e limites seguros quando suportados |
| Backups/identificadores em Git | Crítico | Repo dedicado, `.gitignore`, staging explícito, sanitização e segunda cópia privada |
| Ferramentas AOSP e de compilação incompletas | Médio | Validar procedência e disponibilidade antes de extrações e builds |

## 15. Referências e rastreabilidade

### 15.1 Evidências primárias do projeto

- Diagnóstico inicial ADB fornecido pelo operador: sistema, ABI, RAM, armazenamento, partições, SELinux e kernel. A fonte bruta é privada.
- Saída de `lpdump` fornecida pelo operador: metadata 10.0, tamanho de `super`, grupos e extents.
- Log de desbloqueio ADB: `0`, `unlocked`, `orange`, `1`.
- Capturas Odin/TWRP e `adb shell id`: gravação bem-sucedida e recovery root confirmado.
- Registro privado do backup de 11 partições, com tamanhos e hashes locais e remotos coincidentes. Conferência offline da migração nesta etapa.
- Diagnóstico energético via `dumpsys battery` e `/sys/class/power_supply`.
- Diagnósticos Windows/WSL anteriores e verificação em execução do Ubuntu, registro do VHDX e montagem do checkout nesta etapa.

### 15.2 Referências externas

As seções 4 e 5 registram as fontes reconsultadas para a v0.1.0. As demais referências são históricas. Disponibilidade, conteúdo, versões, licenças e compatibilidade devem ser verificados antes de qualquer uso.

| Tema | Referência |
|---|---|
| Guia GSI/TWRP A01 | https://github.com/TrebleDroid/treble_experimentations/wiki/Samsung-Galaxy-A01 |
| Firmware stock ZTO Binary 5 | [Catálogo FWAtlas](https://fwatlas.com/samsung/galaxy-a01-sm-a015m/a015mubs5cwi3), [referência SamFW](https://samfw.com/firmware/SM-A015M/ZTO/A015MUBS5CWI3) |
| Custom Vendor 7 GB (publicações indexadas, download não confirmado) | https://t.me/s/samsung_galaxy_m01_a01_m11_a11?before=325 |
| VNDK 30 / 5 GB | https://t.me/samsung_galaxy_m01_a01_m11_a11/224 |
| Projeto de TI, referência Super Vendor | https://www.youtube.com/watch?v=tw4nBkavZCM |
| Projeto de TI, referência LineageOS ARM64 | https://www.youtube.com/watch?v=kiVcHyIX6gU |
| Fórum A01 / ARM64 | https://4pda.to/forum/index.php?showtopic=1084521 |
| Device tree ARM64 comunitário | https://github.com/fggevhy/android_device_samsung_a01q-lineage-18.1-64bit-project-for-a01 |
| ROM Builder comunitário | https://github.com/unkSource/Custom-Rom-Builder-For-Samsung-Galaxy-A01 |
| ROM Builder fork | https://github.com/SamuraiArtem/Custom-Rom-Builder-For-Samsung-Galaxy-SDM439-SDM450 |
| crDroid GSI | https://github.com/naz664/crDroid_gsi/releases |
| LineageOS GSI | https://sourceforge.net/projects/andyyan-gsi/files/ |
| Evolution X GSI | https://github.com/mytja/treble_evo/releases |
| PixelOS GSI | https://github.com/MisterZtr/PixelOS_gsi/releases |
| Project Elixir GSI | https://sourceforge.net/projects/project-elixir/files/fourteen/gsi/ |
| Kernel comunitário A015F/G | https://github.com/Kernels-by-ravindu644/samsung_kernel_a015f |
| Droidspaces | https://github.com/ravindu644/Droidspaces-OSS ; https://www.droidspaces.org/docs/kernel-configuration.html |
| Partições dinâmicas AOSP | https://source.android.com/docs/core/ota/dynamic_partitions/implement |
| Ferramentas AOSP | [Código upstream](https://android.googlesource.com/platform/system/extras/+/master/partition_tools/README.md), [pacote-fonte verificado 37.0.0p1](https://github.com/nmeum/android-tools/releases/tag/37.0.0p1) |
| NikGapps | https://nikgapps.com/ |
| ACC | https://github.com/VR-25/acc |
| AutoBoot (investigação) | https://github.com/anasfanani/magisk-autoboot |

## 16. Instrução de retomada para o Codex

Leia [AGENTS.md](AGENTS.md) e este relatório antes de agir. Use o [roadmap público](ROADMAP.md) e a ordem da seção 11 para retomar o trabalho. Registre as evidências que sustentam cada mudança e preserve a distinção entre os diagnósticos históricos do aparelho e a validação atual do PC. Mantenha os artefatos privados fora do checkout e solicite autorização específica antes de qualquer interação que altere o aparelho.
