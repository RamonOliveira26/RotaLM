# Fila de cópias

Crie um Scheduler por execução com um produtor que respeite job.cancelled antes de publicar na reserva privada. Use submit(key, deadline=...) com prazo absoluto em nanossegundos monotônicos para especulação e mandatory=True para promover a mesma chave ou enfileirar demanda. Há no máximo capacity pendentes mais uma transferência ativa por trabalhador. Entre demandas vale ordem de entrada. Uma fila cheia de demandas recusa a nova submissão.

job.wait(timeout) limita a espera do consumidor. O produtor pode continuar se houver outros interessados. cancel retira o plano especulativo sem interromper uma demanda promovida. Uma cópia atrasada permanece identificada por late. O proprietário deve fechar com shutdown antes de reaproveitar os recursos. Se o prazo de encerramento expirar, preserve o isolamento da execução até nova chamada de shutdown e audit igual a (0,0,0).
