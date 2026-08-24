import { useCallback, useEffect, useRef, useState } from 'react'
import { listQueuedCaptures, putQueuedCapture, type QueueKind, type QueuedCapture } from '../lib/offlineQueue'
import { syncQueue } from '../lib/syncQueue'

const TRIP_ID = '2026-egypt'

interface InboxItem {
  id: string
  kind: string
  occurredAt: string
  text?: string
  status: 'draft' | 'confirmed'
  media: Array<{ filename: string }>
}

function locate(): Promise<Pick<QueuedCapture, 'latitude' | 'longitude'>> {
  return new Promise((resolve) => {
    if (!navigator.geolocation) return resolve({})
    navigator.geolocation.getCurrentPosition(
      (position) => resolve({ latitude: position.coords.latitude, longitude: position.coords.longitude }),
      () => resolve({}),
      { enableHighAccuracy: false, timeout: 3000, maximumAge: 60_000 },
    )
  })
}

export function MobileCapture() {
  const [sheetOpen, setSheetOpen] = useState(false)
  const [mode, setMode] = useState<QueueKind>()
  const [recording, setRecording] = useState(false)
  const [pending, setPending] = useState(0)
  const [syncing, setSyncing] = useState(false)
  const [message, setMessage] = useState('随手记下，联网后会自动同步')
  const [inbox, setInbox] = useState<InboxItem[]>([])
  const [text, setText] = useState('')
  const [sensitive, setSensitive] = useState(false)
  const [expense, setExpense] = useState({ title: '', amount: '', currency: 'EGP', rate: '0.132' })
  const recorder = useRef<MediaRecorder | null>(null)
  const stream = useRef<MediaStream | null>(null)
  const chunks = useRef<Blob[]>([])
  const photoInput = useRef<HTMLInputElement>(null)

  const refreshPending = useCallback(async () => setPending((await listQueuedCaptures()).length), [])
  const loadInbox = useCallback(async () => {
    try {
      const response = await fetch(`/api/trips/${TRIP_ID}/inbox`)
      if (response.ok) setInbox((await response.json() as { items: InboxItem[] }).items)
    } catch {
      // 离线时保留上一次列表，收件箱不应阻碍继续采集。
    }
  }, [])

  const runSync = useCallback(async () => {
    if (syncing) return
    setSyncing(true)
    const result = await syncQueue()
    setPending(result.pending)
    setMessage(result.failed ? `${result.failed} 条同步失败，可手动重试` : result.pending ? `待同步 ${result.pending} 条` : '已全部同步')
    setSyncing(false)
    if (!result.pending) await loadInbox()
  }, [loadInbox, syncing])

  useEffect(() => { void refreshPending(); void loadInbox() }, [loadInbox, refreshPending])
  useEffect(() => {
    const online = () => void runSync()
    window.addEventListener('online', online)
    const timer = window.setInterval(() => void runSync(), 30_000)
    return () => { window.removeEventListener('online', online); window.clearInterval(timer) }
  }, [runSync])

  const enqueue = useCallback(async (item: Omit<QueuedCapture, 'clientId' | 'tripId' | 'occurredAt' | 'attempts'>) => {
    const position = await locate()
    await putQueuedCapture({ ...item, ...position, clientId: crypto.randomUUID(), tripId: TRIP_ID, occurredAt: new Date().toISOString(), attempts: 0 })
    await refreshPending()
    setMessage(navigator.onLine ? '已保存，正在同步' : '已离线保存')
    setMode(undefined)
    setSheetOpen(false)
    if (navigator.onLine) void runSync()
  }, [refreshPending, runSync])

  const startRecording = async () => {
    try {
      const mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const mediaRecorder = new MediaRecorder(mediaStream)
      chunks.current = []
      stream.current = mediaStream
      recorder.current = mediaRecorder
      mediaRecorder.ondataavailable = (event) => { if (event.data.size) chunks.current.push(event.data) }
      mediaRecorder.onstop = () => {
        const mimeType = mediaRecorder.mimeType || 'audio/webm'
        const blob = new Blob(chunks.current, { type: mimeType })
        stream.current?.getTracks().forEach((track) => track.stop())
        setRecording(false)
        void enqueue({ kind: 'voice', blob, filename: `voice-${Date.now()}.webm`, mimeType })
      }
      mediaRecorder.start(1000)
      setMode('voice')
      setRecording(true)
      setSheetOpen(false)
      setMessage('正在录音，原始录音会完整保留')
    } catch {
      setMessage('无法使用麦克风，请检查浏览器权限')
    }
  }

  const chooseMode = (next: QueueKind) => {
    if (next === 'voice') void startRecording()
    else if (next === 'photo') photoInput.current?.click()
    else { setMode(next); setSheetOpen(false) }
  }

  return <main className="mobile-page">
    <header className="mobile-header"><div><small>2026 埃及 · 旅行收件箱</small><h1>路上记录</h1></div><button type="button" onClick={() => void runSync()} disabled={syncing}>{syncing ? '同步中' : `待同步 ${pending}`}</button></header>
    <p className="mobile-message">{message}</p>

    {recording && <section className="recording-card"><span className="recording-dot" /><div><b>录音中</b><small>停止后先存手机，再分片上传</small></div><button type="button" onClick={() => recorder.current?.state === 'recording' && recorder.current.stop()}>停止并保存</button></section>}

    {mode === 'text' && <form className="mobile-form" onSubmit={(event) => { event.preventDefault(); if (text.trim()) void enqueue({ kind: 'text', text: text.trim() }).then(() => setText('')) }}><h2>写文字</h2><textarea autoFocus value={text} onChange={(event) => setText(event.target.value)} placeholder="今天发生了什么？" /><div><button type="button" onClick={() => setMode(undefined)}>取消</button><button className="mobile-primary" type="submit">保存</button></div></form>}

    {mode === 'expense' && <form className="mobile-form" onSubmit={(event) => {
      event.preventDefault()
      const amount = Number(expense.amount); const rate = Number(expense.rate)
      if (amount > 0 && rate > 0) void enqueue({ kind: 'expense', text: expense.title, expense: { title: expense.title || '未命名开销', originalAmount: amount, originalCurrency: expense.currency.toUpperCase(), exchangeRate: rate, splitMethod: 'equal' } }).then(() => setExpense({ ...expense, title: '', amount: '' }))
    }}><h2>记一笔开销</h2><label>用途<input autoFocus value={expense.title} onChange={(event) => setExpense({ ...expense, title: event.target.value })} placeholder="晚饭" /></label><label>原币金额<input required inputMode="decimal" value={expense.amount} onChange={(event) => setExpense({ ...expense, amount: event.target.value })} /></label><div className="expense-row"><label>币种<input required value={expense.currency} onChange={(event) => setExpense({ ...expense, currency: event.target.value })} /></label><label>兑人民币汇率<input required inputMode="decimal" value={expense.rate} onChange={(event) => setExpense({ ...expense, rate: event.target.value })} /></label></div><small>人民币金额由原币 × 录入汇率计算；原币和当时汇率都会永久保留。</small><div><button type="button" onClick={() => setMode(undefined)}>取消</button><button className="mobile-primary" type="submit">保存草稿</button></div></form>}

    <section className="mobile-inbox"><header><h2>最近记录</h2><button type="button" onClick={() => void loadInbox()}>刷新</button></header>{inbox.length ? inbox.map((item) => <article key={item.id}><span>{({ voice: '语音', photo: '照片', text: '文字', expense: '开销', guide: '讲解' } as Record<string, string>)[item.kind] ?? item.kind}</span><div><b>{item.text || item.media[0]?.filename || '未填写内容'}</b><small>{new Date(item.occurredAt).toLocaleString('zh-CN')} · {item.status === 'draft' ? '草稿' : '已确认'}</small></div></article>) : <p>服务器中还没有记录；离线记录会显示在顶部待同步计数中。</p>}</section>

    <input ref={photoInput} className="visually-hidden" type="file" accept="image/*" capture="environment" onChange={(event) => {
      const file = event.target.files?.[0]
      if (file) void enqueue({ kind: 'photo', blob: file, filename: file.name, mimeType: file.type || 'image/jpeg', sensitive })
      event.currentTarget.value = ''
    }} />

    {sheetOpen && <div className="capture-sheet-backdrop" onClick={() => setSheetOpen(false)}><section className="capture-sheet" onClick={(event) => event.stopPropagation()}><header><h2>记录什么？</h2><button type="button" onClick={() => setSheetOpen(false)}>关闭</button></header><div className="capture-actions"><button type="button" onClick={() => chooseMode('voice')}><b>说句话</b><small>立即开始录音</small></button><button type="button" onClick={() => chooseMode('photo')}><b>拍张照片</b><small>分片备份原图</small></button><button type="button" onClick={() => chooseMode('expense')}><b>记一笔开销</b><small>原币与汇率</small></button><button type="button" onClick={() => chooseMode('text')}><b>写文字</b><small>快速记一段</small></button></div><label className="sensitive-toggle"><input type="checkbox" checked={sensitive} onChange={(event) => setSensitive(event.target.checked)} />这次照片含护照、信用卡或订单等敏感信息</label></section></div>}
    <button className="capture-fab" type="button" onClick={() => setSheetOpen(true)}>＋ 记录</button>
  </main>
}
