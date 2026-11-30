# Galaxy A01 ARM64 — relatório de contexto técnico

- **Data de referência do diagnóstico histórico** — 27/11/2026
- **Estado** — fundação pública v0.0.1. O ambiente Windows/WSL e os backups migrados foram verificados. O estado do aparelho foi herdado dos diagnósticos históricos.
- **Finalidade** — contexto técnico público e sanitizado para desenvolvimento incremental.
- **Escopo** — Samsung Galaxy A01 SM-A015M/DS, smartphone + minicomputador Linux + microservidor.

> O contexto do aparelho deriva de diagnósticos fornecidos pelo operador. Nesta etapa, a validação foi realizada no PC, sem interação com o aparelho. Nenhuma ROM ARM64, vendor alternativo ou kernel de contêiner foi instalado ou validado até o último registro. Links comunitários são referências históricas e devem ser revalidados antes de qualquer uso.

## 1. Resumo executivo

O projeto pretende reaproveitar um Galaxy A01 brasileiro de 32 GB e 2 GB de RAM, transformando-o em um dispositivo híbrido totalmente ARM64. A interface Android deverá ser moderna, completa, visualmente refinada e funcional como smartphone. Um ambiente Linux nativo em contêiner deverá permitir administração local pelo touchscreen, desktop gráfico sob demanda e serviços de rede contínuos, preservando a Play Store.

O Android original é de 32 bits, embora o processador e o kernel sejam de 64 bits. Uma GSI ARM64 não é substituição direta para o ambiente stock: precisamos de um vendor e de uma cadeia de inicialização compatíveis. O kernel stock também não possui recursos essenciais para o Droidspaces, como PID namespaces. A estratégia é estudar o vendor original e uma base ARM64 comunitária, reconstruir a imagem lógica `super` quando possível e desenvolver um kernel compatível com o modelo exato.

**Ponto de retomada:** após a fundação v0.0.1, preparar as ferramentas AOSP e analisar uma cópia de trabalho da imagem stock offline. A seleção do donor ARM64 permanece aberta porque os links do Custom Vendor de 7 GB não forneceram um download funcional confirmado.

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

**ROM preferencial para o primeiro teste:** crDroid 10.13 ARM64 Vanilla (Android 14). LineageOS 21 ARM64 e Evolution X 9.9.3 ARM64 são alternativas. A escolha final dependerá de compatibilidade, manutenção, desempenho real e qualidade visual.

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
| Último estado físico confirmado do aparelho | TWRP, ADB `recovery`, root `uid=0` |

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

O root do recovery **não significa que o Android instalado tenha root**. A condição atual do Knox Warranty Bit, o estado atual de KG e a configuração exata de AVB do `vbmeta.img` não foram inspecionados. O desbloqueio causou restauração de fábrica. Não presumir que os dados pessoais anteriores estejam recuperáveis.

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

A `super` física aponta para `/dev/block/mmcblk0p72`. O `lpdump` original foi executado com sucesso e reportou:

| Campo | Valor |
|---|---|
| Metadata version | 10.0 |
| Metadata max size | 65.536 bytes |
| Metadata slot count | 2 |
| Header flags | none |
| Primeiro setor utilizável indicado | 2048 |
| Tamanho físico `super` | 3.949.985.792 bytes (3.767 MiB) |
| Grupo | `qti_dynamic_partitions` |
| Limite do grupo | 3.945.791.488 bytes |
| Partições lógicas | `system`, `vendor`, `product`, `odm` |
| Atributos | `readonly` |

Os metadados com dois slots não comprovam que o telefone seja um dispositivo A/B com slots de boot físicos. O mapa original apresenta partições `boot`, `recovery`, `super` e `vbmeta` sem sufixos de slot. Confirmar o esquema com os metadados e o fastbootd antes de construir imagens. A designação `b` em nomes de GSIs costuma se referir ao layout system-as-root do projeto; não inferir capacidade de OTA A/B a partir dela.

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

A inspeção local confirmou a presença dos diagnósticos originais de configuração do kernel, propriedades Android, partições e saída de `lpdump`. As exportações brutas permanecem privadas.

Os backups de EFS, NV, persist e logs brutos podem conter identificadores e dados exclusivos do aparelho. Armazenar privadamente, de preferência com uma segunda cópia offline criptografada. Não enviar para GitHub, Codex Cloud ou serviços externos. Não restaurar EFS de outro aparelho.

### 4.3 Pendências antes de reparticionar

