# Atualização e restauração

Feche o servidor e os processos da CLI. Use o iniciador gerenciado para que a trava de manutenção cubra as sessões. Chamadas diretas ao módulo, inclusive scripts externos, devem parar antes. O bloqueio do SQLite gate.sqlite é compartilhado durante o uso e exclusivo na manutenção. O catálogo também recusa estados não terminais.

Na pasta do kit novo, defina as variáveis no PowerShell

```powershell
$base = "$HOME/RotaLM"
$v = Get-Content "$base/current" -First 1
$p = "$base/versions/$v/Scripts/python.exe"
& $p -I manage.py $base backup "$base/copia-01"
./install.ps1 $base offline
Get-ChildItem "$base/versions" -Name
```

Escolha o identificador da versão recém-testada em versions. Para ativar, substituir NOVA pelo identificador e indicar uma nova pasta de backup.

```powershell
& $p -I manage.py $base activate "$base/antes-02" --version NOVA
python launch.py $base inventory
& $p -I manage.py $base rollback "$base/antes-02"
```

Para restaurar a primeira cópia, trocar antes-02 por copia-01. No Linux usar o executável versions/ID/bin/python com os mesmos argumentos. A candidata lê user_version 1 e inicializa catálogos vazios, rejeita versões superiores. O snapshot inclui SQLite via API de backup, artefatos ativos, config.json opcional e plano, checkpoint e tentativas JSON de campanhas. Manter a cópia privada. Configurações legadas selection com adesão válida migram para execution mass na cópia usando Settings. Para usar o arquivo migrado, indicar explicitamente --config no comando compatível.

A restauração compara SHA-256 de toda a cópia, verifica SQLite e cada artefato. Só substitui current depois de abrir o inventário e executar a demonstração no ambiente alvo. A pasta anterior é preservada. Se houver erro, conferir current e usar uma nova pasta de backup no próximo ensaio. Uma cópia incompleta pode ficar para diagnóstico. Os arquivos da lixeira, fragmentos órfãos, logs, exportações externas, datasets e pesos ficam de fora. Revalidar ou preparar novamente os recursos externos após a troca. Manter a versão referenciada pelo backup disponível.

Remover somente versão inativa por `manage.py BASE uninstall PASTA_IGNORADA --version ID`. Para retirar o aplicativo inteiro, após parar os processos, remover apenas a pasta versions e os arquivos do kit. Guardar current, data, state-* e cópias até decidir separadamente sobre a exclusão conforme [privacidade](privacidade.md).
