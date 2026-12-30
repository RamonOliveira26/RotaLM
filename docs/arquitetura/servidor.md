# Serviço local

Inicie com `python -m rotalm serve --host 127.0.0.1 --port 8765`. Use --open para abrir o navegador quando o cliente estiver instalado. O terminal mostra o código de pareamento uma vez. Não compartilhe nem grave a saída do terminal. A autorização vale cinco minutos. Encerre com Ctrl+C e reinicie para novo pareamento.

Apenas GET /api/v1/health e POST /api/v1/session são públicos na API. Envie o código em JSON no campo code. Operações mutáveis exigem Origin idêntica ao endereço exibido e X-RotaLM igual a 1. A sessão por cookie HttpOnly e SameSite Strict dura uma hora. Sem CORS global, proxies, acesso externo, WebSocket ou logs de requisição. GET /api/v1/capabilities exige sessão.

São no máximo 1 MiB por corpo, 24 requisições em processamento e 240 chamadas por minuto neste servidor de usuário único. Não exponha por proxy. O controle de sessão não protege contra outro processo malicioso com acesso à mesma conta local.
