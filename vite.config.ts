import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// 站点部署在 .12 的 travel.service（静态目录 dist/），
// 端口与反代由 systemd + cloudflared 决定，这里只管构建。
export default defineConfig({
  plugins: [react()],
  server: { host: '0.0.0.0', port: 1590 },
  preview: { host: '0.0.0.0', port: 1590 },
})
