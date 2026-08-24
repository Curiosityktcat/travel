import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

interface PendingPost { id: string; title: string; kind: string; author_name: string; created_at: string }

export function Moderation() {
  const [items, setItems] = useState<PendingPost[]>([])
  const load = () => fetch('/api/moderation/posts').then((response) => response.json() as Promise<{ items: PendingPost[] }>).then((result) => setItems(result.items))
  useEffect(() => { void load().catch(() => undefined) }, [])
  const decide = (id: string, decision: 'approve' | 'reject') => { const reason = decision === 'reject' ? window.prompt('填写驳回理由')?.trim() : ''; if (decision === 'reject' && !reason) return; void fetch(`/api/moderation/posts/${id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ decision, reason }) }).then(load) }
  return <main className="shell moderation-page"><Link to="/">← 返回首页</Link><h1>帖子审核</h1>{items.length ? items.map((item) => <article key={item.id}><div><b>{item.title}</b><small>{item.author_name} · {item.kind}</small></div><button type="button" onClick={() => decide(item.id, 'approve')}>通过</button><button type="button" onClick={() => decide(item.id, 'reject')}>驳回</button></article>) : <p>没有待审帖子。</p>}</main>
}
