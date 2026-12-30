# Despacho CPU FP32

Crie Dispatcher com WeightStore validado e Pool. execute aceita camada, estados em lote unitário, IDs por posição e pesos FP32. grouped recebe a ordem de especialistas do roteador, os índices de posição e os coeficientes correspondentes. Uma única chamada linear fundida atende posições que compartilham o mesmo especialista. A agregação por índice ocorre na ordem agrupada de referência.

A vaga armazena gate, up e down em FP32. BF16 é ampliado pela cópia dos bits para a metade alta e zeros na metade baixa, com staging de uma projeção. Orce a maior vaga e o staging no mesmo teto. Estados e acumulador são transitórios externos. work enumera pares calculados, especialistas, bytes lógicos lidos e tamanho do acumulador. Aumentar a capacidade não muda o caminho aritmético.
