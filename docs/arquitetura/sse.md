# Fluxo local v1

Abra EventSource em /api/v1/runs/ID/events com o cookie de sessão. Escute progress, token, metric, warning, end e failure. Feche ao receber evento terminal e recupere o estado durável por GET na execução. Fechar a conexão preserva o trabalho. A autorização é reavaliada no fluxo.

O identificador é crescente por execução, com espaços para fragmentos. Ignore repetições e envie Last-Event-ID ao retomar. Uma reconexão já encerrada recebe 204. O heartbeat é comentário a cada cinco segundos ociosos. Reenvio de texto só pelo buffer em RAM, até 128 fragmentos em 16 execuções e validade de cinco minutos após término. A fila de transporte comporta 64 itens. O aviso gap indica lacuna. Nunca concatene partes separadas como se fossem uma resposta integral.

produced_ns é monotônico no worker antes da decodificação. sent_ns identifica o envio na API. Preserve os primeiros valores separadamente e meça chegada no cliente com o relógio local dele. Não subtraia relógios de processos distintos. Um envio com espera superior a dez segundos encerra o consumidor quando o transporte retorna.
