import { defineConfig } from 'vite';
import { fileURLToPath } from 'node:url';

export default defineConfig({
  base: './',
  build: { rollupOptions: { input: {
    installer: fileURLToPath(new URL('./index.html', import.meta.url)),
    guide: fileURLToPath(new URL('./siguientes-pasos.html', import.meta.url)),
  } } },
});
