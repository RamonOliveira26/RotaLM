# Busca exata

Cada Corpus fixa modelo, revisão, camada, fase, horizonte, dimensão, especialistas, semente, divisão e normalização. Gere Pair com um vetor esparso de pares coordenada e valor não negativo calculado antes do alvo. build aceita apenas IDs de calibração e alvos exatamente no horizonte. Prefixos com a mesma direção normalizada são agregados com peso igual por pedido. support conta contribuições de pedidos por perfil, que podem se repetir entre vizinhos.

Construa Exact(meta, perfis) e use query(vetor, meta, k, mínimo). O limiar é inclusivo mas similaridade zero não dá evidência. Vetores vazios resultam em abstenção. A distribuição de inclusão é a média ponderada pela similaridade. bytes_index mede a representação JSON canônica, sem estimar RSS. duration_ns mede a consulta local.
