import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'

interface GuideItem {
  id: string
  title: string
  cover?: string
  countries: string[]
  cities: string[]
  year: string
  summary: string
  plannedBudget?: number
  photoCount?: number
  searchTerms?: string[]
}

interface PublishedItem { id: string; title: string; authorName?: string; publishedAt?: string }

export function PublicHome() {
  const [guides, setGuides] = useState<GuideItem[]>([])
  const [posts, setPosts] = useState<PublishedItem[]>([])
  const [journals, setJournals] = useState<PublishedItem[]>([])
  const [year, setYear] = useState('all')
  const [country, setCountry] = useState('all')
  useEffect(() => {
    void Promise.all([
      fetch('/api/public/trips').then((response) => response.json() as Promise<{ items: GuideItem[] }>),
      fetch('/api/public/posts').then((response) => response.json() as Promise<{ items: PublishedItem[] }>),
      fetch('/api/public/journals').then((response) => response.json() as Promise<{ items: PublishedItem[] }>),
    ]).then(([guideData, postData, journalData]) => {
      setGuides(guideData.items); setPosts(postData.items); setJournals(journalData.items)
    }).catch(() => undefined)
  }, [])
  const years = [...new Set(guides.map((item) => item.year))].sort().reverse()
  const countries = [...new Set(guides.flatMap((item) => item.countries))].sort()
  const visible = useMemo(() => guides.filter((item) =>
    (year === 'all' || item.year === year) && (country === 'all' || item.countries.includes(country)),
  ), [country, guides, year])

  return <>
    <header className="home-hero"><div className="shell"><nav className="public-nav"><b>TRAVEL ARCHIVE</b><div><Link to="/login">成员登录</Link><Link to="/register">注册</Link></div></nav><p className="eyebrow">PUBLIC TRAVEL GUIDES</p><h1>旅行攻略与游记</h1><p>攻略公开分享，具体日期、航班和住宿只在成员行程中出现。</p></div></header>
    <main className="shell home-main">
      <div className="home-heading"><div><p>公开攻略</p><h2>{visible.length} 次旅行</h2></div></div>
      <div className="filters" aria-label="攻略筛选">
        <label>年份<select value={year} onChange={(event) => setYear(event.target.value)}><option value="all">全部年份</option>{years.map((item) => <option key={item}>{item}</option>)}</select></label>
        <label>国家<select value={country} onChange={(event) => setCountry(event.target.value)}><option value="all">全部国家</option>{countries.map((item) => <option key={item}>{item}</option>)}</select></label>
      </div>
      <div className="public-guide-grid">{visible.map((guide) => <article className="public-guide-card" key={guide.id}>{guide.cover && <img src={guide.cover} alt="旅行封面" />}<div><p className="trip-country">{guide.countries.join(' · ')} · {guide.year}</p><h2>{guide.title}</h2><p>{guide.summary}</p><p className="public-city-list">{guide.cities.join('、')}</p><Link className="primary-button" to={`/guide/${guide.id}`}>查看公开攻略</Link></div></article>)}</div>
      <section className="section public-feed"><h2>公开游记</h2>{journals.length ? journals.map((item) => <Link key={item.id} to={`/journal/${item.id}`}>{item.title || '未命名游记'}</Link>) : <p>暂无公开游记。</p>}</section>
      <section className="section public-feed"><h2>用户帖子</h2>{posts.length ? posts.map((item) => <Link key={item.id} to={`/post/${item.id}`}>{item.title}<small>{item.authorName}</small></Link>) : <p>暂无已发布帖子。</p>}</section>
    </main>
  </>
}
