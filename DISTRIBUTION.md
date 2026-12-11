# Preparação de distribuição

O build usa uma revisão Git, a versão declarada em `pyproject.toml` e o timestamp do commit. Os arquivos gerados incluem o pacote `.deb` independente de arquitetura, um tarball instalável por conta e `SHA256SUMS`. A execução é local.

    /usr/bin/python3 scripts/build-release.py /tmp/lz-release
    cd /tmp/lz-release
    sha256sum -c SHA256SUMS
    dpkg-deb --info lz-cli_0.2.0_all.deb

Para experimentar sem instalar no sistema, extraia o tarball em um diretório da conta, abra a pasta extraída e execute `/usr/bin/python3 -m lz install --check --minimal`. Use `--minimal`, `--graphical` ou `--gui` para escolher o modo de instalação. Preserve a pasta de origem enquanto essa instalação estiver em uso.

Em Ubuntu e Debian, o gestor de pacotes pode instalar o `.deb` verificado com `apt install ./lz-cli_0.2.0_all.deb`, sob autorização administrativa na máquina de destino. O pacote fornece `/usr/bin/lz`. Para integração com a sessão, execute `lz install --full` na conta gráfica após a verificação de ambiente. A matriz em [Fase 2](PHASE2.md) delimita a evidência por distribuição.

## Promoção e assinatura

1. Valide a versão e o inventário de direitos da revisão candidata. Gere o build a partir dessa revisão.
2. Compare os hashes do pacote e do tarball gerados em ambientes equivalentes. Revise a lista de arquivos de ambos.
3. Assine `SHA256SUMS` com a chave de release autorizada e publique separadamente a impressão digital verificada por um canal do mantenedor. Um formato possível é assinatura destacada com `gpg --armor --detach-sign SHA256SUMS`.
4. Antes de instalar, o destinatário pode executar `gpg --verify SHA256SUMS.asc SHA256SUMS` e `sha256sum -c SHA256SUMS`, com a chave de assinatura já validada. Checksums sozinhos aferem a integridade em relação ao manifesto recebido.
5. Use GitHub Releases como canal de distribuição depois de aprovar a licença, a chave, a revisão e as notas de lançamento. O workflow atual compila e verifica arquivos no runner.

A atualização por conta usa a revisão local e mantém a versão anterior disponível por `lz rollback`. Para o pacote gerenciado pelo sistema, mantenha o `.deb` verificado da versão anterior e use o gestor de pacotes para reversão. RPM e PKGBUILD ficam para validação em Fedora e Arch.

A landing page tem raiz estática em `site/`. Sirva essa pasta por HTTPS na VPS e mantenha os links de download apontando ao canal oficial de releases.
