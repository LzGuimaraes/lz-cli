# Instalação

Requisitos da sessão atual: Ubuntu, GNOME, Python do sistema, PyGObject com GTK 3, libwnck, psutil e Pillow. Áudio usa PipeWire e WirePlumber. O instalador usa Git e systemd de usuário.

    /usr/bin/python3 scripts/install.py
    ~/.local/bin/lz status

Alt + Espaço é transferido do menu nativo da janela quando esse é o único conflito. Outros atalhos ocupados são preservados. O diretório ~/.local/bin pode precisar de uma nova sessão para aparecer no PATH.

OCR usa Tesseract local. Em Ubuntu x86-64 com metadados APT, use o instalador para extrair os pacotes verificados na conta. Se já houver um Tesseract do sistema, a aplicação o detecta.

    /usr/bin/python3 scripts/install-ocr.py

O menu opcional para GNOME 48 pode exigir nova sessão antes da ativação.

    gnome-extensions pack extensions/basalto@local --out-dir /tmp
    gnome-extensions install /tmp/basalto@local.shell-extension.zip
    gnome-extensions enable basalto@local

Para atualizar a aplicação usando o repositório Git local, execute **lz update** e **lz update --apply**.

Ao mover o repositório de uma instalação existente, rode o instalador no novo checkout e passe **--relocate-from DIRETÓRIO_ANTERIOR**. A revisão instalada precisa estar no histórico do novo checkout.
