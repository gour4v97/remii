import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';

const page = (path) => fileURLToPath(new URL(path, import.meta.url));

export default defineConfig({
  root: '.',
  base: './',
  plugins: [svelte()],
  clearScreen: false,
  resolve: {
    alias: [
      { find: /^@tauri-apps\/api\/core$/, replacement: page('./bridge/core.js') },
      { find: /^@tauri-apps\/api\/event$/, replacement: page('./bridge/event.js') },
    ],
  },
  build: {
    outDir: '../python/ui',
    emptyOutDir: true,
    rollupOptions: {
      input: {
        main: page('./index.html'),
        overlay: page('./overlay/overlay.html'),
      },
    },
  },
});
