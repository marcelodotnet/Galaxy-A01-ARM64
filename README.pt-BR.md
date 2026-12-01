# Galaxy A01 ARM64

[English](README.md)

Projeto de pesquisa e engenharia para o Samsung Galaxy A01 SM-A015M/DS (`a01q`, 2 GB de RAM e 32 GB de armazenamento). A meta é um smartphone Android ARM64 utilizável, com Google Play, desktop Linux sob demanda e serviços Linux leves.

## Estado do projeto

**O candidato da v0.1.0 completou o primeiro boot do crDroid ARM64 com SELinux Enforcing, kernel stock e aceleração Adreno 505.** Um reboot normal subsequente e o desbloqueio CE passaram na verificação. O [relatório da v0.1.0](docs/arm64-bring-up-v0.1.0.md) registra o alcance e os limites do teste.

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
