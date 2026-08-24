import type { Media } from '../types/trip'

export function PhotoGallery({ photos }: { photos: Media[] }) {
  if (!photos.length) return <p className="empty-note">尚未记录本人照片。</p>
  return <div className="photo-gallery">{photos.map((photo) => <figure key={photo.id ?? photo.url}>
    <img src={photo.url} loading="lazy" alt={photo.caption ?? '旅行照片'} />
    {photo.caption && <figcaption>{photo.caption}</figcaption>}
  </figure>)}</div>
}
