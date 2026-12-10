# lz CLI

O comando **lz** reúne a central de comandos, o painel GTK e os utilitários do desktop Basalto para GNOME.

| Acesso | Função |
|---|---|
| **Alt + Espaço** | Central de comandos. Prefixos arquivo:, app:, config:, projeto:, clip:, processo:, perfil: e janela:. Para calcular, digite = 2+2. |
| **F12** | Terminal flutuante no monitor do ponteiro |
| **Super + Alt + H / L** | Mover a janela para o monitor anterior ou seguinte |
| **Super + Alt + 2 / 3 / 4** | Layout no monitor do ponteiro |
| **Super + Alt + C / A / P** | Centralizar, alternar sempre visível ou janela flutuante |
| **lz gui** | Abrir o Control Center |

Os atalhos dependem da disponibilidade na sessão. Para ativar o histórico de textos e imagens, use **Clipboard → Registrar novos itens**. Os perfis, o clipboard, as regiões e as automações podem ser ajustados no painel e em ~/.config/basalto/config.json.

Na página **Desktop** você pode ativar o encaixe ao abrir novas janelas e escolher as ações dos cantos. As regiões são retângulos no formato [x, y, largura, altura], com valores entre 0 e 1 relativos à área útil do monitor.

    lz help
    lz status
    lz doctor
    lz monitor
    lz clean --dry-run
    lz backup
    lz backup --list

Para aplicar o tema azul do GNOME Terminal e o prompt segmentado do Zsh, use **lz terminal --style**. Para desfazer o visual, use **lz terminal --restore-style**. A ajuda de primeiro nível usa tabelas coloridas em terminais interativos UTF-8 e oferece saída de texto para redirecionamentos ou com **NO_COLOR=1**.

Leia [instalação](INSTALL.md), [arquitetura](ARCHITECTURE.md), [recuperação](RECOVERY.md), [segurança](SECURITY.md) e [estado dos recursos](ROADMAP.md).
