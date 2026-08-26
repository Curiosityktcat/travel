import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { BudgetTable } from '../components/BudgetTable'
import { DayCard } from '../components/DayCard'
import { OverviewMap } from '../components/OverviewMap'
import { PackingChecklist } from '../components/PackingChecklist'
import { TripSummary } from '../components/TripSummary'
import { DayEditor, ShiftDatesDialog } from '../components/TripEditors'
import { formatDateRange, formatKm, tripDays } from '../lib/format'
import { useTrip } from '../lib/loadTrip'
import { useAuth } from '../lib/auth'
import { useActual } from '../lib/loadActual'
import type { DayView } from '../types/trip'

const sourceNames: Record<string, string> = {
  tr: '土耳其官方旅游', blue: '蓝色清真寺', bosphorus: '博斯普鲁斯', dolma: '多尔玛巴赫切宫',
  egy: '埃及文物部门', thebes: '古底比斯', siwa: '锡瓦绿洲', gem: '大埃及博物馆',
}

export function TripDetail() {
  const { tripId = '' } = useParams()
  const { data, loading } = useTrip(tripId)
  const { user } = useAuth()
  const actual = useActual(tripId)
  const [view, setView] = useState<DayView>('plan')
  const [itineraryPublic, setItineraryPublic] = useState(false)
  const [editing, setEditing] = useState(false)
  const [shiftOpen, setShiftOpen] = useState(false)
  const [editingDay, setEditingDay] = useState<number>()
  const role = user?.memberships.find((item) => item.tripId === tripId)?.role
  const isOwner = role === 'owner'
  const canEdit = role === 'owner' || role === 'member'
  useEffect(() => {
    if (!isOwner) return
    void fetch(`/api/trips/${encodeURIComponent(tripId)}/visibility`).then(async (response) => {
      if (response.ok) setItineraryPublic((await response.json() as { itineraryPublic: boolean }).itineraryPublic)
    })
  }, [isOwner, tripId])
  if (loading) return <main className="shell missing-trip"><p>正在加载行程…</p></main>
  if (!data) return <main className="shell missing-trip"><h1>没有找到这次旅行</h1><Link to="/">返回旅行首页</Link></main>

  const { trip, days, places, routes, budget, packing, sources } = data
  const placeMap = new Map(places.map((place) => [place.key, place]))
  const routeMap = new Map(routes.map((route) => [route.key, route]))
  const intercityRoutes = routes.filter((route) => route.intercity)
  const actualDays = new Map(actual?.days.map((day) => [day.dayNumber, day]) ?? [])
  const rentalNotes = trip.notes?.filter((note) => note.title.startsWith('A｜') || note.title.startsWith('B｜')) ?? []

  return <>
    <header className="detail-hero"><div className="shell">
      <nav className="detail-nav"><Link to="/member-trips">← 成员旅行</Link><div>{isOwner && <Link to={`/trip/${tripId}/members`}>成员</Link>}{canEdit && <Link to={`/trip/${tripId}/bookings`}>订单</Link>}{canEdit && <Link to={`/trip/${tripId}/history`}>历史</Link>}<a href="#summary">总结</a><a href="#days">行程</a></div></nav>
      <div className="detail-title"><div><p className="eyebrow">{formatDateRange(trip.startDate, trip.endDate)} · {trip.travelers} 人</p><h1>{trip.title}</h1><p>{trip.summary}</p></div><aside><small>路线</small><strong>{trip.routeSummary}</strong></aside></div>
      <div className="hero-metrics"><div><small>旅行天数</small><b>{tripDays(trip.startDate, trip.endDate)} 天 / {tripDays(trip.startDate, trip.endDate) - 1} 晚</b></div><div><small>国家</small><b>{trip.countries.join(' · ')}</b></div><div><small>公路里程</small><b>约 {formatKm(trip.roadEstimateKm ?? intercityRoutes.reduce((sum, route) => sum + route.km, 0))}</b></div><div><small>旅行状态</small><b>计划中</b></div></div>
    </div></header>
    <main className="shell detail-main">
      {canEdit && <div className="edit-toolbar"><label><input type="checkbox" checked={editing} onChange={(event) => setEditing(event.target.checked)} /> 编辑行程</label>{editing && <button className="primary-button" type="button" onClick={() => setShiftOpen(true)}>整体平移</button>}</div>}
      {isOwner && <label className="visibility-switch"><input type="checkbox" checked={itineraryPublic} onChange={(event) => { const next = event.target.checked; if (next && !window.confirm('公开后任何人都能看到具体日期、航班和住宿。确定要公开完整行程吗？')) return; void fetch(`/api/trips/${encodeURIComponent(tripId)}/visibility`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ itineraryPublic: next }) }).then((response) => { if (response.ok) setItineraryPublic(next) }) }} /><span><b>把行程转为公开</b><small>公开后任何人都能看到具体日期、航班和住宿</small></span></label>}
      <TripSummary trip={trip} />
      <BudgetTable tripId={trip.id} travelers={trip.travelers} items={budget} />
      <section className="section" id="rental"><div className="section-heading"><div><span className="section-kicker">03</span><h2>租车方案</h2></div><p>租车预算 ¥8,000；油费、路桥和停车另计</p></div><div className="rental-grid">{rentalNotes.map((note, index) => <article key={note.title}><span>{index === 0 ? '推荐 · 两段租车' : '备选 · 单车到底'}</span><h3>{note.title}</h3><p>{note.body.replace(note.title, '').replace(index === 0 ? '推荐 · 两段租车' : '备选 · 单车到底', '').trim()}</p></article>)}</div></section>
      <OverviewMap trip={trip} routes={routes} />
      <section className="section" id="days"><div className="section-heading"><div><span className="section-kicker">05</span><h2>逐日行程</h2></div><p>点击日期展开；地图只在展开后初始化</p></div>
        <div className="view-switcher" aria-label="行程视图"><button type="button" className={view === 'plan' ? 'active' : ''} onClick={() => setView('plan')}>攻略</button><button type="button" className={view === 'actual' ? 'active' : ''} disabled={!actual} onClick={() => setView('actual')}>实际</button><button type="button" className={view === 'compare' ? 'active' : ''} disabled={!actual} onClick={() => setView('compare')}>对比</button></div>
        {!actual && <p className="actual-source-note">实际记录接口暂不可用，当前保持纯攻略模式。</p>}
        <div className="chapters">{trip.chapters?.map((chapter) => <section key={chapter.title}><header><h3>{chapter.title}</h3><span>{chapter.range}</span></header><div className="day-list">{chapter.dayNumbers.map((number) => {
          const day = days.find((item) => item.dayNumber === number)
          const actualDay = actualDays.get(number)
          return day ? <DayCard key={number} day={actualDay ? { ...day, ...actualDay } : day} places={placeMap} routes={routeMap} view={view} defaultOpen={number === 1} editable={editing} onEdit={() => setEditingDay(number)} onAdd={() => void addDay(number, day.city)} onDelete={() => void deleteDay(number, day.title)} /> : null
        })}</div></section>)}</div>
      </section>
      <section className="section" id="roads"><div className="section-heading"><div><span className="section-kicker">06</span><h2>长途公路表</h2></div><p>只统计 6 条城市间路线</p></div><div className="road-table table-wrap"><table><thead><tr><th>路线</th><th>公里数</th><th>纯导航</th><th>建议预留</th></tr></thead><tbody>{intercityRoutes.map((route) => <tr key={route.key}><td>{route.label}</td><td>{formatKm(route.km)}</td><td>{route.hours}h</td><td>{route.suggestedHours}h</td></tr>)}</tbody><tfoot><tr><td>城市间合计</td><td>{formatKm(intercityRoutes.reduce((sum, route) => sum + route.km, 0))}</td><td colSpan={2}>另留检查站、补给和休息时间</td></tr></tfoot></table></div></section>
      <PackingChecklist tripId={trip.id} packing={packing} />
      <section className="section sources-section" id="sources"><div className="section-heading"><div><span className="section-kicker">08</span><h2>资料与复核</h2></div><p>票价与规则在出发前复核</p></div><div className="sources-grid">{sources.map((source) => <a key={source.key} href={source.url} target="_blank" rel="noreferrer"><b>{sourceNames[source.key] ?? source.key}</b><span>打开官方 / 参考资料 ↗</span></a>)}</div></section>
    </main>
    {shiftOpen && <ShiftDatesDialog tripId={tripId} onClose={() => setShiftOpen(false)} />}
    {editingDay != null && <DayEditor tripId={tripId} day={days.find((item) => item.dayNumber === editingDay)!} places={places} onClose={() => setEditingDay(undefined)} />}
    <footer><div className="shell"><b>规划版 · 数据来自原始旅行方案</b><p>金额为预算，不是报价；航班、签证、道路通行与租车条款均需在付款前书面确认。</p></div></footer>
  </>

  async function addDay(afterDayNumber: number, defaultCity: string) {
    const city = window.prompt('新增一天所在城市', defaultCity)
    if (!city) return
    const title = window.prompt('新增一天的标题')
    if (!title) return
    const response = await fetch(`/api/trips/${encodeURIComponent(tripId)}/days`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ afterDayNumber, city, title }) })
    if (!response.ok) { window.alert((await response.json() as { error?: string }).error ?? '新增失败'); return }
    const result = await response.json() as { conflicts?: Array<{ message: string }> }
    if (result.conflicts?.length) window.alert(`新增成功，但请复核订单：\n${result.conflicts.map((item) => item.message).join('\n')}`)
    window.location.reload()
  }

  async function deleteDay(dayNumber: number, title: string) {
    if (!window.confirm(`确定删除第 ${dayNumber} 天“${title}”吗？后续日期会提前一天。`)) return
    const response = await fetch(`/api/trips/${encodeURIComponent(tripId)}/days/${dayNumber}`, { method: 'DELETE' })
    if (!response.ok) { window.alert((await response.json() as { error?: string }).error ?? '删除失败'); return }
    const result = await response.json() as { conflicts?: Array<{ message: string }> }
    if (result.conflicts?.length) window.alert(`删除成功，但请复核订单：\n${result.conflicts.map((item) => item.message).join('\n')}`)
    window.location.reload()
  }
}
