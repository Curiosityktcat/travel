import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

export function VerifyEmail() {
  const [params] = useSearchParams()
  const [message, setMessage] = useState('正在验证邮箱…')
  useEffect(() => {
    const token = params.get('token') ?? ''
    void fetch(`/api/auth/verify-email?token=${encodeURIComponent(token)}`).then(async (response) => {
      const result = await response.json() as { message?: string; error?: string }
      setMessage(result.message ?? result.error ?? '验证失败')
    }).catch(() => setMessage('验证服务暂不可用'))
  }, [params])
  return <main className="auth-page"><section className="auth-card"><h1>邮箱验证</h1><p>{message}</p><Link to="/login">前往登录</Link></section></main>
}
