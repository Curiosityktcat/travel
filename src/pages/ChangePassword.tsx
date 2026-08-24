import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../lib/auth'

export function ChangePassword() {
  const { refresh } = useAuth()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [message, setMessage] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const requestedNext = searchParams.get('next')
  const next = requestedNext?.startsWith('/') && !requestedNext.startsWith('//') ? requestedNext : '/'
  return <main className="auth-page"><section className="auth-card">
    <p className="eyebrow">FIRST SIGN IN</p><h1>设置自己的密码</h1><p>初始密码只用于第一次登录。新密码至少 10 位。</p>
    <form onSubmit={(event) => {
      event.preventDefault()
      if (newPassword !== confirmPassword) { setMessage('两次输入的新密码不一致'); return }
      setSubmitting(true); setMessage('')
      void fetch('/api/auth/change-password', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin',
        body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      }).then(async (response) => {
        const result = await response.json() as { error?: string }
        if (!response.ok) { setMessage(result.error ?? '修改失败'); setSubmitting(false); return }
        await refresh(); navigate(next, { replace: true })
      }).catch(() => { setMessage('网络不可用，请稍后再试'); setSubmitting(false) })
    }}>
      <label>当前初始密码<input type="password" autoComplete="current-password" required value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} /></label>
      <label>新密码<input type="password" autoComplete="new-password" minLength={10} required value={newPassword} onChange={(event) => setNewPassword(event.target.value)} /></label>
      <label>再次输入新密码<input type="password" autoComplete="new-password" minLength={10} required value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} /></label>
      {message && <p className="form-error" role="alert">{message}</p>}
      <button className="auth-primary" type="submit" disabled={submitting}>{submitting ? '保存中…' : '保存并进入行程'}</button>
    </form>
  </section></main>
}
