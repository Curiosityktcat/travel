import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import 'leaflet/dist/leaflet.css'
import './styles/main.css'
import App from './App'

const root = document.getElementById('root')
if (!root) throw new Error('找不到页面挂载点 #root')

createRoot(root).render(<StrictMode><App /></StrictMode>)

// PWA 只缓存应用外壳；采集记录由 IndexedDB 管，避免缓存写请求造成重复。
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => { void navigator.serviceWorker.register('/sw.js') })
}
