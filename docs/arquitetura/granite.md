# Mapa de pesos do Granite

Compatibilidade limitada a Transformers 4.53.3 e ao SHA-256 registrado em [preparação](preparacao.md). O comando `python -m rotalm.model.granite` produz o mapa JSON offline do snapshot conferido. Em memória use mapped(model). Offsets de arquivo partem do byte zero. Offsets de memória são relativos ao armazenamento do parâmetro nomeado, em bytes no tipo atual.

Na implementação local, GraniteMoeTopKGating calcula logits em FP32 após a projeção, escolhe top-K, aplica softmax ao grupo e volta ao tipo de entrada. A ordenação dos índices achatados reagrupa pares por especialista. O eixo zero identifica o especialista. A entrada fundida tem dimensões E × 2I × H e a saída E × H × I. A operação linear multiplica pela transposta do peso. A metade inicial recebe SiLU (gate) e multiplica a segunda (up) elemento a elemento. Down projeta para H. O coeficiente do par multiplica a saída antes da soma por índice do token.

Para a revisão real, a incorporação escala por 12, a atenção por 0,015625, a contribuição residual por 0,22 e os logits finais são divididos por 6. Esses fatores ficam fora do cálculo do especialista. A miniatura usa seus próprios parâmetros. O teste reconstrói o bloco por produtos matriz-vetor assimétricos e compara com o despacho nativo. Tolerância FP32 absoluta 1e-6 e relativa 1e-5 para mudanças de ordem de soma neste controle.
