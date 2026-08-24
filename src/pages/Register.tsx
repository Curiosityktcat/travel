import { useState } from 'react'
import { Link } from 'react-router-dom'

interface CaptchaWidget { open: (options: { action: string; title: string; onPass: (token: string) => void }) => void }
function registerCaptcha(): Promise<string> {
  const captcha = (window as Window & { CGCaptcha?: CaptchaWidget }).CGCaptcha
  return new Promise((resolve) => { if (!captcha) { resolve(''); return } captcha.open({ action: 'travel_register', title: '注册安全验证', onPass: resolve }) })
}

export function Register() {
  const [email, setEmail] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [password, setPassword] = useState('')
  const [message, setMessage] = useState('')
  const [done, setDone] = useState(false)
  return <main className="auth-page"><section className="auth-card"><p className="eyebrow">JOIN THE COMMUNITY</p><h1>注册账号</h1><p>注册用户可以评论和发帖；同行成员权限需要旅行 owner 单独添加。</p>{done ? <><p>{message}</p><Link to="/login">前往登录</Link></> : <form onSubmit={(event) => { event.preventDefault(); setMessage(''); void registerCaptcha().then(async (captchaToken) => { const response = await fetch('/api/auth/register', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, displayName, password, captchaToken }) }); const result = await response.json() as { error?: string; message?: string }; setMessage(result.error ?? result.message ?? '注册完成'); if (response.ok) setDone(true) }).catch(() => setMessage('安全验证未完成')) }}>
    <label>昵称<input required maxLength={80} value={displayName} onChange={(event) => setDisplayName(event.target.value)} /></label>
    <label>邮箱<input type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} /></label>
    <label>密码（至少 10 位）<input type="password" minLength={10} autoComplete="new-password" required value={password} onChange={(event) => setPassword(event.target.value)} /></label>
    {message && <p className="form-error">{message}</p>}<button className="auth-primary" type="submit">注册并发送验证信</button><Link to="/login">已有账号？登录</Link>
  </form>}</section></main>
}
