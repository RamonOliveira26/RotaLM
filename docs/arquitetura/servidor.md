# Serviço local

Inicie com `python -m rotalm serve --host 127.0.0.1 --port 8765`. Use --open para abrir o navegador quando o cliente estiver instalado. O terminal mostra o código de pareamento uma vez. Não compartilhe nem grave a saída do terminal. A autorização vale cinco minutos. Encerre com Ctrl+C e reinicie para novo pareamento.

Apenas GET /api/v1/health e POST /api/v1/session são públicos na API. Envie o código em JSON no campo code. Operações mutáveis exigem Origin idêntica ao endereço exibido e X-RotaLM igual a 1. A sessão por cookie HttpOnly e SameSite Strict dura uma hora. Sem CORS global, proxies, acesso externo, WebSocket ou logs de requisição. GET /api/v1/capabilities exige sessão.

São no máximo 1 MiB por corpo, 24 requisições em processamento e 240 chamadas por minuto neste servidor de usuário único. Não exponha por proxy. O controle de sessão não protege contra outro processo malicioso com acesso à mesma conta local.

## Integração v1

A especificação é local em `src/rotalm/api/openapi/v1.json` e `events-v1.json`. A ferramenta v1 em `scripts/client.py` usa as versões do lock. Gere com `python scripts/client.py` e confira com `python scripts/client.py --check`. A comparação conservadora exige preservar operações e esquemas existentes. Acrescente operações independentes ou introduza nova versão ao modificar contratos. O cliente de mesma origem é `web/src/api/client.ts`.

Use o cliente com Node 24 no ensaio `python -m pytest -q tests/test_contract.py --with-slow`. O ensaio cria duas instâncias sucessivas em portas livres com estado temporário, encerra o supervisor e confere os filhos do processo. A CI manual também compara os arquivos gerados.

Após 401 descarte a autorização, interrompa a assinatura local e refaça o pareamento com o novo código do terminal. Uma mutação sem resposta pode ser reapresentada com o mesmo corpo e key. Não a repita com outro identificador sem verificar o estado. Fechar a janela não solicita cancelamento. Use POST no endereço de cancelamento da execução e acompanhe o estado até o fim. Veja [execuções](execucoes-api.md) e [eventos](sse.md).
