import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { CommentSection } from '../components/CommentSection'
import { SafeMarkdown } from '../components/SafeMarkdown'

interface JournalData { id: string; title: string | null; content: string; visibility: string; publishedAt: string | null }

export function JournalDetail() {
  const { journalId = '' } = useParams()
  const [journal, setJournal] = useState<JournalData>()
  const [missing, setMissing] = useState(false)
  useEffect(() => { void fetch(`/api/public/journals/${encodeURIComponent(journalId)}`).then(async (response) => { if (!response.ok) { setMissing(true); return } setJournal(await response.json() as JournalData) }).catch(() => setMissing(true)) }, [journalId])
  if (missing) return <main className="shell missing-trip"><h1>游记不存在</h1><Link to="/">返回首页</Link></main>
  if (!journal) return <main className="shell missing-trip">正在加载游记…</main>
  return <main className="shell post-page"><Link to="/">← 返回首页</Link><article><header><h1>{journal.title || '未命名游记'}</h1></header><SafeMarkdown value={journal.content} /></article><CommentSection targetType="journal" targetId={journal.id} /></main>
}
