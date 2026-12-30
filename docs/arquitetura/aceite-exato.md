# Diagnóstico da rota exata

Execute no perfil CPU com OMP_NUM_THREADS=1, HF_HUB_OFFLINE=1 e o diretório privado em ROTALM_STATE. Escolha um nome novo para cada relatório.

```sh
python scripts/accept_exact.py --output .local/aceite-mini.json
python scripts/accept_exact.py --real --output .local/aceite-real.json
python scripts/accept_exact.py --cuda
```

O ensaio instrumentado cria processos separados por variante. Os dois casos reabrem os modelos e pools dentro da mesma variante. Na miniatura, os 24 primeiros bytes UTF-8 de cada exemplo viram IDs sintéticos após o marcador inicial. O modelo real usa a mensagem pública completa com seu tokenizador. Dois textos independentes de calibração fornecem os grupos do fim da entrada e da primeira etapa incremental. O processo de calibração de custos usa o pacote verificado. A decisão pode não emitir plano. É uma demonstração, sem tamanho amostral para testar H1.

O relatório preserva IDs, rotas, desvios, cargas do pool, leituras do arquivo, tempo instrumentado de geração, pico RSS amostrado e, nas políticas comparáveis, custo da busca e espera. Em modo integral as cargas incluem o preenchimento antes do primeiro forward. O despacho exige leituras reais e contagem positiva de chamadas. Uma saída diferente, violação de orçamento ou degradação invalida o conjunto.

A opção CUDA é uma trilha de conformidade de dispositivo separada. Verifica dependências e paridade da miniatura sob estresse quando há GPU. A política contextual concorrente está validada apenas na CPU. Não combine medições entre dispositivos.

## Observação de RLM-048

| Caso sintético | IDs gulosos em todos os modos | Cargas LRU / observação / contextual | Bytes antecipados | Cargas antecipadas usadas |
| --- | --- | --- | --- | --- |
| E-mail | 24, 24, 24 | 11 / 11 / 11 | 2.304 | 1 |
| Python | 3, 3, 3 | 12 / 12 / 12 | 0 | 0 |

Os modos com duas vagas por camada usaram 9.216 bytes de especialistas. O controle integral usou 18.432 bytes. O pico RSS observado nas dez execuções variou entre 285.970.432 e 287.248.384 bytes. Uma antecipação consumida não reduziu o volume total de leitura. O controle recomendado permanece LRU sob demanda.

## Reestimativa

Entre o primeiro commit e a verificação do meio do projeto transcorreram cerca de 260 minutos nesta máquina. A média observada de aproximadamente 5,5 minutos por etapa projeta mais 4,4 horas de sessão para 48 etapas com carga semelhante. Isso é uma referência de execução automatizada. Uma única bateria de pressão de memória levou mais de dez minutos. Reserve margem adicional para interface, ambientes limpos, aquisição de dependências e regressões. A estimativa humana restante no mapa é de 223 horas-pessoa. A campanha real e a espera por hardware exigem planejamento separado.
