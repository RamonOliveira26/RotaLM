# Custos por especialista

Use `table = calibrate(pack, "cpu")` e `cost, reason = estimate(table, environment(pack), size, horizon)` em rotalm.bench.calibration. O tamanho é o débito FP32 em bytes. O horizonte conta quantas projeções individuais poderiam se sobrepor à movimentação. A janela é uma estimativa superior simples, a confirmar pela linha temporal. Sem Cost omita o candidato no Planner e preserve o motivo.

A tabela serializável usa duas passagens de aquecimento e sete repetições por operação e classe. Mediana e desvio absoluto mediano ficam em nanossegundos. A leitura inclui conferência de integridade e conversão da faixa da origem. A cópia local é uma referência separada. A decisão mede o Planner com uma previsão controlada, sem a recuperação do contexto. CUDA acrescenta cópia de memória fixada com confirmação por evento. Medimos tempo de parede incluindo enfileiramento e espera.

Validações de conteúdo ficam fora da janela medida. Uma observação menor que cinco resoluções do relógio invalida a classe. Mudanças de hardware informado, sistema, threads, precisão, biblioteca, caminho de origem ou identidade do pacote invalidam a tabela. Recalibre após alterações de hardware mesmo quando o sistema divulgar uma identificação genérica.
