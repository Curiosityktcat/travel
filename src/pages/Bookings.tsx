import { useEffect, useState } from 'react'
import type { DragEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useAuth } from '../lib/auth'

interface Draft {
  draftId: string
  kind: string
  fields: Record<string, unknown>
  confidence: Record<string, number>
  ocrText: string
  warnings: string[]
}

interface Booking {
  id: string
  kind: string
  title: string
  startDate?: string
  endDate?: string
  fields: Record<string, unknown>
  mediaUrl?: string
}

export function Bookings() {
  const { tripId = '' } = useParams()
  const { user } = useAuth()
  const role = user?.memberships.find((item) => item.tripId === tripId)?.role
  const canEdit = role === 'owner' || role === 'member'
  const [items, setItems] = useState<Booking[]>([])
  const [draft, setDraft] = useState<Draft>()
  const [fields, setFields] = useState<Record<string, unknown>>({})
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')

  useEffect(() => { void loadBookings() }, [tripId])
  async function loadBookings() {
    const response = await fetch(`/api/trips/${encodeURIComponent(tripId)}/bookings`)
    if (response.ok) setItems((await response.json() as { items: Booking[] }).items)
  }
  async function parse(file?: File) {
    if (!file) return
    setBusy(true); setMessage(''); setDraft(undefined)
    const body = new FormData(); body.append('file', file)
    try {
      const response = await fetch(`/api/trips/${encodeURIComponent(tripId)}/bookings/parse`, { method: 'POST', body })
      const payload = await response.json() as Draft & { error?: string }
      if (!response.ok) throw new Error(payload.error || '识别失败')
      setDraft(payload); setFields(payload.fields)
    } catch (error) { setMessage(error instanceof Error ? error.message : '识别失败') }
    finally { setBusy(false) }
  }
  function dropped(event: DragEvent<HTMLDivElement>) { event.preventDefault(); void parse(event.dataTransfer.files[0]) }
  async function confirm() {
    if (!draft) return
    setBusy(true); setMessage('')
    try {
      const response = await fetch(`/api/trips/${encodeURIComponent(tripId)}/bookings`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ draftId: draft.draftId, kind: draft.kind, fields }) })
      const payload = await response.json() as { error?: string; warnings?: string[] }
      if (!response.ok) throw new Error(payload.error || '保存失败')
      setMessage(payload.warnings?.join('；') || '订单已保存并挂到对应行程日。')
      setDraft(undefined); await loadBookings()
    } catch (error) { setMessage(error instanceof Error ? error.message : '保存失败') }
    finally { setBusy(false) }
  }
  async function remove(id: string) {
    if (!window.confirm('确定删除这条订单及其行程摘要吗？原图仍保留。')) return
    const response = await fetch(`/api/trips/${encodeURIComponent(tripId)}/bookings/${id}`, { method: 'DELETE' })
    if (response.ok) await loadBookings()
  }
  return <main className="shell member-page"><nav><Link to={`/trip/${tripId}`}>← 返回行程</Link>{canEdit && <Link to={`/trip/${tripId}/history`}>改动历史</Link>}</nav><h1>订单录入</h1>
    {canEdit && <div className="booking-drop" onDragOver={(event) => event.preventDefault()} onDrop={dropped}><b>{busy ? '正在识别…' : '拖入订单截图或 PDF'}</b><p>支持 JPG、PNG、WebP、PDF，最大 10MB</p><label className="primary-button">选择文件<input hidden type="file" accept=".jpg,.jpeg,.png,.webp,.pdf" onChange={(event) => void parse(event.target.files?.[0])} /></label></div>}
    {message && <p className="form-message">{message}</p>}
    {draft && <section className="booking-draft"><h2>识别草稿 · {draft.kind}</h2>{draft.warnings.map((warning) => <p className="warning-text" key={warning}>{warning}</p>)}<div className="booking-fields">{Object.entries(fields).map(([key, value]) => <label className={(draft.confidence[key] ?? 0) < 0.7 ? 'low-confidence' : ''} key={key}><span>{key} <small>置信度 {Math.round((draft.confidence[key] ?? 0) * 100)}%</small></span><input value={Array.isArray(value) ? value.join(', ') : String(value ?? '')} onChange={(event) => setFields({ ...fields, [key]: event.target.value || null })} /></label>)}</div><details><summary>查看已打码 OCR 文本</summary><pre>{draft.ocrText}</pre></details><button className="primary-button" disabled={busy} type="button" onClick={() => void confirm()}>确认录入行程</button></section>}
    <section><h2>已录订单</h2><div className="booking-list">{items.map((item) => <article key={item.id}><div><b>{item.title}</b><p>{item.kind} · {item.startDate || '日期未识别'}{item.endDate ? ` 至 ${item.endDate}` : ''}</p></div>{item.mediaUrl && <a href={item.mediaUrl} target="_blank" rel="noreferrer">查看原件</a>}{canEdit && <button className="danger-button" type="button" onClick={() => void remove(item.id)}>删除</button>}</article>)}</div></section>
  </main>
}
