# Fronteiras de tempo

Use Timing.mark com accepted e finished no serviço. Encapsule fila, preparação, carga, tokenização, busca e prefill com region usando queue, preparation, load, tokenize, decision e prefill. Para cópias use copy. Registre generated no domínio engine após prefill_start desse domínio e emitted com índice do token no instante em que o serviço disponibiliza o evento. No domínio client registre sent e visible quando aparecer o primeiro texto não vazio.

TTFT de serviço inclui a fila. Os intervalos entre eventos emitidos são preservados em nanossegundos. TPOT é a média deles e a taxa é o inverso da média em segundos. Sem intervalo positivo a taxa é nula. Com zero tokens também falta TTFT. O relatório mantém cancelamento e duração total. Relógios de outros domínios são marcados como incompatíveis para diferenças com o serviço. Cópias e decisões têm união e sobreposição separadas da duração total.
