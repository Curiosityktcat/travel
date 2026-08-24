import { useMemo, useState } from 'react'
import type { BudgetItem } from '../types/trip'
import { formatMoney } from '../lib/format'
import { budgetKey, readNumber, removeValue, writeNumber } from '../lib/storage'

export function BudgetTable({ tripId, travelers, items }: { tripId: string; travelers: number; items: BudgetItem[] }) {
  const [values, setValues] = useState<Record<string, number>>(() => Object.fromEntries(
    items.map((item) => [item.key, readNumber(budgetKey(tripId, item.key), item.planned)]),
  ))
  const total = useMemo(() => items.reduce((sum, item) => sum + (values[item.key] ?? item.planned), 0), [items, values])

  function update(item: BudgetItem, value: number) {
    const safeValue = Number.isFinite(value) && value >= 0 ? value : 0
    setValues((current) => ({ ...current, [item.key]: safeValue }))
    writeNumber(budgetKey(tripId, item.key), safeValue)
  }

  function restore() {
    setValues(Object.fromEntries(items.map((item) => [item.key, item.planned])))
    items.forEach((item) => removeValue(budgetKey(tripId, item.key)))
  }

  return <section className="section" id="budget">
    <div className="section-heading"><div><span className="section-kicker">02</span><h2>预算</h2></div><button className="text-button" type="button" onClick={restore}>恢复默认</button></div>
    <div className="budget-stats"><div><small>计划合计</small><strong>{formatMoney(total)}</strong></div><div><small>计划人均</small><strong>{formatMoney(total / travelers)}</strong></div><div><small>实际消费</small><strong>—</strong></div></div>
    <div className="table-wrap"><table><thead><tr><th>类别</th><th>口径</th><th>计划</th><th>实际</th></tr></thead><tbody>{items.map((item) => <tr key={item.key}>
      <td>{item.category}</td><td>{item.note}</td><td><input aria-label={`${item.category}计划金额`} type="number" min="0" value={values[item.key] ?? item.planned} onChange={(event) => update(item, Number(event.target.value))} /></td><td>—</td>
    </tr>)}</tbody><tfoot><tr><td colSpan={2}>合计</td><td>{formatMoney(total)}</td><td>—</td></tr></tfoot></table></div>
  </section>
}
