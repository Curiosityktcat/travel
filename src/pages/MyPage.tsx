import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../lib/auth'

interface Activity { comments: Array<{ id: string; body: string; status: string; created_at: string }>; posts: Array<{ id: string; title: string; status: string; reject_reason: string | null }> }

export function MyPage() {
  const { user } = useAuth()
  const [activity, setActivity] = useState<Activity>({ comments: [], posts: [] })
  const [title, setTitle] = useState('')
  const [bodyMd, setBodyMd] = useState('')
  const [kind, setKind] = useState<'markdown' | 'html'>('markdown')
  const [htmlFile, setHtmlFile] = useState<File>()
  const [aiAssisted, setAiAssisted] = useState(false)
  const [message, setMessage] = useState('')
  const load = () => fetch('/api/me/activity').then((response) => response.json() as Promise<Activity>).then(setActivity)
  useEffect(() => { void load().catch(() => undefined) }, [])
  return <main className="shell me-page"><header><Link to="/">← 返回首页</Link><h1>我的内容</h1><p>{user?.displayName} · {user?.emailVerified ? '邮箱已验证' : '邮箱未验证'}</p></header>
    <section className="editor-card"><h2>发布新帖</h2><label>标题<input value={title} maxLength={160} onChange={(event) => setTitle(event.target.value)} /></label><label>类型<select value={kind} onChange={(event) => setKind(event.target.value as 'markdown' | 'html')}><option value="markdown">Markdown</option><option value="html">上传 HTML</option></select></label>
      {kind === 'markdown' ? <><label>正文<textarea value={bodyMd} onChange={(event) => setBodyMd(event.target.value)} /></label><button type="button" onClick={() => { const prompt = window.prompt('告诉 AI 想写什么')?.trim(); if (!prompt) return; setMessage('正在生成草稿…'); void fetch('/api/posts/ai-draft', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ prompt }) }).then(async (response) => { const result = await response.json() as { draft?: string; error?: string }; if (response.ok && result.draft) { setBodyMd(result.draft); setAiAssisted(true); setMessage('草稿已填入，请检查后手动发布。') } else setMessage(result.error ?? '生成失败') }) }}>让 AI 帮我写</button></> : <label>HTML 文件（不超过 2MB）<input type="file" accept=".html,.htm,text/html" onChange={(event) => setHtmlFile(event.target.files?.[0])} /></label>}
      {message && <p>{message}</p>}<button className="primary-button" type="button" onClick={() => { setMessage(''); void (async () => { let htmlAssetId: string | undefined; if (kind === 'html') { if (!htmlFile) { setMessage('请选择 HTML 文件'); return } const form = new FormData(); form.append('file', htmlFile); const upload = await fetch('/api/uploads/html', { method: 'POST', body: form }); const uploaded = await upload.json() as { id?: string; error?: string }; if (!upload.ok || !uploaded.id) { setMessage(uploaded.error ?? '上传失败'); return } htmlAssetId = uploaded.id } const response = await fetch('/api/posts', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title, kind, bodyMd, htmlAssetId, aiAssisted }) }); const result = await response.json() as { status?: string; error?: string }; setMessage(response.ok ? `帖子已提交，状态：${result.status}` : (result.error ?? '发布失败')); if (response.ok) { setTitle(''); setBodyMd(''); setHtmlFile(undefined); setAiAssisted(false); await load() } })() }}>人工确认并发布</button>
    </section>
    <section className="section"><h2>我的帖子</h2>{activity.posts.map((post) => <article className="activity-row" key={post.id}><b>{post.title}</b><span>{post.status}</span>{post.reject_reason && <small>驳回理由：{post.reject_reason}</small>}{post.status === 'published' && <Link to={`/post/${post.id}`}>查看</Link>}</article>)}</section>
    <section className="section"><h2>我的评论</h2>{activity.comments.map((comment) => <article className="activity-row" key={comment.id}><p>{comment.body}</p><span>{comment.status}</span></article>)}</section>
  </main>
}
