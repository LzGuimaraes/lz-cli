# Fase 2 do Lz

## Diagnóstico inicial

A revisão de referência é `6018cb4`. Os 27 testes unitários existentes passaram no Ubuntu 25.04, com GNOME Shell 48.0 e sessão X11 identificada pelo ambiente. O sandbox desta execução restringiu a escrita em dconf e o acesso ao systemd de usuário. Testes que alteram atalhos, janelas ou perfis na sessão em uso ficam reservados para uma sessão descartável. O instalador, a importação e a desinstalação devem ser testados com HOME e diretórios XDG isolados.

## Inventário da experiência Lz

| Personalização | Origem identificada | Reconstituição |
|---|---|---|
| GNOME Shell | Sobreposição CSS Lz na conta, via User Themes | O repositório contém `lz/shell-theme.css`. Para uso manual, copie como `~/.local/share/themes/Lz/gnome-shell/gnome-shell.css`, habilite a extensão User Themes compatível com a sessão e selecione Lz |
| Paleta e ícones | Yaru Prussiangreen Dark | Instale variantes Yaru da distribuição e selecione a variante disponível. Tema e ícones do sistema têm distribuição e licenças próprias |
| Wallpaper | `~/.local/share/backgrounds/Lz.png`, PNG 1672 × 941 | Guarde uma cópia privada. Incorporação pública depende de confirmar origem, direitos e conteúdo da imagem |
| Fontes | A conta tem fontes locais. As receitas anteriores referenciam Ubuntu Mono e DejaVu Sans Mono | Usar pacotes da distribuição. As fontes locais precisam de inventário e verificação de licença antes de redistribuir |
| Dock | Ubuntu Dock, com ajustes em dconf e CSS Lz | CSS incluído. Ajustes brutos de dconf ficam no snapshot privado |
| GNOME e extensões | Desktop Icons NG, Ubuntu Dock, Tiling Assistant, Apps Menu e User Themes detectados | Reinstalar pelas fontes da distribuição e conferir versões da sessão. O menu Lz opcional está em `extensions/lz@local` |
| GTK, GNOME Terminal e Zsh | GTK 3 da conta, perfil do terminal e bloco Lz no Zsh | `lz terminal --style` reaplica o estilo versionado. Guarde outras personalizações separadamente |
| Atalhos | Atalhos Lz e preferências do GNOME | O modo completo registra atalhos Lz disponíveis e preserva conflitos em outros atalhos |
| systemd de usuário | Serviços Lz, desktop e clipboard | Unidades no repositório, instaladas por conta. O clipboard permanece opcional |
| Desktop circular | Unidade e script que existiam apenas na conta | Código X11 e unidade incluídos. `lz enable circular` usa a unidade preexistente ou instala a unidade Lz. A geometria exige dois monitores adjacentes na horizontal e com sobreposição vertical |
| Perfis e regiões | Preferências Lz em JSON | Exportar com `lz export`. Gatilhos automáticos, comandos, projetos e integrações específicas devem ser reconfigurados localmente |
| Layouts e dados em uso | Estado privado da conta | O snapshot local e a exportação portátil têm escopos distintos. Os layouts nomeados e dados de aplicativos precisam de migração privada separada |

Arquivos de restauração anteriores da conta incluem caminhos, estados e configurações de usuário. Permanecem na conta. A configuração bruta legada de `lz config export` é destinada a uso local e pode incluir parâmetros de comandos. Use a exportação portátil para transferências ou compartilhamento controlado.

## Evidências e compatibilidade

| Recurso | Ubuntu 25.04 · GNOME 48 · X11 | GNOME Wayland | Ubuntu 24.04 e 26.04 LTS, Debian, Fedora, Mint e Arch |
|---|---|---|---|
| CLI e validação de configuração | Validado por testes automatizados | Experimental | Pendente de testes em instalação real |
| GTK, captura, clipboard e terminal flutuante | Validação histórica em GNOME 48. Repetição depende de sessão de teste dedicada | GTK experimental. Use Print do GNOME para captura. Histórico global e terminal flutuante indisponíveis | Pendente |
| Atalhos GNOME | Validação histórica. Verificação de dependências disponível | Experimental via atalhos nativos do GNOME | Pendente |
| Janelas, cantos e passagem circular | Implementações X11. Validação física da passagem incorporada ainda pendente | Indisponível. Use atalhos de janelas e workspaces do compositor | Pendente. KDE, Cinnamon, XFCE e Hyprland precisam de validação própria |

A detecção de capacidades indica pré-requisitos e a família de backend. A coluna de evidências é o registro de validação.

### Roteiro Wayland

| Recurso | Via suportável | Alternativa atual |
|---|---|---|
| Gestão e restauração de janelas | Extensão GNOME para Mutter. KWin e Hyprland têm mecanismos próprios. Usar geometria e identidade da sessão atual | Atalhos do compositor e relançamento manual |
| Passagem circular e arraste | A movimentação global do ponteiro e a transferência do arraste dependem do compositor | Ajustar a disposição dos monitores no GNOME |
| Clipboard | O portal Clipboard está associado a sessões de Remote Desktop ou Input Capture. O acesso de um aplicativo GTK à seleção depende do compositor | Colar explicitamente no Lz |
| Captura | Portal Screenshot para captura com consentimento definido pelo desktop | Print do GNOME |
| Cantos | Hot corners do shell ou extensão com escopo do compositor | Ações nativas do ambiente |
| Atalhos | Atalhos nativos GNOME e GlobalShortcuts quando implementado pelo backend do portal | Menu de aplicações e Control Center |
| Terminal flutuante | Extensão ou integração do emulador de terminal com o compositor | Abrir o terminal pelo menu |

Fontes de protocolo e limites [GlobalShortcuts](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.GlobalShortcuts.html), [Clipboard](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.Clipboard.html), [Remote Desktop](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.RemoteDesktop.html) e [Screenshot](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.Screenshot.html).
