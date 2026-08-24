import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../lib/auth'

interface CaptchaWidget {
  open: (options: { action: string; title: string; onPass: (token: string) => void }) => void
}

async function captchaToken(): Promise<string> {
  const captcha = (window as Window & { CGCaptcha?: CaptchaWidget }).CGCaptcha
  return await new Promise((resolve) => {
    if (!captcha) { resolve(''); return }
    captcha.open({ action: 'travel_login', title: '安全验证', onPass: resolve })
  })
}

export function Login() {
  const { user, loading, refresh } = useAuth()
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [message, setMessage] = useState('')
  const requestedNext = searchParams.get('next')
  const next = requestedNext?.startsWith('/') && !requestedNext.startsWith('//') ? requestedNext : '/member-trips'

  useEffect(() => {
    if (!loading && user) navigate(user.mustChangePassword ? `/change-password?next=${encodeURIComponent(next)}` : next, { replace: true })
  }, [loading, navigate, next, user])

  return <main className="auth-page"><section className="auth-card">
    <p className="eyebrow">PRIVATE TRAVEL ARCHIVE</p><h1>同行成员登录</h1><p>行程包含航班、住宿和实时位置，仅对同行成员开放。</p>
    <form onSubmit={(event) => {
      event.preventDefault()
      setSubmitting(true); setMessage('')
      void captchaToken().then(async (token) => {
        const response = await fetch('/api/auth/login', {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin',
          body: JSON.stringify({ email, password, captcha_token: token }),
        })
        const result = await response.json() as { error?: string; must_change_password?: boolean; need_captcha?: boolean }
        if (!response.ok) {
          setMessage(result.error ?? (result.need_captcha ? '请重新完成安全验证' : '登录失败'))
          setSubmitting(false)
          return
        }
        await refresh()
        navigate(result.must_change_password ? `/change-password?next=${encodeURIComponent(next)}` : next, { replace: true })
      }).catch(() => { setMessage('安全验证未完成'); setSubmitting(false) })
    }}>
      <label>邮箱<input type="email" autoComplete="username" required value={email} onChange={(event) => setEmail(event.target.value)} /></label>
      <label>密码<input type="password" autoComplete="current-password" required value={password} onChange={(event) => setPassword(event.target.value)} /></label>
      {message && <p className="form-error" role="alert">{message}</p>}
      <button className="auth-primary" type="submit" disabled={submitting}>{submitting ? '验证中…' : '登录'}</button>
      <a href="/register">没有账号？注册</a>
    </form>
  </section></main>
}
