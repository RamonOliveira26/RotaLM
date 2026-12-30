# Falhas e reinício

Use attempt(fábrica, pedido, prepare=vincular) com uma fábrica que cria um backend independente da mesma configuração. O callback opcional vincula a política após a abertura. O registro fecha a tentativa com duração, bytes observados quando disponíveis e mensagem segura. Uma falha de previsão desativa novas especulações. A geração degradada ainda depende das projeções exatas da origem. Falha na demanda descarta a saída incompleta.

Para reiniciar explicitamente, passe a tentativa anterior em previous. Preserve a anterior. O ID de reinício só pode ser consumido uma vez no conjunto. totals recusa IDs duplicados e suprime a média comparativa quando houver falha, cancelamento ou degradação. O tempo total inclui todas as tentativas. Não altere dispositivo, orçamento ou precisão dentro do mesmo braço.
