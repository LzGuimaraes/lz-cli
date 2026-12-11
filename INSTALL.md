# Instalação

Requisitos da sessão atual: Ubuntu, GNOME, Python do sistema, PyGObject com GTK 3, libwnck, psutil e Pillow. Áudio usa PipeWire e WirePlumber. O instalador usa Git e systemd de usuário.

    /usr/bin/python3 scripts/install.py
    ~/.local/bin/lz status

Alt + Espaço é transferido do menu nativo da janela quando esse é o único conflito. Outros atalhos ocupados são preservados. O diretório ~/.local/bin pode precisar de uma nova sessão para aparecer no PATH.

OCR usa Tesseract local. Em Ubuntu x86-64 com metadados APT, use o instalador para extrair os pacotes verificados na conta. Se já houver um Tesseract do sistema, a aplicação o detecta.

    /usr/bin/python3 scripts/install-ocr.py

O menu opcional para GNOME 48 pode exigir nova sessão antes da ativação.

    gnome-extensions pack extensions/lz@local --out-dir /tmp
    gnome-extensions install /tmp/lz@local.shell-extension.zip
    gnome-extensions enable lz@local

Para atualizar a aplicação usando o repositório Git local, execute **lz update** e **lz update --apply**.

Ao mover o repositório de uma instalação existente, rode o instalador no novo checkout e passe **--relocate-from DIRETÓRIO_ANTERIOR**. A revisão instalada precisa estar no histórico do novo checkout.

## Instalação por modalidade

De um checkout local, use o Python do sistema. A verificação é somente leitura.

    /usr/bin/python3 -m lz install --check --minimal
    /usr/bin/python3 -m lz install --minimal
    /usr/bin/python3 -m lz install --check --full
    /usr/bin/python3 -m lz install --full

O modo mínimo instala a CLI na conta e deixa a integração gráfica para a instalação completa. De uma instalação existente, use `lz update --apply` para manter a modalidade registrada. O modo completo registra atalhos e os serviços do GNOME, com verificação prévia de dependências. Execute `lz platform` para ver os recursos detectados. Para usar o desktop circular em uma instalação completa X11, execute `lz enable circular`. Se a unidade `passagem-telas.service` já existir, o Lz usa essa unidade. Em uma nova conta, o Lz instala a unidade do repositório ao ativar o recurso.

Para importar preferências entre máquinas, use `lz export Lz.json`, copie o arquivo, revise com `lz import Lz.json` e aplique com `lz import Lz.json --apply`. Confira os itens de aparência e sessão no [inventário](PHASE2.md).

Para abrir o instalador gráfico, execute `/usr/bin/python3 -m lz install --gui`. Ele também oferece uma instalação gráfica sem serviços da sessão, equivalente a `lz install --graphical`. Ao selecionar o tema Lz, o instalador verifica a extensão User Themes e salva a configuração anterior para recuperação.

Use `lz export --desktop Lz.json` para incluir opções admitidas de cores, tema, ícones, workspaces e dock do GNOME. Na importação, esquemas ausentes e valores indisponíveis aparecem no relatório. Para reverter ajustes gráficos importados, use o snapshot indicado com `lz restore ID --desktop`.
