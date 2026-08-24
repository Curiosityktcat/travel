import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { CommentSection } from '../components/CommentSection'
import { SafeMarkdown } from '../components/SafeMarkdown'

interface PostData { id: string; title: string; kind: 'markdown' | 'html'; bodyMd: string | null; htmlUrl: string | null; aiAssisted: boolean; authorName: string; publishedAt: string }

export function PostDetail() {
  const { postId = '' } = useParams()
  const [post, setPost] = useState<PostData>()
  const [missing, setMissing] = useState(false)
  useEffect(() => { void fetch(`/api/public/posts/${encodeURIComponent(postId)}`).then(async (response) => { if (!response.ok) { setMissing(true); return } setPost(await response.json() as PostData) }).catch(() => setMissing(true)) }, [postId])
  if (missing) return <main className="shell missing-trip"><h1>帖子不存在</h1><Link to="/">返回首页</Link></main>
  if (!post) return <main className="shell missing-trip">正在加载帖子…</main>
  return <main className="shell post-page"><Link to="/">← 返回首页</Link><article><header><p>{post.authorName}</p><h1>{post.title}</h1>{post.aiAssisted && <span className="ai-label">AI 辅助创作</span>}</header>{post.kind === 'html' && post.htmlUrl ? <><p className="ugc-warning">以下内容由用户上传，运行在隔离环境中</p><iframe className="ugc-frame" title={post.title} src={post.htmlUrl} sandbox="allow-scripts allow-popups" referrerPolicy="no-referrer" loading="lazy" /></> : <SafeMarkdown value={post.bodyMd ?? ''} />}</article><CommentSection targetType="post" targetId={post.id} /></main>
}
