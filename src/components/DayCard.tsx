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
  editable?: boolean
  onEdit?: () => void
  onAdd?: () => void
  onDelete?: () => void
}

export function DayCard({ day, places, routes, view = 'plan', defaultOpen = false, editable = false, onEdit, onAdd, onDelete }: Props) {
  const [open, setOpen] = useState(defaultOpen)
  const route = day.plannedRoute ? routes.get(day.plannedRoute) : undefined

  return <details className="day-card" open={open} onToggle={(event) => setOpen(event.currentTarget.open)}>
    {editable && <div className="day-edit-actions"><button type="button" onClick={onEdit}>编辑</button><button type="button" onClick={onAdd}>加一天</button><button className="danger-button" type="button" onClick={onDelete}>删这天</button></div>}
    <summary>
      <span className="day-number">D{String(day.dayNumber).padStart(2, '0')}<small>{day.date.slice(5).replace('-', '/')} {day.weekday}</small></span>
      <span><h3>{day.title}</h3><p>{day.summary}</p></span>
      {day.badge && <span className="badge">{day.badge}</span>}
    </summary>
    {open && <div className="day-body">
      {view === 'plan' && <>
        <div className="time-grid">{day.plannedTimeline.map((slot) => <TimeCard key={slot.order} slot={slot} />)}</div>
        {day.tip && <div className={day.plannedRoute === 'cairo_siwa' ? 'day-tip alert' : 'day-tip'}>{day.tip}</div>}
        {route && <RouteMap route={route} />}
        {day.accommodation && <div className="booking-summary"><b>住宿</b><p>{formatPlanDetail(day.accommodation)}</p></div>}
        {day.transport && <div className="booking-summary"><b>交通</b><p>{formatPlanDetail(day.transport)}</p></div>}
        {day.places.length > 0 && <div className="place-grid">{day.places.map((key) => {
          const place = places.get(key)
          return place ? <PlaceCard key={key} place={place} /> : null
        })}</div>}
      </>}
      {view === 'actual' && <ActualDay day={day} />}
      {view === 'compare' && <div className="compare-grid"><section className="compare-column"><h4>攻略</h4><div className="time-grid">{day.plannedTimeline.map((slot) => <TimeCard key={slot.order} slot={slot} />)}</div></section><section className="compare-column"><h4>实际</h4><ActualDay day={day} /></section></div>}
    </div>}
  </details>
}

function formatPlanDetail(value: unknown): string {
  if (typeof value === 'string') return value
  if (value && typeof value === 'object') {
    const item = value as Record<string, unknown>
    return String(item.title ?? item.name ?? JSON.stringify(item))
  }
  return ''
}

function ActualDay({ day }: { day: Day }) {
  const expenses = day.actualExpenses ?? []
  const hasContent = Boolean(day.actualTimeline?.length || expenses.length || day.journal || day.photos?.length || day.videos?.length)
  if (!hasContent) return <div className="view-placeholder">还没有已确认的实际记录</div>
  return <>
    {day.actualTimeline?.length ? <div className="time-grid">{day.actualTimeline.map((slot) => <TimeCard key={slot.order} slot={slot} />)}</div> : null}
    {expenses.length ? <div className="actual-expenses"><b>实际开销</b><ul>{expenses.map((expense, index) => <li key={index}>{formatExpense(expense)}</li>)}</ul></div> : null}
    {day.journal && <div className="actual-journal"><b>当天游记</b><p>{day.journal}</p></div>}
  </>
}

function formatExpense(expense: unknown): string {
  if (!expense || typeof expense !== 'object') return '未命名开销'
  const item = expense as Record<string, unknown>
  const title = String(item.title ?? '未命名开销')
  const original = item.original_amount != null ? `${item.original_amount} ${String(item.original_currency ?? '')}` : ''
  const cny = item.amount_cny != null ? `¥${item.amount_cny}` : ''
  return [title, original, cny].filter(Boolean).join(' · ')
}
