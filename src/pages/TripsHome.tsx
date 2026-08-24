import { useMemo, useState } from 'react'
import { TripCard } from '../components/TripCard'
import { useTrips } from '../lib/loadTrip'
import { useAuth } from '../lib/auth'
import type { TripStatus } from '../types/trip'

export function TripsHome() {
  const { data: trips = [], loading } = useTrips()
  const { user, logout } = useAuth()
  const [year, setYear] = useState('all')
  const [country, setCountry] = useState('all')
  const [status, setStatus] = useState<'all' | TripStatus>('all')
  const [query, setQuery] = useState('')
  const years = [...new Set(trips.map((trip) => trip.startDate.slice(0, 4)))].sort().reverse()
  const countries = [...new Set(trips.flatMap((trip) => trip.countries))].sort()
  const visible = useMemo(() => trips.filter((trip) => {
    const text = [...trip.cities, ...(trip.searchTerms ?? [])].join(' ').toLowerCase()
    return (year === 'all' || trip.startDate.startsWith(year))
      && (country === 'all' || trip.countries.includes(country))
      && (status === 'all' || trip.status === status)
      && (!query.trim() || text.includes(query.trim().toLowerCase()))
  }), [country, query, status, trips, year])

  return <>
    <header className="home-hero"><div className="shell"><div className="account-bar"><span>{user?.displayName}</span><button type="button" onClick={() => void logout().then(() => { window.location.href = '/login' })}>退出登录</button></div>
      <p className="eyebrow">TRAVEL ARCHIVE</p><h1>旅行攻略与游记</h1><p>把每一次出发，整理成可复用的路线与记录。</p>
    </div></header>
    <main className="shell home-main">
      <div className="home-heading"><div><p>旅行列表</p><h2>{trips.length} 次旅行</h2></div><button type="button" disabled title="第三阶段开放">＋ 新建旅行 · 第三阶段开放</button></div>
      <div className="filters" aria-label="旅行筛选">
        <label>年份<select value={year} onChange={(event) => setYear(event.target.value)}><option value="all">全部年份</option>{years.map((item) => <option key={item}>{item}</option>)}</select></label>
        <label>国家<select value={country} onChange={(event) => setCountry(event.target.value)}><option value="all">全部国家</option>{countries.map((item) => <option key={item}>{item}</option>)}</select></label>
        <label>状态<select value={status} onChange={(event) => setStatus(event.target.value as 'all' | TripStatus)}><option value="all">全部状态</option><option value="planned">计划中</option><option value="traveling">旅行中</option><option value="completed">已完成</option></select></label>
        <label className="search-label">城市 / 景点<input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="输入城市或景点" /></label>
      </div>
      <div className="trip-list">{visible.map((trip) => <TripCard key={trip.id} trip={trip} />)}</div>
      {!loading && visible.length === 0 && <div className="empty-state"><h2>暂无旅行</h2><p>当前没有符合筛选条件、且你有权查看的旅行。</p></div>}
      {loading && <div className="empty-state"><p>正在加载旅行列表…</p></div>}
    </main>
  </>
}