- Confirmar o pacote de recuperação completo do firmware `A015MUBS5CWI3` (AP, BL, CP, CSC) e sua integridade. A conversa não comprovou que esse download foi concluído.
- Confirmar a disponibilidade de `sgdisk` ou outra ferramenta confiável no TWRP; obter geometria física e tamanho de setor da eMMC.
- Salvar GPT primária e secundária/backup com uma ferramenta adequada; registrar a tabela e validar CRCs/layout. Se usar leitura bruta, derivar offsets e tamanhos do cabeçalho GPT real, sem assumir valores fixos.
- Confirmar fastbootd (`fastboot getvar is-userspace` deve indicar `yes` quando disponível). Nenhum resultado desse teste foi fornecido até agora.
- Não usar o backup de `super` como se fosse uma imagem integral do disco. `recovery` e `vbmeta` stock não foram salvos antes da gravação do TWRP; procurar as versões originais no firmware. A restauração dos backups ainda não foi testada.
- Não executar reparticionadores, `flash`, `erase`, `delete-logical-partition`, format data ou scripts que gravem blocos até análise, plano de rollback e aprovação explícita do operador.

## 5. Estratégia ARM64 e engenharia do vendor

### 5.1 Candidatos comunitários

| Base | Evidência anterior / característica | Estado para o projeto |
|---|---|---|
| A03CoreRooted Custom Vendor / Super 7 GB | Relatos comunitários de ARM64, Enforcing, correção de baseband em imagens posteriores e limitação de segundo SIM | Links de download reportados indisponíveis; binários não obtidos/inspecionados; manter como referência, não instalar |
| Atul VNDK 30 / Super 5 GB | Relatos de vendor Android 11, ARM64, uso de boot correspondente | Compatibilidade com SM-A015M Binary 5 não demonstrada |
| Projeto de TI / Super Vendor ARM64 | Vídeo em português apontado como compatível com SM-A015M/DS e Android 14 | Links da descrição não foram recuperados/verificados; prioridade de busca pelo modelo exato |
| Smiley / vendor ARM64 A015M/F/G | Referências em fórum | Arquivo e compatibilidade precisam de verificação |
| Device tree / ROM builder A01/M01 | Repositórios de desenvolvimento comunitário para investigar configuração e fontes do donor | Não validados; não executar scripts sem revisão |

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

**Bloqueador fundamental:** um donor ARM64 funcional ainda não está em mãos. A inspeção stock pode começar sem ele, mas a construção de um vendor ARM64 completo não pode ser dada como resolvida. Propriedades `ro.product.cpu.abilist`, ajustes de VNDK e patches de SELinux não transformam bibliotecas ARM32 em ARM64.

## 6. Android e experiência visual

A comparação anterior incluiu cinco famílias com imagens GSI ARM64 reportadas. Nenhuma foi testada com o futuro vendor do projeto. As escolhas não se baseiam em benchmarks reais do A01.

| ROM | Papel planejado | Observação |
|---|---|---|
| crDroid 10.13 (Android 14) | Primeira candidata; visual e personalização | GSI Vanilla / GApps Slim reportadas; confirmar arquivo, data, patch e compatibilidade |
| LineageOS 21 ARM64 | Referência mais simples para isolamento de problemas | Variantes TrebleDroid e Pre-QPR2 a investigar; `Light` não garante menor RAM, pode significar menos patches de compatibilidade |
| Evolution X 9.9.3 ARM64 | Alternativa focada em visual Pixel e personalização | Avaliar manutenção do fork, estabilidade e RAM |
| PixelOS ARM64 | Alternativa visual Pixel | GApps integradas em variantes reportadas; avaliar Slim e manutenção |
| Project Elixir ARM64 | Alternativa secundária | Disponibilidade de versões e condições de acesso precisam ser revistas |

Arquivo inicialmente escolhido em conversa: `crDroid-10.13-arm64_bvN-Unofficial.img.xz`. Não há confirmação de download ou hash local. `arm64` é obrigatório; `a64`/`arm_binder64` corresponde a userspace de 32 bits e não atende à meta final.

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

A arquitetura lógica acima não implica que o Droidspaces, o vendor e o Android sejam sistemas independentes no disco. Compartilham o kernel. O modo desktop não deve permanecer ativo quando o aparelho operar somente como servidor.

### 7.1 Kernel e root

A referência comunitária mencionada é o kernel de `ravindu644` para a família SM-A015F/G, com recursos do Droidspaces e root. Não foi demonstrada compatibilidade com SM-A015M/DS Binary 5, com o vendor ARM64 escolhido ou com crDroid. O nome do repositório ou a semelhança entre modelos não basta.

