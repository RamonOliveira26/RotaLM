# Candidatos do índice

Indexed compartilha Corpus, Profile e o refinamento da busca exata. Para propor candidatos, some produtos de coordenadas presentes em até 90% dos perfis. Refine por cosseno completo os primeiros cap em ordem de contribuição e ID. Com até small perfis, menos de k candidatos ou limite menor que k, percorra todo o acervo. As coordenadas ignoradas podem causar perda de recall fora dessas condições.

Use save em novo arquivo e mantenha o digest no manifesto separado. restore requer o digest externo e os metadados esperados e reconstrói as listas para verificação. O JSON não contém código executável. Consulte coordinates, build_ns, bytes e fallback_rate. Os ensaios de test_index usam a própria consulta de controle para verificar o vizinho conhecido. Não estimam generalização.
