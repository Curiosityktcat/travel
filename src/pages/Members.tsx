import { useCallback, useEffect, useState } from 'react'
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom'
import { useAuth, type MemberRole } from '../lib/auth'

interface MemberRow {
  id: string
  user_id: string
  email: string
  display_name: string
  role: MemberRole
  family: 'A' | 'B' | null
  nickname: string | null
  color: string | null
  joined_at: string
}

export function Members() {
  const { tripId = '' } = useParams()
  const navigate = useNavigate()
  const { user } = useAuth()
  const [members, setMembers] = useState<MemberRow[]>([])
  const [message, setMessage] = useState('')
  const isOwner = user?.memberships.some((item) => item.tripId === tripId && item.role === 'owner')
  const load = useCallback(async () => {
    const response = await fetch(`/api/trips/${encodeURIComponent(tripId)}/members`)
    if (response.ok) setMembers((await response.json() as { items: MemberRow[] }).items)
  }, [tripId])
  useEffect(() => { if (isOwner) void load() }, [isOwner, load])
  if (!isOwner) return <Navigate to={`/trip/${encodeURIComponent(tripId)}`} replace />

  const update = async (member: MemberRow, changes: Partial<Pick<MemberRow, 'role' | 'family' | 'nickname' | 'color'>>) => {
    setMessage('')
    const response = await fetch(`/api/trips/${encodeURIComponent(tripId)}/members/${encodeURIComponent(member.user_id)}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(changes),
    })
    if (!response.ok) {
      setMessage((await response.json() as { error?: string }).error ?? '保存失败')
      return
    }
    await load()
  }

  return <main className="shell members-page">
    <Link to={`/trip/${tripId}`}>← 返回行程</Link><header><p className="eyebrow">TRIP TEAM</p><h1>同行成员</h1><p>家庭用于“两家平分”：总额先对半，再在每家内部按参与人数平分。</p></header>
    {message && <p className="form-error" role="alert">{message}</p>}
    <div className="members-list">{members.map((member) => <article key={member.id}>
      <div className="member-identity"><span style={{ background: member.color ?? '#0e6775' }}>{(member.nickname || member.display_name).slice(0, 1)}</span><div><b>{member.display_name}</b><small>{member.email}</small></div></div>
      <label>旅行昵称<input value={member.nickname ?? ''} onChange={(event) => setMembers((rows) => rows.map((row) => row.id === member.id ? { ...row, nickname: event.target.value } : row))} onBlur={() => void update(member, { nickname: member.nickname })} /></label>
      <label>角色<select value={member.role} onChange={(event) => void update(member, { role: event.target.value as MemberRole })}><option value="owner">所有者</option><option value="member">成员</option><option value="viewer">只读</option></select></label>
      <label>家庭<select value={member.family ?? ''} onChange={(event) => void update(member, { family: (event.target.value || null) as 'A' | 'B' | null })}><option value="">未分组</option><option value="A">家庭 A</option><option value="B">家庭 B</option></select></label>
      <label>头像色<input type="color" value={member.color ?? '#0e6775'} onChange={(event) => void update(member, { color: event.target.value })} /></label>
    </article>)}</div>
    <section className="danger-zone"><h2>删除旅行</h2><p>只删除数据库里的旅行与实际记录，不改唯一数据源中的攻略文件。</p><button type="button" onClick={() => {
      // 删除会级联实际记录，因此必须让所有者再次明确确认，避免移动端误触。
      if (!window.confirm('确定删除这次旅行及其全部实际记录吗？此操作无法撤销。')) return
      void fetch(`/api/trips/${encodeURIComponent(tripId)}`, { method: 'DELETE' }).then(async (response) => {
        if (response.ok) { navigate('/', { replace: true }); return }
        setMessage((await response.json() as { error?: string }).error ?? '删除失败')
      })
    }}>删除这次旅行</button></section>
  </main>
}
