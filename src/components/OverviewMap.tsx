import { useEffect, useRef } from 'react'
import * as L from 'leaflet'
import type { Route, Trip } from '../types/trip'

const tileUrl = 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png'

export function OverviewMap({ trip, routes }: { trip: Pick<Trip, 'overviewStops' | 'flightLegs'>; routes: Route[] }) {
  const container = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!container.current || !trip.overviewStops?.length) return
    const map = L.map(container.current, { scrollWheelZoom: false })
    L.tileLayer(tileUrl, { maxZoom: 18, attribution: '© OpenStreetMap' }).addTo(map)
    trip.overviewStops.forEach((stop, index) => {
      const icon = L.divIcon({ className: '', html: `<span class="number-pin">${index + 1}</span>`, iconSize: [32, 32], iconAnchor: [16, 16] })
      L.marker(stop.coordinates, { icon }).bindTooltip(stop.name, { permanent: true, direction: index % 2 ? 'bottom' : 'top' }).addTo(map)
    })
    routes.filter((route) => route.intercity).forEach((route) => L.polyline(route.geometry, { color: '#0e6775', weight: 4, opacity: 0.8 }).addTo(map))
    trip.flightLegs?.forEach((leg) => L.polyline(leg, { color: '#587251', dashArray: '8 8', weight: 3 }).addTo(map))
    map.fitBounds(trip.overviewStops.map((stop) => stop.coordinates), { padding: [32, 32] })
    const timer = window.setTimeout(() => map.invalidateSize(), 120)
    return () => { window.clearTimeout(timer); map.remove() }
  }, [routes, trip])

  return <section className="section" id="route-map">
    <div className="section-heading"><div><span className="section-kicker">04</span><h2>路线地图</h2></div><p>公路实线 · 航班虚线 · 8 个城市编号</p></div>
    <div className="overview-map map-frame" ref={container} />
    <p className="map-caption">路线用于行前规划；当天以实时导航、道路规定和检查站要求为准。</p>
  </section>
}
