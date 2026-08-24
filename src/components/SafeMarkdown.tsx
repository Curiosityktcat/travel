import type { ReactNode } from 'react'

function inlineText(value: string): ReactNode[] {
  const parts = value.split(/(\[[^\]]+\]\(https?:\/\/[^\s)]+\))/g)
  return parts.map((part, index) => {
    const link = part.match(/^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/)
    return link ? <a key={index} href={link[2]} target="_blank" rel="nofollow noreferrer">{link[1]}</a> : part
  })
}

export function SafeMarkdown({ value }: { value: string }) {
  // 不把 Markdown 变成 HTML 字符串，原始标签因此只能成为文本，无法触发浏览器解析。
  return <div className="safe-markdown">{value.split(/\r?\n/).map((line, index) => {
    if (line.startsWith('### ')) return <h3 key={index}>{inlineText(line.slice(4))}</h3>
    if (line.startsWith('## ')) return <h2 key={index}>{inlineText(line.slice(3))}</h2>
    if (line.startsWith('# ')) return <h1 key={index}>{inlineText(line.slice(2))}</h1>
    if (/^[-*] /.test(line)) return <div className="safe-list-item" key={index}>• {inlineText(line.slice(2))}</div>
    return line ? <p key={index}>{inlineText(line)}</p> : <br key={index} />
  })}</div>
}
