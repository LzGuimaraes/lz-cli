# Terminal Basalto

O Basalto é o nome visual do Terminal e da ajuda da CLI Lz. O prompt usa o rótulo literal luiz@basalto e mostra o diretório atual na primeira linha. O símbolo na segunda linha indica onde digitar.

## Camadas da aparência

| Camada | Controle |
|---|---|
| GNOME Terminal e GTK 3 | A barra, os controles e seus estados de mouse e foco usam CSS local, escopado à janela do Terminal. A área clicável é maior que o disco colorido. Um processo que já carregou GTK pode precisar ser encerrado e reaberto para reler o CSS. |
| VTE e perfil | A área útil tem padding de 18 px. O perfil usa JetBrainsMono Nerd Font Mono a 12 pt quando disponível. O cursor, as cores ANSI e a opacidade do conteúdo usam preferências nativas do perfil. Na versão do Ubuntu que oferece os três controles de transparência, o perfil padrão usa 4%. |
| Zsh | O prompt em duas linhas usa expansão nativa, largura limitada para diretórios longos e cantos de Powerline com a Nerd Font. Mantém um caminho de renderização sem glifos privados para máquinas sem a fonte, e respeita NO_COLOR. |
| lz help | A ajuda usa células de terminal, bordas arredondadas e cor ANSI de primeiro plano. A partir de 92 colunas, usa duas colunas; em janelas menores, empilha os grupos. As tabelas usam o fundo padrão do VTE. Saída redirecionada e NO_COLOR usam o texto padrão do parser. |

Os controles são uma adaptação da referência SVG com cores próprias e símbolos visíveis no hover ou no foco por teclado. O contorno de foco favorece a navegação por teclado. A opacidade do perfil permite a composição com o que está abaixo e depende do compositor. O CSS do GTK 3 permite estilizar os elementos da janela e não fornece um efeito de desfoque do conteúdo atrás do VTE.

## Aplicar e desfazer

    lz terminal --style
    lz terminal --restore-style

A restauração recupera o perfil e o bloco de aparência anteriores, preservando o restante da configuração do Zsh e do GTK. A atualização guarda o registro do visual anterior para permitir voltar uma etapa por vez. Sessões de terminal abertas continuam disponíveis durante a alteração.

Para instalar a fonte em outra máquina, use a variante **JetBrainsMono Nerd Font Mono** com a licença fornecida no arquivo oficial. [Nerd Fonts](https://github.com/ryanoasis/nerd-fonts/releases)