Plano: partir do código-fonte que corresponda ao modelo/firmware, identificar defconfig, DTS, toolchain e módulos, compilar um baseline reproduzível e adicionar mudanças mínimas de conteinerização em commits separados. Se o kernel comunitário for utilizado, revisar diffs e licenças. Avaliar backports de segurança e recursos de rede sem prometer atualização para kernel mainline. Selecionar um único mecanismo de root (Magisk, BakaSU ou KernelSU compatível) depois de validar o boot e o suporte da versão; evitar empilhar soluções.

### 7.2 Linux, desktop e perfis

| Modo | Recursos prioritários | Política de execução |
|---|---|---|
| Smartphone | Android, telefone, câmera, mensagens, Play Store | Linux gráfico desligado; serviços mínimos em segundo plano |
| Minicomputador | Alpine, terminal, arquivos, editor, ferramentas de desenvolvimento, desktop | XFCE/LXQt sob demanda; testar X11, teclado virtual/físico e aceleração |
| Servidor | SSH, DNS/HTTP ou automações selecionadas, VPN | Tela apagada, desktop desativado, startup controlado e monitoramento |

Alpine AArch64/OpenRC é a preferência inicial pela leveza; Debian ARM64 poderá ser avaliado se compatibilidade com aplicações glibc/desktop justificar. Alpine usa musl: não presumir que todo binário ARM64 feito para glibc funcione. VirGL, áudio integrado, USB OTG, Ethernet, Bluetooth HID e saída para monitor externo dependem dos drivers/hardware e precisam de teste. Não presumir saída de vídeo por Micro USB.

Serviços candidatos: OpenSSH, Nano, Crond, Python, Nginx, Git, monitoramento, Tailscale, AdGuard Home e outros serviços realmente necessários. Docker e Portainer são opcionais, não pré-requisitos para o funcionamento inicial. Priorizar serviços nativos do Alpine em 2 GB de RAM.

### 7.3 Gerenciador local futuro

Um painel/aplicativo próprio pode consolidar: estado do dispositivo, perfis de operação, iniciar/parar Linux e desktop, serviços OpenRC, rede IPv4/IPv6, VPN, armazenamento, energia, atualização, logs, backup e diagnóstico. O backend privilegiado deve ter comandos explicitamente permitidos e autenticação; não expor shell root arbitrário via HTTP. Inicialmente utilizar Droidspaces, terminal e painéis já existentes. Desenvolver o gerenciador somente após a plataforma funcionar.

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

O aparelho desbloqueado e o kernel antigo ampliam a superfície de risco. Não hospedar informações sensíveis nem colocar em produção na rede principal antes de validar as medidas de segurança. Um contêiner com root não é equivalente ao isolamento de uma VM; tratar serviços privilegiados como parte da superfície do host.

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
| Ferramentas ausentes dessa checagem | `parted`, `simg2img`, `img2simg`, `lpdump`, `lpunpack`, `lpmake`, `avbtool`, `unpack_bootimg`, `mkbootimg`, `dtc`, `clang`, `llvm-config` e `lld` |
| Ferramentas Android no Windows | Executáveis ADB e Fastboot presentes; nenhum comando foi enviado ao telefone |
| Backups e recuperação | 11/11 imagens no D: conferidas por tamanho e SHA-256; diretório local reservado ao firmware sem arquivos na verificação; restauração pendente |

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

