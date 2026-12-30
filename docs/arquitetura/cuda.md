# Perfil CUDA experimental

Use o ambiente cuda isolado. Passe a CudaPaged os mesmos argumentos de Paged, device="cuda:0" e device_limit em bytes. O pool global informa o número de vagas no dispositivo e o teto de buffers do host. Cada vaga tem uma origem CPU FP32 em memória fixada e um destino FP32. A área de conversão BF16 é compartilhada pelo proprietário. As projeções vêm do arquivo verificado. A carga de parâmetros comuns passa primeiro pela CPU. Reserve margem separada para KV, ativações e alocadores.

O roteador original transfere apenas a tabela de contagens int64 para o host. count_bytes mede esse volume lógico. As posições e coeficientes permanecem no dispositivo. router_ns inclui o roteador e a espera da tabela. decision_ns registra a busca de vaga. O evento de cópia protege a origem e libera o consumo. O evento após o último uso protege o destino. O fechamento aguarda esses eventos. Use um único stream de cálculo por execução.

Valide com `python -m pytest tests/test_cuda.py --with-cuda -rs` e confira o doctor. O teste de dependências independe do acelerador. Um salto do teste de integração mantém o perfil sem homologação.
