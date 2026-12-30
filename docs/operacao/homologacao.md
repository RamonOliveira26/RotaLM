# Homologação da jornada

Execute no ambiente de desenvolvimento com ROTALM_PYTHON apontando para CPython 3.12 com venv e pip. A pasta de saída deve existir e ficar fora dos arquivos rastreados.

```sh
python scripts/accept_release.py .local/kit .local/acceptance.json
```

O ensaio instala o conjunto offline em pasta temporária e copia somente o controlador de teste. O Python isolado importa o pacote de site-packages. A sessão abre o servidor instalado em loopback, sem acesso a um catálogo anterior. O teste pareia, rejeita uma entrada não permitida e seleção sem adesão, confere as rotas, cancela um pedido enfileirado, compara LRU e FIFO, realiza uma campanha simulada curta e valida o ZIP. Após fechar e reabrir verifica o estado, busca iscas em arquivos, cria uma cópia, adiciona outra execução, restaura e reabre o relatório. O diretório temporário é descartado. Guardar o relatório resumido ao lado do hash da candidata.

## Pendências por impacto

| Impacto | Pendência | Verificação |
|---|---|---|
| Bloqueia CPU | Memória livre para a referência, geração integral, relatório e comparação física no alvo | Em perfil CPU, `rotalm doctor --json`, `rotalm model verify --profile granite-cpu`, `rotalm verify --profile cpu`, `python scripts/accept_exact.py --real` e `python -m pytest --with-model --with-slow -rs tests/test_native.py tests/test_parity.py tests/test_accept_exact.py` |
| Bloqueia GPU | Driver e dispositivo compatíveis, cópia e paridade no alvo | Em perfil CUDA, `rotalm verify --profile cuda`, `python scripts/accept_exact.py --cuda` e `python -m pytest --with-cuda -rs tests/test_cuda.py` |
| Bloqueia afirmações científicas | Campanha real congelada, controle de qualidade e revisão | Seguir o [caderno](../pesquisa/caderno.md) e revisar exclusões antes de novo ensaio |
| Bloqueia suporte Linux | Falta execução em Linux x86_64 | Preparar kit na máquina alvo e repetir [matriz](matriz.md) e jornada acima |
| Exige acompanhamento | Alerta Pillow e depreciação do cliente HTTP em testes | Repetir auditorias de [privacidade](privacidade.md) e suíte de bloco antes de promoção |

O controle de seleção deve permanecer isolado. Verificar aviso, consentimento e equivalência com `npm --prefix web test -- lab.spec.ts` e os testes de seleção do perfil CPU. O teste da instalação básica exige recusa sem adesão. Não interpretar a ausência de GPU ou sensores como medida zero.
