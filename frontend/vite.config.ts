import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  build: { rollupOptions: { input: ['index.html', 'assets/ss7-campo.html'] } },
  plugins: [
    react(),
    {
      name: 'siscap-campo',
      enforce: 'post',
      apply: 'build',
      generateBundle(_, bundle) {
        const html = bundle['assets/ss7-campo.html'];
        if (html?.type !== 'asset') throw Error('Falta el formulario de campo');
        const recursos = [
          '/assets/ss7-campo.html',
          ...Array.from(String(html.source).matchAll(/(?:src|href)="(\/assets\/[^"]+)"/g), (x) => x[1]),
        ];
        if (recursos.length < 2) throw Error('Faltan archivos para trabajar sin conexión');
        const worker = readFileSync('src/ss7-worker.js', 'utf8');
        const version = createHash('sha256')
          .update(String(html.source) + worker)
          .digest('hex')
          .slice(0, 16);
        this.emitFile({
          type: 'asset',
          fileName: 'ss7-worker.js',
          source: worker
            .replace('__ARCHIVOS__', JSON.stringify(recursos))
            .replace('__VERSION__', JSON.stringify(version)),
        });
      },
    },
  ],
  server: {
    host: '0.0.0.0',
    port: 5173,
    watch: {
      usePolling: true, // Necesario para Docker en algunos sistemas
    },
  },
});
