# Blocos físicos v1

Use scan e required para orçar a publicação antes de pack(source, target, revision). A origem contém config.json e model.safetensors. O destino novo contém layout.json e opcionalmente experts.bin. Em copy=False o manifesto aponta para intervalos do Safetensors original. Em copy=True as projeções começam em múltiplos de 64 bytes. Ambas as variantes preservam o tipo e as escalas. Conversão para FP32 pertence ao leitor do motor.

A chave contém revisão, camada, especialista, projeção, tipo e ordem por linha. O manifesto registra modelo, chaves comuns mantidas na origem, SHA-256 do arquivo, intervalos e hashes individuais. Um bloco por vez passa pela RAM. Use reopen com validação integral antes de iniciar uma sessão e confira a identidade com o manifesto do experimento. O formato separa apenas gate, up e down. Roteador, normalizações, atenção e incorporação são comuns.
