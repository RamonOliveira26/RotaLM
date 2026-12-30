# Pressão de memória

No perfil CPU, execute `python -m rotalm.bench.memory` para a miniatura e acrescente `--real` para o exemplo público de e-mail. O relatório JSON registra cada capacidade em processo novo. O preparo da origem em disco tem processo próprio. Cada ensaio interrompe a geração após um token no prefill e outro no decode, deixando o cache KV observável até o fechamento.

- capacity inclui vagas FP32 e a área de conversão BF16 por camada. experts mede o comprimento dos buffers presentes nas vagas. pool_peak inclui reservas transitórias e alinhamento. A leitura acumulada é lógica.
- rss contém picos amostrados do processo e filhos por fase, com observação adicional nas fronteiras. Inclui bibliotecas, alocadores, ativações, instrumentação e páginas compartilhadas. Um pico breve pode escapar. shared_upper estima a maior diferença observada entre RSS somado e USS nas fronteiras, quando disponível. Não some isso novamente ao total.
- sampling_fraction é a fração do tempo de parede gasta dentro das coletas, inclusive espera e sobreposição. Não permite subtrair um custo causal da geração. O intervalo nominal de 25 ms depende do agendamento. Este ensaio é instrumentado.
- Antes de cada processo, o orçamento estimado deve caber. O monitor solicita parada a 90% do limite de RSS ou abaixo de 128 MiB de RAM livre. A interrupção é cooperativa entre etapas e camadas. Uma alocação no interior de um kernel pode ultrapassar o limiar. Evite operar junto ao limite do sistema.

O critério de residência compara bytes vivos com a reserva e inspeciona os parâmetros e buffers do modelo. O pico de RSS pode variar em outra direção por causa do carregamento de bibliotecas e de decisões do sistema operacional. Use a paridade em separado antes de alegar equivalência.
