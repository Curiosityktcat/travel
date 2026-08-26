import { useState } from 'react'
import type { Day, Place, TimeSlot } from '../types/trip'

interface Conflict {
  bookingId: string
  type: string
  name: string
  bookedDate: string
  nowMatchesDay: number | null
  message: string
}

interface ShiftPreview {
  shifted: number
  newStart: string
  newEnd: string
  conflicts: Conflict[]
  weekdayChanged: boolean
}

async function apiJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init)
  const payload = await response.json() as T & { error?: string }
  if (!response.ok) throw new Error(payload.error || '请求失败')
  return payload
}

export function ShiftDatesDialog({ tripId, onClose }: { tripId: string; onClose: () => void }) {
  const [mode, setMode] = useState<'days' | 'date'>('days')
  const [days, setDays] = useState('7')
  const [newStartDate, setNewStartDate] = useState('')
  const [preview, setPreview] = useState<ShiftPreview>()
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const body = mode === 'days' ? { days: Number(days) } : { newStartDate }

  async function previewShift() {
    setBusy(true); setMessage('')
    try {
      setPreview(await apiJson<ShiftPreview>(`/api/trips/${encodeURIComponent(tripId)}/shift-dates?dryRun=1`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      }))
    } catch (error) { setMessage(error instanceof Error ? error.message : '预览失败') }
    finally { setBusy(false) }
  }

  async function confirmShift() {
    setBusy(true); setMessage('')
    try {
      await apiJson(`/api/trips/${encodeURIComponent(tripId)}/shift-dates`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      })
      window.location.reload()
    } catch (error) { setMessage(error instanceof Error ? error.message : '平移失败') }
    finally { setBusy(false) }
  }

  return <div className="editor-backdrop" role="presentation"><section className="editor-dialog" role="dialog" aria-modal="true" aria-label="整体平移">
    <header><h2>整体平移行程</h2><button type="button" onClick={onClose}>关闭</button></header>
    <div className="editor-mode"><label><input type="radio" checked={mode === 'days'} onChange={() => { setMode('days'); setPreview(undefined) }} /> 相对天数</label><label><input type="radio" checked={mode === 'date'} onChange={() => { setMode('date'); setPreview(undefined) }} /> 新出发日</label></div>
    {mode === 'days' ? <label>平移天数<input type="number" value={days} onChange={(event) => { setDays(event.target.value); setPreview(undefined) }} /></label> : <label>新出发日<input type="date" value={newStartDate} onChange={(event) => { setNewStartDate(event.target.value); setPreview(undefined) }} /></label>}
    {!preview && <button className="primary-button" type="button" disabled={busy} onClick={() => void previewShift()}>{busy ? '计算中…' : '预览影响'}</button>}
    {preview && <div className="shift-preview"><p><b>新日期：</b>{preview.newStart} 至 {preview.newEnd}（{preview.shifted} 天）</p>
      {preview.weekdayChanged && <p className="warning-text">星期已变化，周末闭馆的景点请复核。</p>}
      <h3>订单冲突</h3>{preview.conflicts.length ? <ul>{preview.conflicts.map((item) => <li key={`${item.bookingId}-${item.bookedDate}`}><b>{item.name}</b>：{item.message}</li>)}</ul> : <p>没有订单日期冲突。</p>}
      <button className="primary-button" type="button" disabled={busy} onClick={() => void confirmShift()}>{busy ? '保存中…' : '确认平移'}</button>
    </div>}
    {message && <p className="form-error">{message}</p>}
  </section></div>
}

export function DayEditor({ tripId, day, places, onClose }: { tripId: string; day: Day; places: Place[]; onClose: () => void }) {
  const [form, setForm] = useState({ city: day.city, title: day.title, summary: day.summary, badge: day.badge ?? '', tip: day.tip ?? '', accommodation: typeof day.accommodation === 'string' ? day.accommodation : JSON.stringify(day.accommodation ?? '', null, 2), transport: typeof day.transport === 'string' ? day.transport : JSON.stringify(day.transport ?? '', null, 2) })
  const [timeline, setTimeline] = useState<TimeSlot[]>(day.plannedTimeline.map((item) => ({ ...item })))
  const [selectedPlaces, setSelectedPlaces] = useState(day.places)
  const [dragged, setDragged] = useState<number>()
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)

  function updateSlot(index: number, patch: Partial<TimeSlot>) { setTimeline((items) => items.map((item, position) => position === index ? { ...item, ...patch } : item)) }
  function dropAt(index: number) {
    if (dragged == null || dragged === index) return
    setTimeline((items) => { const next = [...items]; const [item] = next.splice(dragged, 1); next.splice(index, 0, item); return next })
    setDragged(undefined)
  }
  async function save() {
    setBusy(true); setMessage('')
    try {
      await apiJson(`/api/trips/${encodeURIComponent(tripId)}/days/${day.dayNumber}`, {
        method: 'PATCH', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...form, plannedTimeline: timeline.map(({ time, text }) => ({ time, text })), places: selectedPlaces }),
      })
      window.location.reload()
    } catch (error) { setMessage(error instanceof Error ? error.message : '保存失败') }
    finally { setBusy(false) }
  }
  return <div className="editor-backdrop"><section className="editor-dialog day-editor" role="dialog" aria-modal="true"><header><h2>编辑第 {day.dayNumber} 天</h2><button type="button" onClick={onClose}>关闭</button></header>
    {(['city', 'title', 'summary', 'badge', 'tip', 'accommodation', 'transport'] as const).map((key) => <label key={key}>{({ city: '城市', title: '标题', summary: '摘要', badge: '标签', tip: '提示', accommodation: '住宿', transport: '交通' })[key]}<textarea value={form[key]} onChange={(event) => setForm({ ...form, [key]: event.target.value })} /></label>)}
    <h3>时间卡（拖动左侧手柄排序）</h3><div className="timeline-editor">{timeline.map((slot, index) => <div key={`${index}-${slot.order}`} draggable onDragStart={() => setDragged(index)} onDragOver={(event) => event.preventDefault()} onDrop={() => dropAt(index)}><span title="拖动排序">☰</span><input aria-label="时刻" value={slot.time} onChange={(event) => updateSlot(index, { time: event.target.value })} /><textarea aria-label="内容" value={slot.text} onChange={(event) => updateSlot(index, { text: event.target.value })} /><button type="button" onClick={() => setTimeline((items) => items.filter((_, position) => position !== index))}>删除</button></div>)}</div>
    <button type="button" onClick={() => setTimeline((items) => [...items, { order: items.length + 1, time: '', text: '' }])}>加时间卡</button>
    <h3>景点</h3><div className="place-picker">{places.map((place) => <label key={place.key}><input type="checkbox" checked={selectedPlaces.includes(place.key)} onChange={(event) => setSelectedPlaces((items) => event.target.checked ? [...items, place.key] : items.filter((key) => key !== place.key))} /> {place.name}</label>)}</div>
    {message && <p className="form-error">{message}</p>}<button className="primary-button" type="button" disabled={busy} onClick={() => void save()}>{busy ? '保存中…' : '保存这一天'}</button>
  </section></div>
}
