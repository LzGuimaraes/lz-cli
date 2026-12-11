# Produtividade local

## Smart Search

    lz search orçamento --root ~/Documentos --ext odt --days 30
    lz search orçamento --content --root ~/Documentos --ext md --exclude Contratos
    lz search --root ~/Downloads --min-bytes 1048576

Na central de comandos, digite `conteúdo: termo` para pesquisa textual nas pastas padrão. A busca usa UTF-8, metadados e limites de tempo, resultados e bytes. Ela ignora links simbólicos, caminhos ocultos e nomes ou extensões comumente associados a credenciais. Use `--exclude NOME` para acrescentar exclusões. O JSON sinaliza uma interrupção por limite. A indexação e a busca semântica estão previstas para avaliação posterior.

## Time Machine

    lz versions save ~/Documentos/rascunho.md
    lz versions list ~/Documentos/rascunho.md
    lz versions diff ~/Documentos/rascunho.md ID_ANTERIOR ID_RECENTE
    lz versions restore ~/Documentos/rascunho.md ID_ANTERIOR --to ~/Documentos/recuperado.md

O registro tem limite de 4 MiB por arquivo, até dez versões por arquivo, retenção de 30 dias aplicada em novos registros e teto total de 64 MiB. Para observar os arquivos diretamente dentro de uma pasta, execute `lz versions watch PASTA` e confirme. O monitoramento usa eventos do sistema, aceita `--exclude NOME` e termina com Ctrl + C. A recuperação grava em um novo arquivo com permissões privadas. Versões ficam no estado privado da conta.

## Notas rápidas

Abra com `lz notes` ou pelo Control Center. A janela flutuante salva ao digitar, aceita Markdown como texto e oferece busca, fixação e exportação `.md`. As notas ficam no diretório de estado, fora do perfil portátil.

## Dev Center

    lz dev-center add MeuProjeto ~/Documentos/meu-projeto
    lz dev-center list
    lz dev-center open MeuProjeto --editor code
    lz dev-center ports
    lz dev-center containers
    lz dev-center services
    lz dev-center ssh
    lz dev-center logs lz-desktop.service

A janela pelo Control Center reúne projetos registrados, alterações Git, portas, Docker local, serviços de usuário, referências SSH e logs selecionados. Para diagnóstico com IA, copie o trecho escolhido para o Lz Intelligence e confira a prévia. A seleção de uma referência SSH é local. A interface usa o socket Unix do Docker e mostra somente informações disponíveis para a conta atual.

## Sessões

Os comandos existentes `lz session save NOME` e `lz session restore NOME` mantêm os perfis nomeados. A restauração usa o monitor salvo quando ele estiver presente. Em outro monitor, ajusta posições e dimensões proporcionalmente à área útil. Acrescente `--existing` para atuar somente nas janelas abertas. A restauração depende da identidade do aplicativo e da geometria em X11.

## Em investigação

- **Gestos.** O mesmo fluxo de movimento alimenta o desktop circular. Um protótipo precisa de modificador explícito, cancelamento e teste com arraste e cantos antes de ativação em conta real.
- **Foco.** O perfil de estudo existente controla banners. Detecção de janela ativa em X11 pode usar Wnck. Uma política automática precisa evitar mudanças de foco enquanto o usuário digita.
- **Notificações.** Filtros e prioridades são funções do shell e das aplicações. Um histórico novo precisa de integração consentida com a sessão e política de retenção. Os perfis existentes são a alternativa disponível.
- **Desenvolvimento.** Use `lz dev-center start PROJETO COMANDO` para revisar e executar um comando previamente cadastrado nas preferências Lz. A inspeção de Docker permanece disponível pelo socket local.
