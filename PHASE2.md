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
| GTK, captura, clipboard e terminal flutuante | Validação histórica em GNOME 48. Repetição depende de sessão de teste dedicada | O assistente e o instalador abriram em GNOME 48 Wayland aninhado. Use Print do GNOME para captura. Histórico global e terminal flutuante indisponíveis | Pendente |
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

## Experimentos

| Proposta | Viabilidade e alternativa |
|---|---|
| Workspaces independentes por monitor | GNOME oferece primário ou sincronizados. A independência exige um compositor com modelo adequado. Use perfis de sessão por contexto no Lz |
| Explorador próprio | Possível com GTK/GIO, com custo considerável de acessibilidade, volumes, permissões e operações de arquivos. A central abre o gerenciador atual |
| Barra de menus global | Depende de exportação de menus por cada aplicação e integração de shell. As aplicações GTK e de outras toolkits têm coberturas diferentes |
| Picture-in-Picture avançado | No X11 o Lz reposiciona janelas reais. Em Wayland, priorize o recurso do aplicativo ou do compositor. Conteúdo protegido permanece sob controle do aplicativo |
| Voz local | Modelos pequenos de reconhecimento e síntese são candidatos. Medir latência em CPU e usar acionamento pressionado, com captura consentida |
| Automação por linguagem natural | A saída textual pode propor ações. Execução futura exige argumentos estruturados, operações permitidas e uma autorização humana por mudança |
| Tela de login e inicialização | GDM e Plymouth atuam fora da conta. Temas exigem avaliação em VM, privilégios e um caminho de recuperação próprio |
| Componentes gráficos próprios | Incluir componentes GTK pequenos após medir a experiência. Conservar atalhos nativos, preferência por teclado e acessibilidade |
| ISO Ubuntu personalizada | Depende de pipeline de imagem, atualização, assinatura e distribuição. Um perfil verificável com instalador por conta é a via inicial |

## Comandos de validação

- `/usr/bin/python3 -m unittest discover -s tests -v` cobre regressão, autorização, falhas de provedor, perfil portátil, versões, notas e a recuperação após uma falha de instalação.
- `/usr/bin/python3 scripts/benchmark.py --baseline DIRETÓRIO` alterna as execuções da CLI com um checkout de referência. Exibe medianas de tempo e RSS de pico, e mede o tamanho do código e dos assets de runtime.
- `PYTHONPATH=. /usr/bin/python3 tests/gtk_smoke.py` usa HOME temporário e GSettings em memória. Execute em uma tela de testes. O smoke test mede o mapeamento, CPU durante 2,5 s em repouso, RSS da sequência e a variação de RSS após reabrir o Control Center 12 vezes. A variação inclui caches do GTK e do alocador.
- `/usr/bin/python3 scripts/build-release.py DIRETÓRIO` gera e permite inspecionar os dois instaladores localmente. O workflow inclui Ubuntu 24.04 e 26.04 como ambientes-alvo de CI. A execução da CI depende do repositório remoto. [Imagens dos runners](https://github.com/actions/runner-images)

## Resultados medidos

| CLI, mediana de 11 execuções por revisão | `6018cb4` | Candidato `8d07f67` |
|---|---:|---:|
| `lz help` | 85,0 ms · 20.584 KiB de RSS de pico | 85,3 ms · 20.340 KiB |
| `lz --version` | 74,3 ms · 20.604 KiB | 71,9 ms · 20.308 KiB |
| `lz status --json` | 214,6 ms · 21.924 KiB | 208,8 ms · 21.788 KiB |
| Código e assets de runtime, excluídos caches | 199.595 bytes | 336.739 bytes |

Uma rodada no Xephyr mediu 151,4 → 162,9 ms para mapear o Control Center e 74,2 → 46,9 ms para a central de comandos. O Control Center usou 20 ms de CPU em 2,5 s nas duas revisões. A reabertura de 12 instâncias do painel acrescentou 2.420 KiB no processo de referência e 356 KiB no candidato. Os valores GUI representam uma rodada e incluem a dinâmica de caches e inicialização da sessão X11 de teste.

O monitor de versões gravou um arquivo de teste por evento e terminou com SIGINT. Os adaptadores foram exercitados com respostas de teste. Os testes do transporte HTTP usaram um servidor no loopback. Os testes de instalações foram feitos em contas temporárias. O instalador genérico foi usado para instalar e remover a CLI, e o executável do pacote Debian foi iniciado a partir da extração do pacote. Dois builds no mesmo ambiente produziram os mesmos SHA-256. O site foi conferido em larguras de 400 e 1440 px, com imagens capturadas no Xephyr.

A validação pendente inclui autenticação e cotas de contas reais, captura e arraste na sessão física de dois monitores, serviços do instalador completo, distribuição em Ubuntu LTS e em outras distribuições, e recursos Wayland que exigem integração própria com o compositor.
