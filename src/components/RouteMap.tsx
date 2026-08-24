import { useEffect, useRef } from 'react'
import * as L from 'leaflet'
import type { Route } from '../types/trip'
import { formatKm } from '../lib/format'

const tileUrl = 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png'

function endpointIcon(label: string) {
  return L.divIcon({ className: '', html: `<span class="map-endpoint">${label}</span>`, iconSize: [30, 30], iconAnchor: [15, 15] })
}

export function RouteMap({ route }: { route: Route }) {
  const container = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!container.current) return
    const map = L.map(container.current, { scrollWheelZoom: false, attributionControl: false })
    L.tileLayer(tileUrl, { maxZoom: 18 }).addTo(map)
    const line = L.polyline(route.geometry, { color: '#0e6775', weight: 4, opacity: 0.9 }).addTo(map)
    L.marker(route.start, { icon: endpointIcon('起') }).addTo(map)
    L.marker(route.end, { icon: endpointIcon('终') }).addTo(map)
    map.fitBounds(line.getBounds(), { padding: [24, 24] })
    // 折叠区刚展开时尺寸尚未稳定，延迟重算能避免地图只画出左上角。
    const timer = window.setTimeout(() => map.invalidateSize(), 120)
    return () => { window.clearTimeout(timer); map.remove() }
  }, [route])

  return <section className="route-box" aria-label={`${route.label}路线`}>
    <div className="route-heading">
      <strong>{route.label}</strong>
      <span>{formatKm(route.km)} · 纯导航 {route.hours}h · 建议预留 {route.suggestedHours ?? route.hours}h</span>
    </div>
    <div className="route-map map-frame" ref={container} />
    <div className="external-links">
      <a href={route.google} target="_blank" rel="noreferrer">Google Maps 导航 ↗</a>
      <a href={route.osm} target="_blank" rel="noreferrer">OpenStreetMap 路线 ↗</a>
    </div>
  </section>
}
