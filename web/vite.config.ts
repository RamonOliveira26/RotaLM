import { defineConfig } from "vite";

// A política do servidor só permite fontes locais em arquivos.
export default defineConfig({ build: { assetsInlineLimit: 0 } });
