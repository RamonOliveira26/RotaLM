# Comparações possíveis no RotaLM

| Fonte consultada | Sinal, intervenção e limite de comparação |
|---|---|
| Jiang et al., [Mixtral of Experts v1](https://arxiv.org/abs/2401.04088v1), 2024 | Arquitetura esparsa, dois de oito especialistas por camada. Não fornece controle de cache para o Granite de oito entre 32. |
| Xue et al., [MoE-Infinity v3](https://arxiv.org/abs/2401.14361v3), 2025 | Mais próximo da plataforma de uso individual. Explora esparsidade de ativações, cache e movimentação em máquina com pouca memória de GPU. Aqui a comparação em CPU não reproduz o sistema heterogêneo. |
| Alizadeh et al., [LLM in a flash](https://aclanthology.org/2024.acl-long.678/), ACL 2024 | Acesso a pesos em flash, janela de reuso e organização física. A granularidade de neurônio não equivale ao especialista do replay. |
| Hoang, Samragh, Jaiswal e Cho, [SpecMD, ICML 2026, PMLR 306](https://proceedings.mlr.press/v306/hoang26d.html) | Comparador mais próximo para a decisão de expulsão. Estuda interações com pré-busca e colisões. A comparação abaixo isola a substituição. |

## Least-Stale adaptado

A [seção 4.2 e a figura 3 da revisão v1](https://arxiv.org/pdf/2602.03921v1#page=6) de *SpecMD: A Comprehensive Study On Speculative Expert Prefetching* separam especialistas anteriores dos acessados ou previstos na passagem atual e priorizam vítimas anteriores por posição. Texto dessa revisão sob [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Implementação independente, sem incorporar código ou figuras dos autores.

```text
para cada passagem e camada em ordem de execução
    consultar o grupo inteiro no estado de entrada
    para cada especialista na ordem do roteador
        em falta com cache cheio, escolher primeiro entre passagens anteriores
        dentro da classe escolher menor camada e depois acesso mais antigo
        renovar a passagem e a ordem de uso do par camada/especialista
```

Aqui uma passagem corresponde ao step. Não há pré-busca, descarte aproximado ou conhecimento de rotas futuras. Usamos desempate FIFO por último acesso na camada, slots uniformes globais, varredura O(B) por vítima e memória O(B) para a política. O ensaio materializa O(N) registros para repetir o mesmo traço. O artigo descreve filas de prioridade. Esta adaptação exclui medições físicas de VRAM e não altera a política por camada do motor.

Execute `rotalm literature --slots 2 3` para o exemplo sintético. Passagens (camada 0, camada 1) com IDs (0,0), (1,1), (2,0). Com duas vagas ambos erram seis vezes. Com três vagas, no início do terceiro passo restam (1,0), (0,1), (1,1) em ordem de uso. Para inserir (0,2) o LRU remove (1,0), solicitado logo depois. A adaptação remove (0,1) e obtém um acerto. Não se infere vantagem geral.

Use `rotalm literature --run ID --slots 16 32` somente com rotas de uma sequência em ordem de execução. O [Granite fixado](https://huggingface.co/ibm-granite/granite-3.0-1b-a400m-instruct/tree/ffec3c35bdfd97a06f0b4cd5fcc92cd9b1584445) e o [adaptador Transformers 4.53.3](https://github.com/huggingface/transformers/blob/v4.53.3/src/transformers/models/granitemoe/modeling_granitemoe.py) usam Apache 2.0. A [ficha E1](https://huggingface.co/datasets/carlosfelipe/moe-anywhere-routing-traces) também declara Apache 2.0. A revisão E1 323f524347d1239825a03e267a2bcb1e026aa5d9 contém IDs do Sage. Mantenha os espaços separados. Nenhum ganho do artigo é atribuído a este ensaio.
