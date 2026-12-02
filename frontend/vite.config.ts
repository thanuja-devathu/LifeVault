import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

const CONFIG_FILE = fileURLToPath(new URL('../config.env', import.meta.url))

/** Reads KEY=VALUE lines from the repository's single config file; real environment variables win. */
function readSharedConfig(): Record<string, string> {
  const fileValues: Record<string, string> = {}
  if (existsSync(CONFIG_FILE)) {
    for (const line of readFileSync(CONFIG_FILE, 'utf8').split('\n')) {
      const [, name, value] = line.match(/^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$/) ?? []
      if (name !== undefined && value !== undefined) fileValues[name] = value.trim()
    }
  }
  return { ...fileValues, ...(process.env as Record<string, string>) }
}

const config = readSharedConfig()
const configuredApiHost = config.APP_HOST || '127.0.0.1'
const apiHost =
  configuredApiHost === '0.0.0.0'
    ? '127.0.0.1'
    : configuredApiHost === '::'
      ? '::1'
      : configuredApiHost
const apiUrlHost = apiHost.includes(':') ? `[${apiHost}]` : apiHost
const apiPort = config.APP_PORT || '8000'
const apiPrefix = '/' + (config.API_PREFIX || '/api/v1').replace(/^\/+|\/+$/g, '')
const webServer = {
  host: config.FRONTEND_HOST || '127.0.0.1',
  allowedHosts: ['lifevault.test'],
  port: Number(config.FRONTEND_PORT || 5173),
  strictPort: true,
  proxy: { [apiPrefix]: { target: `http://${apiUrlHost}:${apiPort}`, changeOrigin: true } },
}

export default defineConfig({
  plugins: [react()],
  // Vitest keeps its own absolute base URL (set below) because jsdom cannot resolve relative ones.
  define: process.env.VITEST
    ? {}
    : { 'import.meta.env.VITE_API_BASE_URL': JSON.stringify(apiPrefix) },
  server: webServer,
  preview: webServer,
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    css: false,
    env: { VITE_API_BASE_URL: 'http://127.0.0.1:8000/api/v1' },
  },
})
