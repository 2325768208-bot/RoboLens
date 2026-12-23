import { defineConfig } from '@playwright/test'
export default defineConfig({
  testDir: './tests',
  workers: 1,
  timeout: 30000,
  use: {
    baseURL: process.env.ROBOLENS_URL || 'http://127.0.0.1:8765',
    viewport: { width: 1440, height: 960 },
    launchOptions: { executablePath: process.env.ROBOLENS_BROWSER },
  },
})
