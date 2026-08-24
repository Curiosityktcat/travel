import { useMemo, useState } from 'react'
import type { PackingData } from '../types/trip'
import { legacyPackingKey, packingKey, readBoolean, writeBoolean } from '../lib/storage'

export function PackingChecklist({ tripId, packing }: { tripId: string; packing: PackingData }) {
  const [checked, setChecked] = useState<Record<string, boolean>>(() => Object.fromEntries(packing.items.map((item) => [
    item.id, readBoolean(packingKey(tripId, item.id), legacyPackingKey(item.id)),
  ])))
  const done = useMemo(() => packing.items.filter((item) => checked[item.id]).length, [checked, packing.items])
  const percent = packing.items.length ? Math.round(done / packing.items.length * 100) : 0

  function toggle(id: string, value: boolean) {
    setChecked((current) => ({ ...current, [id]: value }))
    writeBoolean(packingKey(tripId, id), value)
  }

  return <section className="section" id="packing">
    <div className="section-heading"><div><span className="section-kicker">07</span><h2>物资清单</h2></div><p>个人物资与 4 人共用物资分开标记</p></div>
    <div className="packing-progress"><strong>已准备 {done} / {packing.items.length} · {percent}%</strong><div><span style={{ width: `${percent}%` }} /></div></div>
    <div className="packing-grid">{packing.categories.map((category) => <article key={category}><h3>{category}</h3>{packing.items.filter((item) => item.category === category).map((item) => <label key={item.id}>
      <input type="checkbox" checked={checked[item.id] ?? false} onChange={(event) => toggle(item.id, event.target.checked)} />
      <span><b>{item.name}<em>{item.shared ? '4 人共用' : '个人'}</em></b>{item.detail && <small>{item.detail}</small>}</span>
    </label>)}</article>)}</div>
  </section>
}
