# Contrato de backend

Após verify, use `inspect(state_root() / REVISION)` de rotalm.model.backend com a raiz e revisão de rotalm.model.registry. A inspeção confere offsets, vocabulário, configuração, atenção e projeções sem ler o corpo dos tensores. A revisão Granite aceita somente a topologia fixada, com 218 tensores BF16. Os controles sintéticos também exercitam camadas densas, pesos separados por especialista e reconhecimento de caminhos compartilhados.

Antes de abrir um backend, valide a GenerationRequest com capabilities.validate e o ModelSpec. Geração não concede intervenção. Seleção exige despacho e adesão. O ciclo é open, prefill, step até parada e close inclusive após cancel. ExpertKey distingue projeções, revisões, tipos e disposições.
