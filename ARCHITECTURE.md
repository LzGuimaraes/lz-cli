# Arquitetura

- launcher.py, control.py e capture.py usam PyGObject e GTK 3.
- cli.py expõe os mesmos componentes ao terminal pelo comando **lz**.
- windows.py usa Wnck/EWMH, posições de área útil do GDK e um perfil dedicado no GNOME Terminal.
- clipboard.py registra eventos da seleção X11 em SQLite, com retenção, limite e filtros.
- system.py reúne diagnóstico local, perfis, operações de Downloads e áudio via PipeWire.
- daemon.py é o serviço de cantos, agenda noturna e rotinas com ativação explícita. Um segundo serviço gerencia o clipboard.
- extensions/basalto@local fornece um menu opcional para GNOME 48. O desktop circular usa o serviço preexistente passagem-telas.service.
- scripts contém instaladores por conta e desinstalação. tests verifica as partes determinísticas.

| Caminho | Conteúdo |
|---|---|
| ~/.config/basalto/config.json | Projetos, comandos personalizados, regiões, cantos e perfis |
| ~/.local/state/basalto | Clipboard local, snapshots, layouts, recibo e histórico JSONL |
| ~/.local/share/basalto | Aplicação versionada e OCR extraído para a conta, quando disponível |

O instalador aponta o executável para uma versão em releases. O rollback alterna esse ponteiro e reinicia os serviços ativos. O projeto opera com permissões da conta.

## Integrações futuras

A tradução tem contrato por argumentos e entrada/saída padrão em provider.translation. providers.py define as capacidades futuras de diagnóstico, logs, terminal, código, comandos e busca e exige confirmação em cada chamada. Nenhum provedor é configurado por padrão. Uma resposta de IA jamais dispara a execução de comandos.
