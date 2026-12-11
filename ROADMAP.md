# Estado dos recursos

| Recurso | Implementação e limites |
|---|---|
| Comandos e pesquisa | Aplicações, arquivos, cálculos e comandos nomeados. Busca de conteúdo por demanda, com filtros locais e exclusões |
| Produtividade local | Notas Markdown, versões de arquivos e Dev Center com projetos Git e inspeção de recursos locais |
| Janelas | EWMH em X11, regiões configuráveis, layouts, modo acima das janelas e restauração de geometria |
| Workspaces por monitor | O GNOME oferece workspaces no primário ou sincronizados. Independência por monitor exige outro modelo de compositor |
| Clipboard | Histórico X11, transformações, itens fixos e retenção. Wayland fica sem captura global |
| Terminal | Perfil dedicado ao terminal flutuante, transparência e sessão preservada por minimização |
| Captura | Recorte e anotações em X11. OCR conforme a presença do motor e dos modelos. Em Wayland, o GNOME disponibiliza recorte via Print |
| Tradução e IA | Contrato legado de tradução e Lz Intelligence com cinco adaptadores. Ativação e revisão explícita por consulta |
| Flutuantes | Posicionamento e restauração de uma janela real. Limites mínimos e redimensionamento dependem da aplicação |
| Cantos | Permanência em uma pequena região interna. A borda extrema segue disponível para o cursor circular do X11 |
| Áudio | PipeWire e WirePlumber. Volume de fluxos ativos, saída preferida, roteamento e perfis por dispositivo |
| Downloads | Simulação, classificação, duplicados por SHA-256, organização e desfazer. Rotina automática opcional |
| Sessão | Registra janela, monitor, estado e workspace quando acessível. A restauração reutiliza workspaces ainda disponíveis. Recuperação do conteúdo interno depende do aplicativo |
| Diagnóstico | Métricas da máquina e SMART já publicado pelo UDisks. Leitura adicional depende da ferramenta e da permissão do dispositivo |
| Backups | Snapshots privados, perfis portáteis com campos admitidos e rollback de versão local |

## Compatibilidade

O Lz foi projetado para GNOME X11. Painel, CLI, busca, perfis e áudio usam APIs da conta que podem funcionar em Wayland. Gestão de janelas, recorte próprio, clipboard global e cantos requerem X11 nesta versão. A evolução em Wayland depende de APIs do compositor ou portais com consentimento.

## Validação na máquina

- GNOME 48 em X11. Painel conferido em larguras de 1050 e 640 px com memória, CPU e SSD reais.
- Alt + Espaço abriu a central pelo atalho do GNOME. O resultado de uma expressão de teste foi conferido na interface.
- F12 abriu o terminal flutuante. A mesma janela foi ocultada e restaurada.
- Geometria e modo sempre visível foram aplicados a uma janela descartável.
- Uma seleção X11 isolada verificou texto, imagem, busca e rejeição de credencial de teste.
- Recorte real X11 abriu o editor GTK. O Tesseract reconheceu uma amostra local em português.
- PipeWire listou quatro saídas e aceitou ajuste de volume e roteamento de um fluxo silencioso.
- Busca amostrada por nome em aproximadamente 22 ms. Amostra de métricas em cerca de 130 ms. Os tempos dependem da carga e do conjunto de arquivos.
- Testes automatizados de cálculo, busca, retenção, filtros, layout, Downloads, recuperação e consentimento estão em tests.

A [Fase 2](PHASE2.md) distingue evidências, experimentos e pendências por ambiente.
