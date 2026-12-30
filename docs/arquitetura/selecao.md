# Seleção experimental

A configuração policy trata da residência. execution é full por padrão, inclusive na leitura de perfis anteriores. Para habilitar seleção é preciso solicitar mass ou conditional, marcar experimental=true e usar o motor paginado compatível em CPU FP32 com medição. A grafia antiga policy=selection com adesão explícita é convertida para LRU e mass na serialização canônica. Traces e simulações não geram logits. A interface deve exigir confirmação explícita e conservar o rótulo experimental durante toda a execução.

Use validate_backend antes de abrir o motor. Os dados de SelectionRequest vêm do roteador nativo antes do despacho. SelectionDecision preserva a requisição, o motivo e os IDs mantidos na ordem original. Somente as projeções de especialistas transferíveis são elegíveis. Componentes compartilhados continuam fora da intervenção. Marque supported=false em camadas não cobertas pelo adaptador.
