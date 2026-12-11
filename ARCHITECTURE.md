# Arquitetura

- launcher.py, control.py e capture.py usam PyGObject e GTK 3.
- cli.py expõe os mesmos componentes ao terminal pelo comando **lz**.
- windows.py usa Wnck/EWMH, posições de área útil do GDK e um perfil dedicado no GNOME Terminal.
- clipboard.py registra eventos da seleção X11 em SQLite, com retenção, limite e filtros.
- system.py reúne diagnóstico local, perfis, operações de Downloads e áudio via PipeWire.
- daemon.py é o serviço de cantos, agenda noturna e rotinas com ativação explícita. Um segundo serviço gerencia o clipboard.
- extensions/lz@local fornece um menu opcional para GNOME 48. O desktop circular usa passagem-telas.service, com implementação X11 incluída e ativação opcional.
- scripts contém instaladores por conta e desinstalação. tests verifica as partes determinísticas.

| Caminho | Conteúdo |
|---|---|
| ~/.config/lz/config.json | Projetos, comandos personalizados, regiões, cantos e perfis |
| ~/.local/state/lz | Clipboard local, snapshots, layouts, recibo e histórico JSONL |
| ~/.local/share/lz | Aplicação versionada e OCR extraído para a conta, quando disponível |

O instalador aponta o executável para uma versão em releases. O rollback alterna esse ponteiro e reinicia os serviços ativos. O projeto opera com permissões da conta.

## Integrações

A tradução tem contrato por argumentos e entrada/saída padrão em provider.translation. O contrato legado em providers.py continua disponível. O pacote ai usa as mesmas fronteiras de consentimento com adaptadores de texto para cinco provedores, configuração separada, credenciais no Secret Service e uma janela GTK com revisão e cancelamento. Respostas permanecem texto.

## Portabilidade e distribuição

`backends` escolhe a família da sessão e protege operações X11. `platform_info.py` faz a sondagem de dependências e apresenta as capacidades previstas. `installer_ui.py` chama o mesmo instalador usado pela CLI. O build Debian e o tarball usam arquivos da revisão Git escolhida. [Distribuição](DISTRIBUTION.md)
