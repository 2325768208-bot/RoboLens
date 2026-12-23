import { tr } from './i18n'
import type { ViewProps } from './core'

export function DurationThreshold({ w, r, setThreshold, updatingThreshold }: ViewProps) {
  const current = Number(w.report.config.duration_pct)
  const options = Array.from(new Set([5, 10, 15, 20, 25, 30, 40, 50, current])).sort((a, b) => a - b)
  return (
    <label className="durationThreshold" title={r.durations.rule}>
      {tr('偏差阈值')}
      <select
        aria-label={tr('时长偏差阈值')}
        value={current}
        disabled={updatingThreshold}
        onChange={(e) => setThreshold(Number(e.target.value))}
      >
        {options.map((v) => (
          <option key={v} value={v}>
            {v}%
          </option>
        ))}
      </select>
    </label>
  )
}
