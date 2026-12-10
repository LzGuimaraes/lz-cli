# Estado dos recursos

| Recurso | Implementação e limites |
|---|---|
| Comandos e pesquisa | Aplicações, nomes de arquivos, cálculos, configurações, projetos, comandos nomeados, clipboard, perfis e processos com confirmação |
| Janelas | EWMH em X11, regiões configuráveis, layouts, modo acima das janelas e restauração de geometria |
| Workspaces por monitor | O GNOME oferece workspaces no primário ou sincronizados. Independência por monitor exige outro modelo de compositor |
| Clipboard | Histórico X11, transformações, itens fixos e retenção. Wayland fica sem captura global |
| Terminal | Perfil dedicado ao terminal flutuante, transparência e sessão preservada por minimização |
| Captura | Recorte e anotações em X11. OCR conforme a presença do motor e dos modelos. Em Wayland, o GNOME disponibiliza recorte via Print |
| Tradução e IA | Contrato de tradução com consentimento. Sem provedor configurado |
| Flutuantes | Posicionamento e restauração de uma janela real. Limites mínimos e redimensionamento dependem da aplicação |
| Cantos | Permanência em uma pequena região interna. A borda extrema segue disponível para o cursor circular do X11 |
| Áudio | PipeWire e WirePlumber. Volume de fluxos ativos, saída preferida, roteamento e perfis por dispositivo |
| Downloads | Simulação, classificação, duplicados por SHA-256, organização e desfazer. Rotina automática opcional |
| Sessão | Restauração de geometria, monitor e aplicações reconhecidas. Recuperação do conteúdo interno depende do aplicativo |
| Diagnóstico | Métricas da máquina. SMART depende de ferramenta e permissão do dispositivo |
| Backups | Snapshots de chaves e arquivos Basalto, importação e exportação JSON e rollback de versão local |

## Compatibilidade

O Basalto foi projetado para GNOME X11. Painel, CLI, busca, perfis e áudio usam APIs da conta que podem funcionar em Wayland. Gestão de janelas, recorte próprio, clipboard global e cantos requerem X11 nesta versão. A evolução em Wayland depende de APIs do compositor ou portais com consentimento.
