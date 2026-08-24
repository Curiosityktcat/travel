import { deleteQueuedCapture, listQueuedCaptures, putQueuedCapture, type QueuedCapture } from './offlineQueue'

async function sha256(blob: Blob): Promise<string> {
  const digest = await crypto.subtle.digest('SHA-256', await blob.arrayBuffer())
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, '0')).join('')
}

async function uploadMedia(item: QueuedCapture): Promise<string | undefined> {
  if (!item.blob || !item.filename || !item.mimeType) return undefined
  const checksum = await sha256(item.blob)
  const initResponse = await fetch('/api/uploads/init', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      clientId: `${item.clientId}:media`, tripId: item.tripId, filename: item.filename,
      fileSize: item.blob.size, sha256: checksum, mimeType: item.mimeType,
      takenAt: item.occurredAt, person: 'mobile-user', device: navigator.userAgent.slice(0, 80),
      sourceType: 'phone', latitude: item.latitude, longitude: item.longitude, sensitive: item.sensitive,
    }),
  })
  if (!initResponse.ok) throw new Error(`初始化上传失败（${initResponse.status}）`)
  const upload = await initResponse.json() as { id: string; partSize: number; receivedParts: number[]; status: string }
  if (upload.status !== 'verified') {
    const received = new Set(upload.receivedParts)
    const partCount = Math.max(1, Math.ceil(item.blob.size / upload.partSize))
    for (let part = 0; part < partCount; part += 1) {
      if (received.has(part)) continue
      const chunk = item.blob.slice(part * upload.partSize, Math.min((part + 1) * upload.partSize, item.blob.size))
      const response = await fetch(`/api/uploads/${encodeURIComponent(upload.id)}/part/${part}`, { method: 'PUT', body: chunk })
      if (!response.ok) throw new Error(`上传分片 ${part + 1} 失败（${response.status}）`)
    }
    const complete = await fetch('/api/uploads/complete', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ uploadId: upload.id }),
    })
    if (!complete.ok) throw new Error(`完成上传失败（${complete.status}）`)
  }
  return upload.id
}

async function syncOne(item: QueuedCapture): Promise<void> {
  const mediaId = await uploadMedia(item)
  const response = await fetch(`/api/trips/${encodeURIComponent(item.tripId)}/captures`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      clientId: item.clientId, kind: item.kind, occurredAt: item.occurredAt, text: item.text,
      latitude: item.latitude, longitude: item.longitude, sensitive: item.sensitive,
      mediaIds: mediaId ? [mediaId] : [], expense: item.expense,
    }),
  })
  if (!response.ok) throw new Error(`同步记录失败（${response.status}）`)
}

export async function syncQueue(): Promise<{ pending: number; failed: number }> {
  if (!navigator.onLine) return { pending: (await listQueuedCaptures()).length, failed: 0 }
  let failed = 0
  // 串行发送可以避免弱网下多个大文件争抢带宽；每条 clientId 又保证重试不会重复入库。
  for (const item of await listQueuedCaptures()) {
    try {
      await syncOne(item)
      await deleteQueuedCapture(item.clientId)
    } catch (error) {
      failed += 1
      await putQueuedCapture({ ...item, attempts: item.attempts + 1, lastError: error instanceof Error ? error.message : '同步失败' })
    }
  }
  return { pending: (await listQueuedCaptures()).length, failed }
}

