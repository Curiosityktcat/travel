import type { Place } from '../types/trip'
import { MapCarousel } from './MapCarousel'

export function PlaceCard({ place }: { place: Place }) {
  return <article className="place-card">
    <header><h4>{place.name}</h4><span>定位 → 照片</span></header>
    <MapCarousel place={place} />
    <div className="place-copy">
      <p>{place.introduction}</p>
      <div className="external-links">
        {place.sourceUrl && <a href={place.sourceUrl} target="_blank" rel="noreferrer">官方 / 参考资料 ↗</a>}
        <a href={place.mapLink} target="_blank" rel="noreferrer">导航定位 ↗</a>
      </div>
    </div>
  </article>
}
