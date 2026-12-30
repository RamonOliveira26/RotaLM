# Matriz local da candidata

Use `python scripts/check.py quick` para a árvore de desenvolvimento e `python scripts/check.py block` para incluir ensaios lentos. A suíte geral admite omissões identificadas de recursos opcionais. Para decidir a distribuição do perfil básico, a partir do ambiente dev com interface compilada, Chrome ou Chromium do Playwright, UV e ROTALM_PYTHON configurados como na [instalação](instalacao.md), rode

```sh
python scripts/install/kit.py .local/candidate
python scripts/release_check.py .local/candidate .local/matrix
```

A matriz extrai a plataforma local, compila duas vezes a partir dos mesmos ativos, compara hashes do kit e wheel, instala sem checkout, abre a página com porta padrão ocupada, executa três verificações instaladas, testa integração, restauração e privacidade e exige duas jornadas no navegador. Use matrix.json para os resultados. XML pode conter caminhos pessoais. Não compartilhar a pasta. Uma etapa interrompida ou sem relatório final impede a liberação. O fluxo remoto só roda por disparo manual do proprietário e não constitui comprovação de outro sistema.

| Capacidade | Exigência adicional | Repetição |
|---|---|---|
| Demonstração offline | Manual, bundle, integridade de instalação, wheel reproduzível, integração, privacidade e navegador, seguidos de homologação | `rotalm verify --profile offline` e matriz |
| Inferência CPU | Pesos, geração, relatório do alvo, paridade, memória física e despacho exato sem omissões | `rotalm verify --profile cpu` e `python scripts/accept_exact.py --real` |
| Inferência CUDA | Cada prova anterior em GPU, incluindo equivalência no dispositivo | `rotalm verify --profile cuda` e `python scripts/accept_exact.py --cuda` |
| Pesquisa | Campanha real congelada, qualidade e auditoria | [Caderno](../pesquisa/caderno.md) |

O retorno 3 de verify indica recurso externo pendente, 1 indica falha. Resultado editable do checkout não substitui a validação do RECORD instalado. Executar verify CPU no perfil com recursos suficientes pode carregar o modelo e rodar os dois exemplos. CUDA permanece bloqueado sem paridade própria. A matriz automática básica só pode aprovar a demonstração local. Nenhum teste sintético, opcional omitido ou driver detectado concede os outros selos. Os testes de seleção requerem perfil CPU, controles de equivalência e consentimento separado.
