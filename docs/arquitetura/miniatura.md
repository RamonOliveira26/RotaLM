# Controles sintéticos

A partir do ambiente dev, use o uv local com UV_PROJECT_ENVIRONMENT apontando a .venv-cpu e execute `uv sync --locked --extra dev --extra cpu`. Nesse ambiente rode `python -m pytest -q tests/test_miniature.py` sem rede, com OMP_NUM_THREADS=1. O primeiro carregamento do PyTorch pode demorar.

Em rotalm.model.miniature, weights gera matrizes com semente 17. direct usa NumPy por token, micro aplica PyTorch aos dois especialistas selecionados de cada camada. Empates no controle favorecem o menor índice. A camada densa opcional usa tanh. A tolerância 1e-12 corresponde à aritmética FP64 em tensores pequenos.

tiny_granite instancia a classe da biblioteca com atenção eager, duas camadas, quatro especialistas, escolha de dois e vocabulário de 32 IDs. INPUT contém IDs locais sem interpretação linguística. O teste de restauração exige igualdade bit a bit no mesmo backend CPU.
