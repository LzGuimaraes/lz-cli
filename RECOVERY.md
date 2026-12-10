# Recuperação

- **Recurso individual.** Execute **basalto disable clipboard**, **basalto disable desktop** ou **basalto disable circular**. As mesmas operações aceitam launcher, windows, terminal, capture, audio e downloads. Use enable para reativar.
- **Perfil ativo.** Execute **basalto dev --off** para recuperar notificações, energia, brilho e luz noturna registrados no perfil.
- **Preferências.** Consulte **basalto backup --list** e restaure com **basalto restore ID**. Acrescente --desktop para incluir preferências do GTK, GNOME e Terminal admitidas pelo snapshot.
- **Versão do aplicativo.** Execute **basalto rollback** quando já houver uma versão anterior instalada.
- **Downloads.** Execute **basalto clean --undo** para recuperar o local anterior dos arquivos que ainda correspondem aos movimentos registrados.
- **Desinstalação.** Execute **/usr/bin/python3 scripts/uninstall.py --yes**. O script remove serviços e entradas da aplicação, recupera o menu de janela anterior e preserva os dados privados de recuperação.

As rotinas anteriores de aparência estão em ~/.local/share/basalto-desktop. Para recuperar a aparência anterior à personalização visual, execute primeiro **estilo-mac.py restore** e, em seguida, **desktop.py restore**, usando Python do sistema e os arquivos dessa pasta.
