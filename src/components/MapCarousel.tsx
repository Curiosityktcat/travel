import { useEffect, useRef, useState } from 'react'
import * as L from 'leaflet'
import type { Photo, Place } from '../types/trip'

const tileUrl = 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png'

export function MapCarousel({ place }: { place: Place }) {
  const mapContainer = useRef<HTMLDivElement>(null)
  const track = useRef<HTMLDivElement>(null)
  const [photos, setPhotos] = useState<Photo[]>(place.photos)
  const [index, setIndex] = useState(0)
  const total = photos.length + 1

  useEffect(() => {
    if (!mapContainer.current) return
    const map = L.map(mapContainer.current, {
      zoomControl: false, scrollWheelZoom: false, doubleClickZoom: false,
      boxZoom: false, keyboard: false, dragging: false, touchZoom: false,
      attributionControl: false,
    }).setView(place.coordinates, 15)
    L.tileLayer(tileUrl, { maxZoom: 18 }).addTo(map)
    const icon = L.divIcon({ className: '', html: '<span class="place-pin">●</span>', iconSize: [24, 24], iconAnchor: [12, 12] })
    L.marker(place.coordinates, { icon }).addTo(map).bindTooltip(place.name, { permanent: true, direction: 'top', offset: [0, -10] })
    const timer = window.setTimeout(() => map.invalidateSize(), 120)
    return () => { window.clearTimeout(timer); map.remove() }
  }, [place.coordinates, place.name])

  useEffect(() => setPhotos(place.photos), [place.photos])

  function move(step: number) {
    const node = track.current
    if (!node) return
    const next = Math.max(0, Math.min(total - 1, index + step))
    node.scrollTo({ left: next * node.clientWidth, behavior: 'smooth' })
  }

  function updateIndex() {
    const node = track.current
    if (node) setIndex(Math.max(0, Math.min(total - 1, Math.round(node.scrollLeft / (node.clientWidth || 1)))))
  }

  function removeBroken(photo: Photo) {
    // 失败项从数据视图中移除，页数随 React 状态同步，避免留下空白页和错误计数。
    setPhotos((current) => current.filter((item) => item.url !== photo.url))
    setIndex((current) => Math.min(current, total - 2))
  }

  return <div className="carousel">
    <div className="carousel-track" ref={track} tabIndex={0} onScroll={updateIndex}
      onKeyDown={(event) => { if (event.key === 'ArrowLeft') move(-1); if (event.key === 'ArrowRight') move(1) }}>
      <div className="carousel-slide">
        <div className="place-map" ref={mapContainer} aria-label={`${place.name}定位地图`} />
        <div className="map-label"><b>准确定位 · {place.coordinates[0].toFixed(4)}, {place.coordinates[1].toFixed(4)}</b><a href={place.mapLink} target="_blank" rel="noreferrer">在 Google Maps 打开 ↗</a></div>
      </div>
      {photos.map((photo) => <div className="carousel-slide" key={photo.url}>
        <img loading="lazy" src={photo.url} alt={`${place.name}参考照片`} onError={() => removeBroken(photo)} />
        <div className="photo-credit">参考照片 · {photo.source ? <a href={photo.source} target="_blank" rel="noreferrer">{photo.title ?? '查看来源'} ↗</a> : photo.title}</div>
      </div>)}
    </div>
    {index === 0 && photos.length > 0 && <span className="swipe-hint">左右滑看照片</span>}
    <button className="carousel-button previous" type="button" aria-label="上一张" disabled={index === 0} onClick={() => move(-1)}>‹</button>
    <button className="carousel-button next" type="button" aria-label="下一张" disabled={index === total - 1} onClick={() => move(1)}>›</button>
    <span className="page-count">{index + 1}/{total}</span>
  </div>
}
