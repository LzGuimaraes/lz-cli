# Recuperação

- **Recurso individual.** Execute **lz disable clipboard**, **lz disable desktop** ou **lz disable circular**. As mesmas operações aceitam launcher, windows, terminal, capture, audio e downloads. Use **lz enable** para reativar.
- **Perfil ativo.** Execute **lz dev --off** para recuperar notificações, energia, brilho e luz noturna registrados no perfil.
- **Preferências.** Consulte **lz backup --list** e restaure com **lz restore ID**. Acrescente --desktop para incluir preferências do GTK, GNOME e Terminal admitidas pelo snapshot.
- **Versão do aplicativo.** Execute **lz rollback** quando já houver uma versão anterior instalada.
- **Downloads.** Execute **lz clean --undo** para recuperar o local anterior dos arquivos que ainda correspondem aos movimentos registrados.
- **Desinstalação.** Execute **/usr/bin/python3 scripts/uninstall.py --yes**. O script remove serviços e entradas da aplicação, recupera o menu de janela anterior e preserva os dados privados de recuperação.

As rotinas anteriores de aparência estão em ~/.local/share/lz-desktop. Para recuperar a aparência anterior à personalização visual, execute primeiro **estilo-mac.py restore** e, em seguida, **desktop.py restore**, usando Python do sistema e os arquivos dessa pasta.

A migração para Lz guarda as versões instaladas anteriores em ~/.local/state/lz/migration/previous-releases.tar.gz. O comando **lz rollback** alterna entre as instalações que já usam os caminhos Lz.

- **Perfil portátil.** Depois de `lz import PERFIL --apply`, use o ID que o comando exibiu com `lz restore ID`. Perfis portáteis carregam preferências Lz tipadas. O snapshot privado local também preserva os ajustes que ficaram fora da exportação.
- **Instalação mínima.** Use `lz uninstall` para retirar o executável da conta. As preferências e os arquivos de recuperação ficam disponíveis.
