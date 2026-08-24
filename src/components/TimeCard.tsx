import type { TimeSlot } from '../types/trip'

export function TimeCard({ slot }: { slot: TimeSlot }) {
  return <article className="time-card" data-order={String(slot.order).padStart(2, '0')}>
    <time>{slot.time}</time>
    <p>{slot.text}</p>
  </article>
}
