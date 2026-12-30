# Fila local

Crie Queue com o Catalog compartilhado e um Supervisor por dispositivo. start inicia a supervisão. submit reserva um ID idempotente por operação e chave. A identidade inclui corpo público, dispositivo e impressão adicional para conteúdo efêmero. O texto privado não é campo do corpo persistente. Pedidos interativos aguardando têm precedência sobre campanhas. Não interrompem um proprietário atual.

A transação de claim associa a tentativa ao processo e uma chave exclusiva. A renovação é periódica. recover não rouba o dispositivo de um processo ainda identificado pelo mesmo PID e instante de criação. Quando esse proprietário desaparece, marque a execução interrompida. O resultado público só pode ser consultado como concluído após a transação que publica a referência do artefato verificado e libera a posse.

shutdown fecha a entrada e aguarda drenagem até o prazo. Após o prazo encerra os filhos particulares e recupera a posse expirada. Itens ainda na fila sobrevivem à reinicialização. Estados terminais são definitivos. A partida usa spawn em todas as plataformas.
