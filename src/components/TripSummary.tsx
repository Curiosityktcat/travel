import { useState } from 'react'
import type { Trip } from '../types/trip'
import { tripDays } from '../lib/format'
import { readBoolean, todoKey, writeBoolean } from '../lib/storage'

export function TripSummary({ trip }: { trip: Trip }) {
  const [checked, setChecked] = useState<Record<string, boolean>>(() => Object.fromEntries(
    (trip.todos ?? []).map((todo) => [todo.id, readBoolean(todoKey(trip.id, todo.id), `honeymoon:${todo.id}`)]),
  ))
  const safety = trip.notes?.find((note) => note.title === '安全调整')

  function toggle(id: string, value: boolean) {
    setChecked((current) => ({ ...current, [id]: value }))
    writeBoolean(todoKey(trip.id, id), value)
  }

  return <section className="section" id="summary">
    <div className="section-heading"><div><span className="section-kicker">01</span><h2>行程总结</h2></div><p>{tripDays(trip.startDate, trip.endDate)} 天 {tripDays(trip.startDate, trip.endDate) - 1} 晚 · {trip.travelers} 人</p></div>
    <div className="safety-notice"><strong>安全调整</strong>{safety?.body.split('\n').map((line) => <span key={line}>✓ {line}</span>)}</div>
    <p className="route-summary">{trip.routeSummary}</p>
    <div className="summary-grid">
      <div className="chapter-list">{trip.chapters?.map((chapter) => <div key={chapter.title}><time>{chapter.range}</time><span><b>{chapter.title}</b><small>D{String(chapter.dayNumbers[0]).padStart(2, '0')}–D{String(chapter.dayNumbers.at(-1)).padStart(2, '0')}</small></span></div>)}</div>
      <div className="todo-list"><h3>出发前确认</h3>{trip.todos?.map((todo) => <label key={todo.id}>
        <input type="checkbox" checked={checked[todo.id] ?? false} onChange={(event) => toggle(todo.id, event.target.checked)} />
        <span><b>{todo.title}</b><small>{todo.detail}</small></span>
      </label>)}</div>
    </div>
  </section>
}
