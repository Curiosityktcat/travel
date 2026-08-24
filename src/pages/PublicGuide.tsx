import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { BudgetTable } from '../components/BudgetTable'
import { OverviewMap } from '../components/OverviewMap'
import { PackingChecklist } from '../components/PackingChecklist'
import { PlaceCard } from '../components/PlaceCard'
import { RouteMap } from '../components/RouteMap'
import { CommentSection } from '../components/CommentSection'
import type { BudgetItem, PackingData, Place, Route, SourceLink, Trip } from '../types/trip'

interface PublicTrip extends Pick<Trip, 'id' | 'title' | 'countries' | 'cities' | 'travelers' | 'status' | 'summary' | 'routeSummary' | 'roadEstimateKm' | 'overviewStops'> {}
interface PublicPlace extends Place { city: string }
interface PublicGuideData { trip: PublicTrip; places: PublicPlace[]; routes: Route[]; budget: BudgetItem[]; packing: PackingData; sources: SourceLink[]; safetyTips: string[] }

export function PublicGuide() {
  const { tripId = '' } = useParams()
  const [data, setData] = useState<PublicGuideData>()
  const [missing, setMissing] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    void fetch(`/api/public/guide/${encodeURIComponent(tripId)}`, { signal: controller.signal }).then(async (response) => {
      if (!response.ok) { setMissing(true); return }
      setData(await response.json() as PublicGuideData)
    }).catch(() => { if (!controller.signal.aborted) setMissing(true) })
    return () => controller.abort()
  }, [tripId])
  const cities = useMemo(() => data ? [...new Set(data.places.map((place) => place.city))] : [], [data])
  if (missing) return <main className="shell missing-trip"><h1>没有找到这篇公开攻略</h1><Link to="/">返回首页</Link></main>
  if (!data) return <main className="shell missing-trip"><p>正在加载公开攻略…</p></main>
  const { trip, places, routes, budget, packing, sources, safetyTips } = data
  return <>
    <header className="detail-hero"><div className="shell"><nav className="detail-nav"><Link to="/">← 公开首页</Link><div><a href="#places">景点</a><a href="#routes">路线</a><a href="#budget">预算</a><a href="#packing">物资</a><Link to="/login">成员登录</Link></div></nav><div className="detail-title"><div><p className="eyebrow">{trip.countries.join(' · ')} · 公开攻略</p><h1>{trip.title}</h1><p>{trip.summary}</p></div><aside><small>整体路线</small><strong>{trip.routeSummary}</strong></aside></div></div></header>
    <main className="shell detail-main">
      <OverviewMap trip={trip} routes={routes} />
      <section className="section" id="places"><div className="section-heading"><div><span className="section-kicker">02</span><h2>按城市看景点</h2></div><p>只提供城市维度和建议顺序，不关联具体日期。</p></div>{cities.map((city) => <section className="city-guide" key={city}><h3>{city} · {places.filter((place) => place.city === city).length} 个景点</h3><div className="place-grid">{places.filter((place) => place.city === city).map((place) => <PlaceCard key={place.key} place={place} />)}</div></section>)}</section>
      <section className="section" id="routes"><div className="section-heading"><div><span className="section-kicker">03</span><h2>路线建议</h2></div><p>只给起终点、距离和建议预留时间，不对应某一天。</p></div>{routes.map((route) => <RouteMap key={route.key} route={route} />)}</section>
      <BudgetTable tripId={`public-${trip.id}`} travelers={trip.travelers} items={budget} />
      <PackingChecklist tripId={`public-${trip.id}`} packing={packing} />
      <section className="section"><div className="section-heading"><div><span className="section-kicker">06</span><h2>避坑与安全</h2></div></div><div className="safety-notice">{safetyTips.map((tip) => <span key={tip}>✓ {tip}</span>)}</div></section>
      <section className="section sources-section"><div className="section-heading"><div><span className="section-kicker">07</span><h2>资料来源</h2></div></div><div className="sources-grid">{sources.map((source) => <a key={source.key} href={source.url} target="_blank" rel="noreferrer">参考资料 ↗</a>)}</div></section>
      <aside className="member-itinerary-note"><b>这次旅行的完整行程仅成员可见</b><p>具体日期、航班、住宿和逐时时间卡不会出现在公开攻略中。</p><Link className="primary-button" to={`/login?next=${encodeURIComponent(`/trip/${trip.id}`)}`}>成员登录查看行程</Link></aside>
      <CommentSection targetType="guide" targetId={trip.id} />
    </main>
  </>
}
