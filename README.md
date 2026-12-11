# lz CLI

O comando **lz** reúne a central de comandos, o painel GTK e os utilitários do desktop Lz para GNOME.

| Acesso | Função |
|---|---|
| **Alt + Espaço** | Central de comandos. Prefixos arquivo:, app:, config:, projeto:, clip:, processo:, perfil: e janela:. Para calcular, digite = 2+2. |
| **F12** | Terminal flutuante no monitor do ponteiro |
| **Super + Alt + H / L** | Mover a janela para o monitor anterior ou seguinte |
| **Super + Alt + 2 / 3 / 4** | Layout no monitor do ponteiro |
| **Super + Alt + C / A / P** | Centralizar, alternar sempre visível ou janela flutuante |
| **lz gui** | Abrir o Control Center |
| **Super + Alt + I** ou **lz ai gui** | Abrir o Lz Intelligence |

Os atalhos dependem da disponibilidade na sessão. Para ativar o histórico de textos e imagens, use **Clipboard → Registrar novos itens**. Os perfis, o clipboard, as regiões e as automações podem ser ajustados no painel e em ~/.config/lz/config.json.

Na página **Desktop** você pode ativar o encaixe ao abrir novas janelas e escolher as ações dos cantos. As regiões são retângulos no formato [x, y, largura, altura], com valores entre 0 e 1 relativos à área útil do monitor.

    lz help
    lz status
    lz doctor
    lz monitor
    lz clean --dry-run
    lz backup
    lz backup --list

Para aplicar ou desfazer o visual do Terminal Lz, use **lz terminal --style** ou **lz terminal --restore-style**. A ajuda de primeiro nível agrupa comandos e se ajusta à largura. [Aparência e recuperação do Terminal](TERMINAL.md)

## Erros do CLI

Os erros são encaminhados para stderr. A saída de dados continua em stdout, inclusive em comandos com `--json`. Use `lz COMANDO --help` para conferir os argumentos ou `lz --debug COMANDO` para obter detalhes técnicos ao investigar uma falha.

| Código | Significado |
|---|---|
| 0 | Sucesso ou encerramento normal da leitura em um pipe |
| 1 | Falha ao executar ou operação cancelada |
| 2 | Comando ou argumento inválido |
| 130 | Interrupção com Ctrl + C |

O [Lz Intelligence](INTELLIGENCE.md) oferece assistência textual com ativação opcional e prévia antes do envio.

Consulte também as [ferramentas de produtividade](PRODUCTIVITY.md), a [matriz da Fase 2](PHASE2.md) e a [preparação de distribuição](DISTRIBUTION.md).

Leia [instalação](INSTALL.md), [arquitetura](ARCHITECTURE.md), [recuperação](RECOVERY.md), [segurança](SECURITY.md) e [estado dos recursos](ROADMAP.md).
