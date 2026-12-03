# Galaxy A01 ARM64

[English](README.md)

Projeto de pesquisa e engenharia para o Samsung Galaxy A01 SM-A015M/DS (`a01q`, 2 GB de RAM e 32 GB de armazenamento). A meta é um smartphone Android ARM64 utilizável, com Google Play, desktop Linux sob demanda e serviços Linux leves.

## Estado do projeto

**A v0.3.0-r3c é um snapshot de desenvolvimento.** Validada offline · Experimental · Ainda sem validação no aparelho · Sem qualificação para produção. A árvore pública contém o kernel DS Full e o instalador exclusivo de boot. A revisão de segurança r3d está em desenvolvimento. A v0.3.0 final depende de homologação funcional.

**A v0.2.0 executa crDroid 10.13 ARM64 no Galaxy A01 com homologação parcial.** A integração do NikGapps Core permite login Google e uso da Play Store. As verificações no aparelho confirmaram SELinux Enforcing, FBE com CE desbloqueado, Wi-Fi em 2,4 GHz e renderização na Adreno 505. O kernel stock continua em uso com uma mitigação temporária da compactação de apps.

A Play Store informa que o aparelho não é certificado. Telefonia com SIM, cobertura completa de hardware, comportamento do FRP e estabilidade em uso permanecem em aberto. O [relatório da v0.2.0](docs/v0.2.0-hardware-gapps.md) detalha a instalação e o alcance dos testes. O [relatório da v0.1.0](docs/arm64-bring-up-v0.1.0.md) registra o primeiro boot ARM64 a partir da base stock com Android de 32 bits.

## Guia do repositório

| Recurso | Conteúdo |
| --- | --- |
| [Contexto técnico](CONTEXTO_PROJETO.md) | Observações sobre a base stock, arquitetura, riscos e questões em aberto |
| [Roadmap](ROADMAP.md) e [changelog](CHANGELOG.md) | Marcos e notas de versão |
| [Galaxy Server Manager](docs/server-manager/README.md) | Arquitetura proposta, portabilidade e critérios de homologação |
| [Contribuição](CONTRIBUTING.md) e [segurança](SECURITY.md) | Verificações locais, convenção de commits, revisão de publicação e relatos privados |
| [Verificações do repositório](scripts/check_repository.py) e [testes](tests/test_check_repository.py) | Verificações offline de metadados de versão e conteúdo do repositório |
| [Fontes do kernel e entradas de build](docs/kernel/README.md) | Árvore congelada r3c, patches, toolchain e limites de reprodução |
| [Histórico de engenharia](docs/development-history/README.md) e [implantação](docs/deployment/README.md) | Evidências, achados, gravação exclusiva de boot e recuperação |
| [Galaxy Security Core](docs/security-core/README.md) e [Galaxy Trust Protocol](docs/trust-protocol/README.md) | Planejamento de hardening, identidade e compatibilidade |
| [GitHub Actions](.github/workflows/ci.yml) | CI para pushes, pull requests e tags de versão |
| [Licença MIT](LICENSE) e [política de licenciamento](LICENSING.md) | Material original, licenças upstream e limites de redistribuição |

Execute, na raiz do repositório, em um ambiente com Python 3.11+ e Git:

```bash
python3 scripts/check_repository.py
python3 -B -m unittest discover -s tests -v
```

O repositório público contém código do projeto e documentação sanitizada. Firmware, imagens de partição, backups, binários proprietários e diagnósticos brutos ficam em armazenamento local privado.
