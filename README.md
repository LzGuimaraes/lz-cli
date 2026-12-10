# Basalto

Central de comandos, painel GTK e utilitários locais para GNOME. O Basalto acompanha a sessão do usuário e usa as ferramentas nativas do desktop.

| Acesso | Função |
|---|---|
| **Alt + Espaço** | Central de comandos. Prefixos arquivo:, app:, config:, projeto:, clip:, processo:, perfil: e janela:. Para calcular, digite = 2+2. |
| **F12** | Terminal flutuante no monitor do ponteiro |
| **Super + Alt + H / L** | Mover a janela para o monitor anterior ou seguinte |
| **Super + Alt + 2 / 3 / 4** | Layout no monitor do ponteiro |
| **Super + Alt + C / A / P** | Centralizar, alternar sempre visível ou janela flutuante |
| **basalto gui** | Abrir o Control Center |

Os atalhos dependem da disponibilidade na sessão. Para ativar o histórico de textos e imagens, use **Clipboard → Registrar novos itens**. Os perfis, o clipboard, as regiões e as automações podem ser ajustados no painel e em ~/.config/basalto/config.json.

Na página **Desktop** você pode ativar o encaixe ao abrir novas janelas e escolher as ações dos cantos. As regiões são retângulos no formato [x, y, largura, altura], com valores entre 0 e 1 relativos à área útil do monitor.

    basalto help
    basalto status
    basalto doctor
    basalto monitor
    basalto clean --dry-run
    basalto backup
    basalto backup --list

Leia [instalação](INSTALL.md), [arquitetura](ARCHITECTURE.md), [recuperação](RECOVERY.md), [segurança](SECURITY.md) e [estado dos recursos](ROADMAP.md).
