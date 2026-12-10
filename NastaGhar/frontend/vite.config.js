import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import fs from 'fs'
import path from 'path'
import crypto from 'crypto'

function templateManifestPlugin() {
  return {
    name: 'vite-plugin-template-manifest',
    closeBundle() {
      try {
        const srcManifestPath = path.resolve(__dirname, 'src/templates/template-manifest.json')
        const distDir = path.resolve(__dirname, 'dist')
        const distManifestPath = path.resolve(distDir, 'template-manifest.json')

        if (fs.existsSync(srcManifestPath) && fs.existsSync(distDir)) {
          const raw = fs.readFileSync(srcManifestPath, 'utf-8')
          const data = JSON.parse(raw)

          // Calculate hash of emitted assets
          const assets = fs.readdirSync(path.resolve(distDir, 'assets'))
          const hashes = {}
          for (const asset of assets) {
            const buf = fs.readFileSync(path.resolve(distDir, 'assets', asset))
            hashes[asset] = crypto.createHash('sha256').update(buf).digest('hex')
          }

          data.build_timestamp = new Date().toISOString()
          data.bundle_hashes = hashes

          fs.writeFileSync(distManifestPath, JSON.stringify(data, null, 2), 'utf-8')
          console.log('✓ Generated dist/template-manifest.json with chunk integrity hashes')
        }
      } catch (err) {
        console.warn('Could not generate dist/template-manifest.json:', err.message)
      }
    },
  }
}

function hmrBfcachePlugin() {
  return {
    name: 'vite-plugin-hmr-bfcache',
    apply: 'serve',
    transformIndexHtml() {
      return [
        {
          tag: 'script',
          injectTo: 'head-prepend',
          children: `(() => {
  if (typeof window === 'undefined' || !window.WebSocket) return;
  const NativeWS = window.WebSocket;
  const sockets = new Set();
  function WrappedWebSocket(url, protocols) {
    const ws = protocols !== undefined ? new NativeWS(url, protocols) : new NativeWS(url);
    const isViteHmr = protocols === 'vite-hmr' || (typeof url === 'string' && url.includes('token=') && url.includes(window.location.host));
    if (isViteHmr) {
      sockets.add(ws);
      ws.addEventListener('close', () => sockets.delete(ws));
    }
    return ws;
  }
  WrappedWebSocket.prototype = NativeWS.prototype;
  WrappedWebSocket.CONNECTING = NativeWS.CONNECTING;
  WrappedWebSocket.OPEN = NativeWS.OPEN;
  WrappedWebSocket.CLOSING = NativeWS.CLOSING;
  WrappedWebSocket.CLOSED = NativeWS.CLOSED;
  window.WebSocket = WrappedWebSocket;
  window.addEventListener('pagehide', () => {
    sockets.forEach((ws) => {
      try {
        if (ws.readyState === NativeWS.OPEN || ws.readyState === NativeWS.CONNECTING) {
          ws.close(1000, 'pagehide');
        }
      } catch {}
    });
  });
})();`,
        },
      ];
    },
  }
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const backend = env.VITE_BACKEND_URL || 'http://127.0.0.1:8000'
  return {
    plugins: [react(), templateManifestPlugin(), hmrBfcachePlugin()],
    server: {
      host: '127.0.0.1',
      port: 5173,
      proxy: {
        '/api': { target: backend, changeOrigin: true },
        '/healthz': { target: backend, changeOrigin: true },
      },
    },
  }
})
