# Entrada local

No perfil CPU com o estado selecionado, execute `rotalm tokenize --example email-pt` ou troque para python-pt, misto-pt, ambiguo-pt, email-var ou python-var. Somente exemplos públicos exibem IDs de tokens na CLI. A biblioteca recebe texto ou uma sequência de Message com sistema opcional e turnos alternados. Não há histórico global. O enquadramento usa o template local diretamente em modo tokenizado. Delimitadores especiais no conteúdo são recusados.

Reserve tokens com --max-new-tokens. Entradas que excedem o contexto são recusadas. --truncate permite remover o final da última mensagem do usuário. O resultado informa caracteres removidos em removed_chars. O corte preserva caracteres Unicode e reaplica o template ao texto reduzido, sem cortar os papéis nem reaproveitar tokens de outro pedido.
