# Galaxy A01 ARM64

[English](README.md)

Projeto de pesquisa e engenharia para o Samsung Galaxy A01 SM-A015M/DS (`a01q`, 2 GB de RAM e 32 GB de armazenamento). A meta é um smartphone Android ARM64 utilizável, com Google Play, desktop Linux sob demanda e serviços Linux leves.

## Estado do projeto

**A v0.3.0-r3d é um Development Snapshot com homologação parcial.** O boot B3 DS Full iniciou o Android 14 ARM64 com Enforcing, FBE/DE/CE, 28 módulos Samsung carregados, Wi-Fi cliente e Adreno 505. O readback da implantação exclusiva de boot confirmou o candidato e a preservação da super v0.2.0. A r3c permanece preservada no histórico. Consulte as [evidências da r3d](docs/development-history/v0.3.0-r3d.md).

A primeira inicialização disponibilizou ADB em 52,7 s e completou o boot em 71,0 s, medidos após a desconexão do ADB recovery. A observação chegou a 46 min 43 s de uptime. A compactação permanece desativada. Áudio, microfone, câmeras, sensores, telefonia, Bluetooth, hotspot, RF/SAR, estabilidade sob carga e recuperação ainda exigem homologação. A segurança do BakaSU, o isolamento de contêineres e o comportamento do FRP também permanecem pendentes.

**A v0.2.0 é a referência histórica funcional com Google Play e homologação parcial.** NikGapps Core permitiu login Google e uso da Play Store. A super foi preservada na implantação B3. A Play Store reportou aparelho não certificado. O [registro da v0.2.0](docs/v0.2.0-hardware-gapps.md) detalha o alcance dos testes. O [registro da v0.1.0](docs/arm64-bring-up-v0.1.0.md) preserva o primeiro boot ARM64.

**DS Full**, o kernel customizado, **GSC**, o núcleo operacional e de segurança, e **GSM**, a interface nativa, formam a arquitetura planejada. O [roadmap](ROADMAP.md) prevê Runtime & Network na v0.4.0, Security, Trust & Hypervisor Protection na v0.5.0, Boot & Power na v0.6.0 e Memory, Performance & Portability na v0.7.0. A integração do GSM permanece na v0.8.0.

## Guia do repositório

| Recurso | Conteúdo |
| --- | --- |
| [Contexto técnico](CONTEXTO_PROJETO.md) | Observações sobre a base stock, arquitetura, riscos e questões em aberto |
| [Roadmap](ROADMAP.md) e [changelog](CHANGELOG.md) | Marcos e notas de versão |
| [Galaxy Server Manager](docs/server-manager/README.md) | Arquitetura proposta, portabilidade e critérios de homologação |
| [Contribuição](CONTRIBUTING.md) e [segurança](SECURITY.md) | Verificações locais, convenção de commits, revisão de publicação e relatos privados |
| [Verificações do repositório](scripts/check_repository.py) e [testes](tests/test_check_repository.py) | Verificações offline de metadados de versão e conteúdo do repositório |
| [Fontes do kernel e entradas de build](docs/kernel/README.md) | Fontes DS Full, patches, toolchain e limites de reprodução |
| [Histórico de engenharia](docs/development-history/README.md) e [implantação](docs/deployment/README.md) | Evidências, achados, gravação exclusiva de boot e recuperação |
| [Galaxy Security Core](docs/security-core/README.md) e [arquitetura](docs/security-core/architecture/README.md) | Núcleo modular, fronteiras de privilégio e oito subsistemas planejados |
| [Galaxy Trust Protocol](docs/trust-protocol/README.md), [Galaxy Clean Boot](docs/clean-boot/README.md), [GSC-HP](docs/security-core/security/hypervisor/README.md) e [AMM](docs/security-core/memory-performance/adaptive-memory/README.md) | Confiança, inicialização e energia, pesquisa de proteção por hardware e memória adaptativa |
| [GitHub Actions](.github/workflows/ci.yml) | CI para pushes, pull requests e tags de versão |
| [Licença MIT](LICENSE) e [política de licenciamento](LICENSING.md) | Material original, licenças upstream e limites de redistribuição |

Execute, na raiz do repositório, em um ambiente com Python 3.11+ e Git:

```bash
python3 scripts/check_repository.py
python3 -B -m unittest discover -s tests -v
```

O repositório público contém código do projeto e documentação sanitizada. Firmware, imagens de partição, backups, binários proprietários e diagnósticos brutos ficam em armazenamento local privado.
