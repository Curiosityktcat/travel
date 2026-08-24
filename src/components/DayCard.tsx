import { useState } from 'react'
import type { Day, DayView, Place, Route } from '../types/trip'
import { PlaceCard } from './PlaceCard'
import { RouteMap } from './RouteMap'
import { TimeCard } from './TimeCard'

interface Props {
  day: Day
  places: Map<string, Place>
  routes: Map<string, Route>
  view?: DayView
  defaultOpen?: boolean
}

export function DayCard({ day, places, routes, view = 'plan', defaultOpen = false }: Props) {
  const [open, setOpen] = useState(defaultOpen)
  const route = day.plannedRoute ? routes.get(day.plannedRoute) : undefined

  return <details className="day-card" open={open} onToggle={(event) => setOpen(event.currentTarget.open)}>
    <summary>
      <span className="day-number">D{String(day.dayNumber).padStart(2, '0')}<small>{day.date.slice(5).replace('-', '/')} {day.weekday}</small></span>
      <span><h3>{day.title}</h3><p>{day.summary}</p></span>
      {day.badge && <span className="badge">{day.badge}</span>}
    </summary>
    {open && <div className="day-body">
      {view !== 'plan' ? <div className="view-placeholder">旅行开始后可填写</div> : <>
        <div className="time-grid">{day.plannedTimeline.map((slot) => <TimeCard key={slot.order} slot={slot} />)}</div>
        {day.tip && <div className={day.plannedRoute === 'cairo_siwa' ? 'day-tip alert' : 'day-tip'}>{day.tip}</div>}
        {route && <RouteMap route={route} />}
        {day.places.length > 0 && <div className="place-grid">{day.places.map((key) => {
          const place = places.get(key)
          return place ? <PlaceCard key={key} place={place} /> : null
        })}</div>}
      </>}
    </div>}
  </details>
}
