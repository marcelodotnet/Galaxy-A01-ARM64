# Galaxy A01 ARM64

[English](README.md)

Projeto de pesquisa e engenharia para o Samsung Galaxy A01 SM-A015M/DS (`a01q`, 2 GB de RAM e 32 GB de armazenamento). A meta é um smartphone Android ARM64 utilizável, com Google Play, desktop Linux sob demanda e serviços Linux leves.

## Estado do projeto

**A v0.0.1 estabelece a fundação do repositório.** Inclui documentação, verificações de repositório e configuração de CI. Ainda não há build gravável nem procedimento de instalação com suporte.

A base stock combina um kernel de 64 bits com um Android de 32 bits. Inicializar Android ARM64 exige vendor e cadeia de boot compatíveis. A telefonia, o Google Play e os contêineres Linux nativos ainda dependem de validação no aparelho.

## Guia do repositório

| Recurso | Conteúdo |
| --- | --- |
| [Contexto técnico](CONTEXTO_PROJETO.md) | Observações sobre a base stock, arquitetura, riscos e questões em aberto |
| [Roadmap](ROADMAP.md) e [changelog](CHANGELOG.md) | Marcos e notas de versão |
| [Contribuição](CONTRIBUTING.md) e [segurança](SECURITY.md) | Verificações locais, convenção de commits, revisão de publicação e relatos privados |
| [Verificações do repositório](scripts/check_repository.py) e [testes](tests/test_check_repository.py) | Verificações offline de metadados de versão e conteúdo do repositório |
| [GitHub Actions](.github/workflows/ci.yml) | CI para pushes, pull requests e tags de versão |
| [Licença MIT](LICENSE) e [política de licenciamento](LICENSING.md) | Material original, licenças upstream e limites de redistribuição |

Execute, na raiz do repositório, em um ambiente com Python 3.10+ e Git:

```bash
python3 scripts/check_repository.py
python3 -B -m unittest discover -s tests -v
```

O repositório público contém código do projeto e documentação sanitizada. Firmware, imagens de partição, backups, binários proprietários e diagnósticos brutos ficam em armazenamento local privado.
