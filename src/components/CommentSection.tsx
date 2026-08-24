import { useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../lib/auth'

interface CommentItem { id: string; parentId: string | null; body: string; status: string; createdAt: string; authorId: string; authorName: string; images: string[] }

function textWithLinks(value: string): ReactNode[] {
  // 评论始终先作为字符串拆分；只把完整 URL 变成受限链接，不让任何标签进入 DOM。
  return value.split(/(https?:\/\/[^\s]+)/g).map((part, index) => /^https?:\/\//.test(part)
    ? <a key={index} href={part} target="_blank" rel="nofollow noreferrer">{part}</a>
    : part)
}

async function uploadCommentImage(file: File, tripId: string): Promise<string> {
  const bytes = new Uint8Array(await file.arrayBuffer())
  const digest = await crypto.subtle.digest('SHA-256', bytes)
  const sha256 = [...new Uint8Array(digest)].map((value) => value.toString(16).padStart(2, '0')).join('')
  const initialized = await fetch('/api/uploads/init', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ clientId: crypto.randomUUID(), tripId, filename: file.name, fileSize: file.size, sha256, mimeType: file.type || 'application/octet-stream', sourceType: 'phone', purpose: 'comment' }) })
  const upload = await initialized.json() as { id?: string; partSize?: number; error?: string }
  if (!initialized.ok || !upload.id || !upload.partSize) throw new Error(upload.error ?? '配图初始化失败')
  for (let offset = 0, part = 0; offset < file.size || (file.size === 0 && part === 0); offset += upload.partSize, part += 1) {
    const chunk = file.slice(offset, Math.min(offset + upload.partSize, file.size))
    const response = await fetch(`/api/uploads/${encodeURIComponent(upload.id)}/part/${part}`, { method: 'PUT', body: chunk })
    if (!response.ok) throw new Error('配图分片上传失败')
    if (file.size === 0) break
  }
  const completed = await fetch('/api/uploads/complete', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ uploadId: upload.id }) })
  if (!completed.ok) throw new Error('配图校验失败')
  return upload.id
}

export function CommentSection({ targetType, targetId }: { targetType: 'guide' | 'journal' | 'post'; targetId: string }) {
  const { user } = useAuth()
  const [items, setItems] = useState<CommentItem[]>([])
  const [body, setBody] = useState('')
  const [message, setMessage] = useState('')
  const [images, setImages] = useState<File[]>([])
  const load = () => fetch(`/api/public/comments?targetType=${targetType}&targetId=${encodeURIComponent(targetId)}`)
    .then((response) => response.json() as Promise<{ items: CommentItem[] }>).then((result) => setItems(result.items))
  useEffect(() => { void load().catch(() => undefined) }, [targetId, targetType])
  return <section className="section comments"><div className="section-heading"><div><span className="section-kicker">评论</span><h2>交流与补充</h2></div></div>
    <div className="comment-list">{items.map((item) => <article key={item.id}><header><b>{item.authorName}</b><time>{new Date(item.createdAt).toLocaleString('zh-CN')}</time></header><p>{textWithLinks(item.body)}</p>{item.images.length > 0 && <div className="comment-images">{item.images.map((url) => <img key={url} src={url} alt="评论配图" loading="lazy" />)}</div>}{user?.id === item.authorId && item.status !== 'deleted' && <button type="button" onClick={() => void fetch(`/api/comments/${item.id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ status: 'deleted' }) }).then(load)}>删除</button>}</article>)}</div>
    {!user && <p><Link to={`/login?next=${encodeURIComponent(location.pathname)}`}>登录</Link>后可以评论。</p>}
    {user && !user.emailVerified && <p className="form-error">请先完成邮箱验证，再发表评论。</p>}
    {user?.emailVerified && <form className="comment-form" onSubmit={(event) => { event.preventDefault(); setMessage('正在提交…'); void (async () => { try { const imageIds = await Promise.all(images.map((file) => uploadCommentImage(file, targetType === 'guide' ? targetId : '2026-egypt'))); const response = await fetch('/api/comments', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ targetType, targetId, body, imageIds }) }); const result = await response.json() as { error?: string }; if (!response.ok) { setMessage(result.error ?? '评论失败'); return } setBody(''); setImages([]); setMessage(''); await load() } catch (error) { setMessage(error instanceof Error ? error.message : '评论失败') } })() }}><label>评论正文<textarea required maxLength={5000} value={body} onChange={(event) => setBody(event.target.value)} /></label><label>配图（最多 9 张）<input type="file" accept="image/*" multiple onChange={(event) => setImages([...(event.target.files ?? [])].slice(0, 9))} /></label>{message && <p className="form-error">{message}</p>}<button className="primary-button" type="submit">发表评论</button></form>}
  </section>
}
