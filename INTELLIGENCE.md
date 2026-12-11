# Lz Intelligence

A inteligência fica desativada em contas novas. Abra **Control Center → Inteligência** para escolher o provedor, guardar a chave no Secret Service, testar a conexão e selecionar um modelo. Depois de salvar, abra o assistente pelo painel, por `lz ai gui` ou por **Super + Alt + I** quando o atalho estiver disponível no GNOME.

A janela aceita texto colado e, quando a sessão disponibiliza a seleção primária, o botão **Usar seleção**. **Ctrl + Enter** abre a prévia. A prévia mostra o destino, as instruções e todas as mensagens incluídas. O histórico local vem desativado. **Nova conversa** pode limpar as mensagens guardadas. A opção **Somente Ollama local** bloqueia os outros provedores no Lz.

## CLI

    lz ai status
    lz ai providers
    lz ai config --enable --provider ollama --model qwen2.5:3b --local-only
    lz ai providers --models ollama
    lz ai chat Como organizar minhas notas?
    journalctl --user -p err -n 20 | lz ai explain --preview
    journalctl --user -p err -n 20 | lz ai explain
    printf '%s\n' 'Boa tarde' | lz ai translate

O modo interativo lê a confirmação do terminal mesmo quando a consulta vem de um pipe. Sem terminal interativo, revise com `--preview` e use `--yes` para autorizar a mesma entrada. Arquivos que mudam entre a prévia e o envio devem ser revisados novamente. O texto da resposta sai em stdout. A prévia, limites e consumo saem em stderr durante o envio.

`lz ai doctor` inclui métricas e capacidades locais. Logs e erros ficam sob seleção explícita. `lz ai find` faz busca por nome usando termos da consulta e inclui os caminhos candidatos na prévia. `fix`, `optimize`, `review` e `security` produzem sugestões textuais. A aplicação de comandos é uma operação separada, feita manualmente. **Ctrl + C** interrompe a CLI. **Cancelar consulta** interrompe o assistente. O provedor pode contabilizar trabalho já realizado antes do cancelamento.

O fallback CLI pode ser autorizado por consulta com `--fallback PROVEDOR` e, se preciso, `--fallback-model MODELO`. Os dois destinos aparecem na mesma prévia. O fallback só ocorre em falha transitória anterior ao primeiro trecho da resposta. A janela permite selecionar outro provedor manualmente e rever o envio.

## Provedores

| Provedor | Configuração e limites |
|---|---|
| Codex CLI | Use uma versão que oferece `--ephemeral`, `--ignore-user-config`, `--ignore-rules` e JSONL. Faça login pelo comando oficial `codex login` com ChatGPT. O Lz usa `codex exec` em diretório temporário, com sandbox de leitura, recursos de execução desativados e busca web desativada. Os limites seguem a assinatura. [Modo não interativo](https://developers.openai.com/codex/noninteractive) |
| Groq | Registre a chave com `lz ai config --credential groq`. Liste modelos com `lz ai providers --models groq`. A franquia depende da conta. Quando disponíveis, os cabeçalhos de cotas e a contagem de tokens aparecem na interface. [Limites Groq](https://console.groq.com/docs/rate-limits) |
| Gemini | Registre a chave do projeto com `lz ai config --credential gemini`. O catálogo oferece os modelos de geração de texto disponíveis para a chave. O Lz limita a saída por requisição e exibe erros de quota. Confira a franquia e a configuração de cobrança no projeto. [Modelos Gemini](https://ai.google.dev/api/models) |
| OpenRouter | Selecione um modelo específico. No modo gratuito, o Lz valida o catálogo, exige `:free` e pede teto de preço zero ao gateway. Para outro modelo, a autorização de cobrança é por consulta. A política padrão solicita retenção zero, que pode reduzir a disponibilidade. [Roteamento OpenRouter](https://openrouter.ai/docs/guides/routing/provider-selection) |
| Ollama | Usa HTTP no loopback e aceita somente modelos locais listados pelo servidor. `keep_alive=0` pede a liberação da memória depois da consulta. Para i5-1135G7 e 16 GB, comece com Qwen2.5 1.5B ou 3B quantizado. Gemma 3 4B quantizado é uma opção a testar. Baixe modelos separadamente, se desejar. A opção oficial de desligar recursos de nuvem fica no servidor Ollama. [Modo local Ollama](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features) |

As três chaves HTTP exigem `secret-tool` e um Secret Service acessível. As preferências Lz ficam em `intelligence.json`. O histórico fica no diretório privado de estado e usa até 20 mensagens. As preferências de IA, chaves e histórico ficam fora de `lz export`.

O App Server do Codex oferece eventos e controles mais finos por JSON-RPC, inclusive cancelamento de turnos. Uma integração futura precisa de testes adicionais de isolamento, autenticação e negociação de capacidades. [Protocolo App Server](https://developers.openai.com/codex/app-server)

## Voltar ao estado inicial

Desative com `lz ai config --disable` ou pelo Control Center. Para revogar uma chave guardada, use `lz ai config --forget-credential PROVEDOR`. O histórico pode ser limpo no assistente antes de desativar a interface.
