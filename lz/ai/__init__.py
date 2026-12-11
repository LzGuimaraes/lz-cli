"""Lz Intelligence. Dados de entrada e respostas são tratados como texto."""

PROVIDERS = {"codex": "Codex CLI", "groq": "Groq", "gemini": "Google Gemini",
             "ollama": "Ollama local", "openrouter": "OpenRouter"}
TASKS = {
    "chat": "Converse sobre a pergunta.",
    "doctor": "Interprete as métricas locais e indique próximos passos de diagnóstico.",
    "explain": "Explique o texto, código, comando ou erro, com os efeitos relevantes.",
    "fix": "Proponha uma correção manual e reversível.",
    "translate": "Traduza para o idioma pedido, com português do Brasil como padrão.",
    "find": "Interprete o pedido de busca e destaque os resultados locais adequados.",
    "optimize": "Sugira ajustes reversíveis com justificativa e como medir ganhos.",
    "review": "Revise o trecho e destaque problemas de correção, manutenção e riscos.",
    "security": "Faça somente revisão defensiva e proponha mitigações. Evite explorações e reproduções de ataque.",
}
