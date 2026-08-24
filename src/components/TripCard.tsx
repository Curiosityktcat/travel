import { Link } from 'react-router-dom'
import type { TripIndexItem } from '../types/trip'
import { formatDateRange, formatMoney, tripDays } from '../lib/format'

const statusLabels = { planned: '计划中', traveling: '旅行中', completed: '已完成' }

export function TripCard({ trip }: { trip: TripIndexItem }) {
  return <article className="trip-card">
    <div className="trip-cover">{trip.cover ? <img src={trip.cover} alt="旅行封面" /> : <span>TRIP</span>}<b>{statusLabels[trip.status]}</b></div>
    <div className="trip-card-body">
      <p className="trip-country">{trip.countries.join(' · ')}</p>
      <h2>{trip.title}</h2>
      <p>{trip.summary}</p>
      <div className="trip-meta"><span>{formatDateRange(trip.startDate, trip.endDate)}</span><span>{tripDays(trip.startDate, trip.endDate)} 天</span><span>{trip.cities.join('、')}</span></div>
      <dl><div><dt>计划预算</dt><dd>{trip.plannedBudget === undefined ? '—' : formatMoney(trip.plannedBudget)}</dd></div><div><dt>实际消费</dt><dd>—</dd></div><div><dt>参考照片</dt><dd>{trip.photoCount ?? 0}</dd></div></dl>
      <div className="card-actions"><Link className="primary-button" to={`/trip/${trip.id}`}>查看攻略</Link><button type="button" title="第三阶段开放" disabled>复制为模板 · 第三阶段开放</button></div>
    </div>
  </article>
}
