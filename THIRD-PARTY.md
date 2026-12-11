# Inventário de licenças

Este inventário descreve dependências e distribuição. A licença do Lz fica pendente de aprovação do mantenedor. A análise abaixo também delimita os componentes que exigem uma revisão de procedência antes de publicação.

| Componente | Uso e fonte de licença |
|---|---|
| Python | Runtime fornecido pelo sistema. [PSF e avisos do Python](https://docs.python.org/3/license.html) |
| GTK 3, GLib, PyGObject, libwnck e libsecret | Dependências nativas fornecidas pela distribuição. As licenças e avisos da versão empacotada acompanham os respectivos pacotes. [GTK](https://gitlab.gnome.org/GNOME/gtk), [GLib](https://gitlab.gnome.org/GNOME/glib), [PyGObject](https://gitlab.gnome.org/GNOME/pygobject), [libwnck](https://gitlab.gnome.org/GNOME/libwnck), [libsecret](https://gitlab.gnome.org/GNOME/libsecret) |
| psutil | Dependência do sistema, BSD de três cláusulas. [psutil](https://github.com/giampaolo/psutil/blob/master/LICENSE) |
| Pillow | Dependência do sistema, licença no repositório upstream. [Pillow](https://github.com/python-pillow/Pillow/blob/main/LICENSE) |
| X11, XInput2 e XRandR | Bibliotecas e ferramentas nativas. Consulte os avisos das versões da distribuição. [X.Org](https://www.x.org/wiki/) |
| Tesseract e modelos | OCR opcional. O instalador original extrai os pacotes verificados do APT para a conta. [Tesseract](https://github.com/tesseract-ocr/tesseract/blob/main/LICENSE), [tessdata](https://github.com/tesseract-ocr/tessdata/blob/main/LICENSE) |
| GNOME, PipeWire, WirePlumber, Docker e Git | Integrações por APIs ou executáveis instalados separadamente. As versões distribuem seus próprios avisos. |
| Codex, Groq, Gemini, OpenRouter e Ollama | Integrações opcionais. O build Lz contém adaptadores, enquanto CLIs, serviços e pesos de modelos são obtidos pelas respectivas fontes. |
| Yaru e ícones GTK | Assets do tema instalado na máquina, fornecidos pela distribuição. O pacote usa nomes de ícones simbólicos e caminhos de temas. [Yaru](https://github.com/ubuntu/yaru) |
| Ubuntu, DejaVu e JetBrains Mono Nerd Font | Fontes usadas como referência de estilo ou fallback local. Arquivos de fontes ficam fora do pacote. [Ubuntu](https://ubuntu.com/legal/font-licence), [DejaVu](https://dejavu-fonts.github.io/License.html), [Nerd Fonts](https://github.com/ryanoasis/nerd-fonts) |
| CSS e capturas do Lz | CSS de sobreposição e capturas reais das interfaces em sessão isolada. O CSS do GNOME Shell e o código de passagem circular vieram dos arquivos locais da conta. Confirmar a titularidade antes de conceder licença pública. |
| Papel de parede local e fontes adicionais | Permanecem na conta até conferência de origem e permissões. |

A aprovação de uma licença de projeto pode comparar MIT e Apache-2.0 conforme as condições desejadas pelo mantenedor. A revisão final precisa considerar direitos sobre os componentes incorporados e os avisos das versões que serão redistribuídas.
