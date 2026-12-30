# Tempos do dispositivo

Chame accel.measure() na fronteira de início e accel.report() após o ensaio. Cada sessão mantém origem comum aos streams do mesmo dispositivo. O relatório em nanossegundos converte as durações dos eventos CUDA em milissegundos. A precisão continua sendo a dos eventos originais. O domínio host mede a parede do trecho observado até confirmar e consultar os eventos.

A união cobre cópias e regiões de kernels de especialistas, incluindo agregação. O campo overlap_ns conta cada trecho com duas ou mais regiões ativas uma vez. A espera de cálculo aparece separada, inclusive o custo da dependência. Não some intervalos de dispositivos distintos nem subtraia tempo de GPU do relógio do host. O diagnóstico retém eventos até report. Limite o comprimento do ensaio.

Uma chave já atribuída a uma vaga só conta como acerto se o evento de cópia estiver completo na consulta. Toda leitura do destino espera sua cópia e uma nova gravação espera o uso anterior. Mantenha o perfil desabilitado se o teste condicional de estresse falhar ou ficar sem execução.
