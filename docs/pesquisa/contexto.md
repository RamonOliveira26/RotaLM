# Sinal textual local

Use Encoder.encode com texto disponível antes da geração. As regras detectam redação, código, resumo, matemática e conversa em português ou inglês. Python isoladamente não é instrução de programação. Um pedido pode ativar várias classes. Nenhum sinal resulta em abstenção. Em E1 passe None, reservando a tarefa verdadeira para diagnóstico separado. declared representa categoria fornecida explicitamente.

Para method="ngrams", treine Encoder.fit com o manifesto e textos de calibração. Usamos trigramas de caracteres, centroide normalizado e cosseno mínimo de 0,2. Preserve classes a até 10% da melhor pontuação. A confiança é uma heurística, sem calibração probabilística. duration_ns inclui a decisão. confusion utiliza os rótulos só após a estimativa.
