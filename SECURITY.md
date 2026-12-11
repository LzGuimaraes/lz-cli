# Segurança e privacidade

- Clipboard pausado por padrão. Quando ativo, o histórico local usa diretório privado, limite de tamanho e retenção. Ignora sinalizadores de gerenciadores de senha e padrões conhecidos de credenciais. Texto ou imagem sensível sem sinalizador ainda pode ser registrada. Pause antes de manusear segredos.
- OCR roda localmente. Tradução pede confirmação para cada texto e envia somente o trecho escolhido ao comando configurado. Evite colocar segredos em argumentos gravados na configuração.
- A busca percorre nomes nas pastas pessoais selecionadas, ignora diretórios ocultos e atalhos simbólicos e trabalha sem índice remoto.
- Encerramento de processos pede confirmação, verifica dono e identidade do processo e usa SIGTERM. O diagnóstico é somente leitura.
- A organização de Downloads é opcional e ignora colisões. Movimentos só são revertidos quando o arquivo corresponde à identidade registrada.
- Layouts guardam a classe do aplicativo, o identificador desktop, a geometria e o monitor. Títulos, parâmetros do processo e conteúdo ficam fora do registro.
- O Lz usa permissões da conta. O Ubuntu 25.04 chegou ao fim do suporte em janeiro de 2026. [Comunicado oficial](https://discourse.ubuntu.com/t/ubuntu-25-04-plucky-puffin-reached-end-of-life-on-15th-january-2026/75079)

- O Lz Intelligence exige ativação e revisão de cada envio. Chaves HTTP ficam no Secret Service. O fallback entre serviços exige autorização para os dois destinos no mesmo envio. [Configuração e privacidade de IA](INTELLIGENCE.md)
