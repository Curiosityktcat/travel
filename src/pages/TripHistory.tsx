import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'

interface EditItem { id: string; editor: string; summary: string; action: string; createdAt: string; gitCommit?: string }

export function TripHistory() {
  const { tripId = '' } = useParams()
  const [items, setItems] = useState<EditItem[]>([])
  const [missing, setMissing] = useState(false)
  useEffect(() => {
    void fetch(`/api/trips/${encodeURIComponent(tripId)}/edits?pageSize=100`).then(async (response) => {
      if (!response.ok) { setMissing(true); return }
      setItems((await response.json() as { items: EditItem[] }).items)
    })
  }, [tripId])
  return <main className="shell member-page"><nav><Link to={`/trip/${tripId}`}>← 返回行程</Link><Link to={`/trip/${tripId}/bookings`}>订单</Link></nav><h1>改动历史</h1>{missing ? <p>无法读取改动历史。</p> : <ol className="edit-history">{items.map((item) => <li key={item.id}><time>{new Date(item.createdAt).toLocaleString('zh-CN')}</time><div><b>{item.summary}</b><p>{item.editor} · {item.action}{item.gitCommit ? ` · ${item.gitCommit.slice(0, 8)}` : ' · 未生成 git 提交'}</p></div></li>)}</ol>}</main>
}
