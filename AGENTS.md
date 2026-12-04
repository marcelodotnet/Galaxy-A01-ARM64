# AGENTS.md — Galaxy A01 ARM64

## Missão e contexto

Desenvolver um smartphone Android ARM64 com interface visual completa, Play Store, minicomputador Linux gráfico sob demanda e microservidor para o Samsung Galaxy A01 SM-A015M/DS (`a01q`, 2 GB RAM, 32 GB eMMC). Leia `CONTEXTO_PROJETO.md` antes de qualquer trabalho. Ele registra evidências, decisões, pendências, riscos e referências.

Estado histórico observado no aparelho: firmware stock `A015MUBS5CWI3`, Binary 5, kernel ARM64 4.9.227, Android stock ARM32, bootloader desbloqueado e TWRP 3.7.0_12-smiley. Root foi verificado no recovery. As 11 imagens de backup migradas foram conferidas no PC. A v0.2.0 executa crDroid 10.13 ARM64 com vendor adaptado, kernel stock e integração NikGapps Core. Consulte o [registro de validação parcial](docs/v0.2.0-hardware-gapps.md) ao tratar de hardware, segurança ou estabilidade. Kernel para contêineres e cargas Linux ainda exigem homologação. Reconfirme o estado do aparelho quando houver trabalho aprovado que exija interação.

O snapshot de desenvolvimento v0.3.0-r3d registra a fonte DS Full do boot B3, o instalador exclusivo de boot e a homologação parcial em [docs/development-history](docs/development-history/v0.3.0-r3d.md). O aparelho de referência iniciou o B3 sobre a super preservada da v0.2.0. A r3c continua rastreável como snapshot histórico. Não incorpore material de árvores paralelas sem autorização e inspeção da revisão. Use a [documentação canônica do kernel](docs/kernel/README.md) para build e a [referência de implantação](docs/deployment/README.md) para avaliar preservação e recuperação.

## Prioridades de engenharia

- Trabalhar incrementalmente: baseline stock, donor ARM64, vendor/layout, boot Android, hardware, GApps, kernel, Droidspaces, Alpine, desktop, energia, segurança.
- Android ARM64 real é requisito. Não selecionar `a64`/`arm_binder64` como ROM final. crDroid 10.13 ARM64 é a base validada parcialmente no A01. LineageOS e Evolution X são alternativas sujeitas a validação.
- Preservar funções de smartphone e SELinux Enforcing. Não desativar mecanismos de segurança/energia indiscriminadamente para fazer uma build funcionar.
- Maximizar espaço em `/data`; evitar mudar GPT física se as imagens lógicas couberem. Não assumir necessidade de super de 5 ou 7 GB sem medições reais.
- Wi-Fi é obrigatório para homologar a plataforma de referência. O [Galaxy Server Manager](docs/server-manager/README.md) terá versão independente da ROM e deve detectar capacidades por meio de adaptadores para ROM, kernel e provedor de root. Registre resultados por combinação nos gates G0–G5.
- [Galaxy Security Core](docs/security-core/README.md) e [Galaxy Trust Protocol](docs/trust-protocol/README.md) são trilhas planejadas. Acompanhe estabilidade em uso e preserve as verificações funcionais e de segurança dos gates.
- Docker e aceleração gráfica de desktop são condicionais. Alpine AArch64/OpenRC e desktop XFCE/LXQt sob demanda são escolhas iniciais, a medir. Kernel 4.9 limita recursos modernos.

## Ambiente, caminhos e estilo

- O checkout público oficial é [marcelodotnet/Galaxy-A01-ARM64](https://github.com/marcelodotnet/Galaxy-A01-ARM64), com branch principal `main`. No ambiente do operador, o checkout fica em `D:\Galaxy-A01\Repo`.
- O Ubuntu 24.04 em WSL 2 foi verificado, com VHDX no D: e checkout acessível em `/mnt/d/Galaxy-A01/Repo`. Selecione a distribuição `Ubuntu-24.04` explicitamente. Preserve a configuração do Docker Desktop.
- Use o ext4 do WSL para builds, extrações e árvores com symlinks ou permissões POSIX. Mantenha backups, binários e ferramentas privadas fora do checkout. Preserve a compatibilidade de scripts Windows com PowerShell 5.1 quando aplicável.
- Preferência: Nano em instruções Linux; PowerShell ASCII, saída detalhada, estado atual/desejado, erros claros, logs opcionais quando aplicável. Scripts devem verificar dependências, paths, códigos de saída e condições de execução. Evite downloads/executáveis de origem não validada.

## Limites para ações no aparelho

1. Por padrão, use somente diagnósticos de leitura e engenharia offline. Não execute `fastboot flash`, `erase`, `delete-logical-partition`, `adb shell dd` com destino em bloco, reparticionadores, Odin, wipe/format ou mudanças de bootloader sem aprovação explícita para a operação concreta.
2. Antes de qualquer gravação: identificar o modelo/BL, validar origem e hashes, verificar estado de boot/recovery, confirmar firmware stock e backups recuperáveis, documentar rollback e efeito das partições envolvidas. Antes de reparticionar: backup GPT validado e geometria real.
3. Não instalar kernel de SM-A015F/G ou imagens de modelos diferentes sem comprovar compatibilidade. Não montar backups originais com escrita. Não sobrescrever dumps verificados. Não alterar proteções térmicas stock.
4. Separe build e deploy. Scripts de build/teste não devem gravar o aparelho implicitamente. Scripts de alto risco, se criados sob pedido, devem falhar por padrão, ter preflight e confirmação humana, com modo de simulação quando viável.

## Privacidade e Git

- Backups, dumps de EFS/NV, persist, firmware, imagens, blobs proprietários, VHDX, logs brutos, serial/IMEI, chaves e credenciais ficam fora do Git e de serviços externos. Sanitizar `getprop` e logs antes de versionar; não publicar arquivos privados em GitHub ou Codex Cloud.
- Git guarda documentação, código, patches próprios/autorizados, configurações revisadas, testes e manifestos publicáveis. Aplicar a [licença MIT](LICENSE) ao material original e registrar a licença e a origem de terceiros conforme [LICENSING.md](LICENSING.md). `.gitignore` é defesa adicional, não substitui inspeção do staging.
- Exija autorização explícita para staging, commit, rebase, merge, criação de tag, push ou release. Use caminhos explícitos no staging. Preserve backups e trabalho existente do operador.
- Aplique Conventional Commits e Semantic Versioning conforme [CONTRIBUTING.md](CONTRIBUTING.md). Revise os diffs local e staged e os commits a publicar. Mantenha a `main` revisada e registre versões, testes, hashes publicáveis e decisões relevantes.

## Evidência e entrega

- Diferenciar confirmado em log/teste, relatado em fonte externa, inferido e proposto. Não alegar compatibilidade sem teste. Links antigos do Telegram do vendor 7 GB não resultaram em download confirmado.
- A v0.0.1 cobre a fundação pública, com validações offline e sem interação com o aparelho. A inspeção das imagens stock e a investigação do donor ARM64 seguem o [roadmap](ROADMAP.md). A preparação de GPT e rollback precede qualquer alteração física.
- Ao concluir cada tarefa: resumir arquivos alterados, comandos executados, testes (incluindo os não executados), limitações, decisões tomadas e próximos passos. Atualizar documentação quando o estado técnico realmente mudar.
