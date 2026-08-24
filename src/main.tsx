import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import 'leaflet/dist/leaflet.css'
import './styles/main.css'
import App from './App'

const root = document.getElementById('root')
if (!root) throw new Error('找不到页面挂载点 #root')

createRoot(root).render(<StrictMode><App /></StrictMode>)
