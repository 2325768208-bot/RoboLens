import { defineConfig } from 'vite'
export default defineConfig({
  build: {
    outDir: '../src/robolens/static',
    emptyOutDir: true,
    // Local responses are no-store. Stable names avoid orphaned bundles on repeated Wheel builds.
    rollupOptions: {
      output: { entryFileNames: 'assets/app.js', assetFileNames: 'assets/[name][extname]' },
    },
    license: { fileName: 'assets/licenses.txt' },
  },
})
