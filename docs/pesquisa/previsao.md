# Estimador de inclusão

predict combina a distribuição por cosseno, frequências recentes com decaimento e sucessores observados no horizonte. Cada vetor soma K. Use top-K constante no histórico e o mesmo Corpus da consulta. Pesos iguais por padrão, renormalizados para as fontes disponíveis. Use mix unitário em uma das três posições para isolar a fonte. O parâmetro support exige um mínimo de contribuições para vizinhos e transições. O histórico começa no primeiro grupo observado.

A suavização inicial mistura 10% do prior uniforme K/E, reduzindo certezas prematuras. A ausência de evidência gera vetor vazio. O custo inclui a consulta fornecida. Para auditoria serialize asdict da previsão, sem texto, e recupere top(P). evaluate calcula precisão, cobertura e Brier apenas nas decisões emitidas, além de abstenção sobre o total e dez faixas de calibração com contagem, média prevista e fração observada.
