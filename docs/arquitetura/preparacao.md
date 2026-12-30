# Preparação do Granite

Defina ROTALM_STATE com uma pasta privada. O padrão é .rotalm na pasta pessoal. Confira `rotalm model list` e então rode `rotalm model prepare --profile granite-cpu`. Para operação sem rede use `--local PASTA` apontando ao snapshot ou ao cache específico com snapshots/REVISÃO. A preparação copia apenas arquivos permitidos. Execute um preparador por destino.

A [revisão IBM](https://huggingface.co/ibm-granite/granite-3.0-1b-a400m-instruct/tree/ffec3c35bdfd97a06f0b4cd5fcc92cd9b1584445) declara Apache 2.0. O [inventário público](https://huggingface.co/api/models/ibm-granite/granite-3.0-1b-a400m-instruct/revision/ffec3c35bdfd97a06f0b4cd5fcc92cd9b1584445?blobs=true) lista um Safetensors único sem índice separado. Os nove arquivos somam 2.673.985.163 bytes. Reserve mais 512 MiB. Arquivos incompletos ficam em .partial e nova execução retoma por intervalo quando possível. Conteúdo com hash divergente fica isolado como .invalid.

Use `rotalm model verify --profile granite-cpu` sem rede para conferir hashes e manifesto. A instalação valida identidade dos bytes. A compatibilidade estrutural e geração exigem inspeção posterior. Não aponte o backend para staging, não execute código remoto e não carregue pickle.

## Inspeção inicial

O módulo modeling_granitemoe.py do pacote Transformers 4.53.3 obtido para o perfil CPU apresenta SHA-256 `84511c7123e99c480ccca2bf6b6a6c854456dba5b0ec823a1a45229be3a8a108`. GraniteMoeTopKGating seleciona logits com topk e aplica softmax no grupo. O despacho reordena pares por especialista. O cabeçalho da primeira camada identifica duas projeções fundidas, de formas [32,1024,1024] e [32,1024,512], e roteador [32,1024]. Conferir todas as camadas antes de autorizar intervenção.