O repositório oficial é [marcelodotnet/Galaxy-A01-ARM64](https://github.com/marcelodotnet/Galaxy-A01-ARM64), público, com `main` como branch principal. Na abertura desta etapa, o checkout local e a `main` pública apontavam ao mesmo commit inicial.

- Trabalhar em mudanças focadas e manter `main` revisada. Usar branches por objetivo como `feat/stock-image-inspection`, `feat/arm64-vendor-analysis` e `docs/decisions`.
- Aplicar Conventional Commits e Semantic Versioning conforme [CONTRIBUTING.md](CONTRIBUTING.md). A configuração de CI verifica os títulos de pull requests e a consistência das tags com a versão e o changelog.
- Registrar decisões com trade-offs em ADRs. Registrar versões de ferramentas, fontes, hashes publicáveis, comandos e resultados. Distinguir observações, relatos externos, propostas e verificações.
- Revisar o diff, o índice e os commits candidatos antes de publicar. A [política de segurança](SECURITY.md) rege a divulgação e o tratamento de informações privadas.
- Separar produção de artefatos e aplicação no aparelho. Mudanças de risco exigem verificação prévia, confirmação específica e simulação quando viável.

`VERSION` identifica a v0.0.1, registrada com data no [changelog](CHANGELOG.md). A [licença MIT](LICENSE) cobre o material original. A [política de licenciamento](LICENSING.md) explica a preservação das licenças upstream e as restrições de redistribuição.

## 11. Ordem de retomada

### Validação de publicação da v0.0.1

Revisar a documentação e o conteúdo do índice, executar os testes offline e confirmar o CI da `main` antes da tag anotada. Após a publicação da tag, conferir o workflow correspondente. O procedimento está em [CONTRIBUTING.md](CONTRIBUTING.md).

### Etapa seguinte — baseline stock offline

Verificar origem e versões das ferramentas AOSP. Preparar uma cópia de trabalho da imagem stock em ext4 e analisar metadados e partições sem alterar a imagem original. Registrar um inventário sanitizado de layout, ABI ELF, VNDK, HAL/VINTF e SELinux em `docs/hardware/`, com manifesto de ferramentas. Essa análise pode avançar enquanto a aquisição de um donor verificável permanece pendente.

### Antes de qualquer trabalho que altere o aparelho

Confirmar disponibilidade e integridade do firmware de recuperação, geometria e backup da GPT, cópia independente dos backups e plano de reversão. O estado do aparelho, recovery e fastbootd precisa ser reconfirmado quando houver uma tarefa específica autorizada. A [matriz de validação](#13-matriz-de-validação-proposta) registra as evidências necessárias para as fases seguintes.

## 12. Roadmap com critérios de avanço

| Fase | Entregável | Estado / gate |
|---|---|---|
| 0 | Diagnóstico, desbloqueio, TWRP | Concluído conforme logs |
| 1 | Backups de 11 partições com hash | 11 imagens migradas e conferidas no D:; redundância e restauração pendentes |
| 2 | Ambiente WSL 2, Git e ferramentas | Ubuntu, ext4 e checkout verificados; ferramentas AOSP pendentes |
| 3 | GPT original e plano de recuperação | Pendente; obrigatório antes de alteração física |
| 4 | Extração stock e inventário | Pendente; somente leitura offline |
| 5 | Obtenção e engenharia de donor ARM64 | Bloqueado até adquirir artefato verificável |
| 6 | Imagens ARM64 coerentes e dimensionamento | Pendente; validar AVB/layout/rollback |
| 7 | Boot Android ARM64 e teste de hardware | Pendente; primeiro sem otimizações concorrentes |
| 8 | crDroid/GApps e escolha definitiva de interface | Pendente; baseline comparativo com alternativas se necessário |
| 9 | Kernel personalizado, root, Droidspaces | Pendente; validar progressivamente |
| 10 | Alpine AArch64, SSH e serviços básicos | Pendente |
| 11 | Desktop, X11, periféricos e perfis | Pendente |
| 12 | Energia, AutoBoot, estabilidade e segurança | Pendente |
| 13 | Gerenciador próprio e documentação de manutenção | Pendente; depois da plataforma funcional |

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

### 15.2 Referências externas levantadas anteriormente (revalidar)

Estas URLs foram discutidas na conversa. Não foram reconsultadas para produzir este handoff. Disponibilidade, conteúdo, versões, arquivos, licenças e compatibilidade podem mudar. Não tratar links comunitários como fontes confiáveis de binários sem inspeção.

| Tema | Referência |
|---|---|
| Guia GSI/TWRP A01 | https://github.com/TrebleDroid/treble_experimentations/wiki/Samsung-Galaxy-A01 |
| Firmware stock ZTO Binary 5 | https://samfw.com/firmware/SM-A015M/ZTO/A015MUBS5CWI3 |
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
| Ferramentas AOSP | https://android.googlesource.com/platform/system/extras/+/master/partition_tools/README.md |
| NikGapps | https://nikgapps.com/ |
| ACC | https://github.com/VR-25/acc |
| AutoBoot (investigação) | https://github.com/anasfanani/magisk-autoboot |

## 16. Instrução de retomada para o Codex

Leia [AGENTS.md](AGENTS.md) e este relatório antes de agir. Use o [roadmap público](ROADMAP.md) e a ordem da seção 11 para retomar o trabalho. Registre as evidências que sustentam cada mudança e preserve a distinção entre os diagnósticos históricos do aparelho e a validação atual do PC. Mantenha os artefatos privados fora do checkout e solicite autorização específica antes de qualquer interação que altere o aparelho.
