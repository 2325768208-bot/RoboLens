import { tr } from './i18n'
import type { Settings } from './core'

// Store only validated detection parameters, never a workspace or a dataset path.
const storageKey = 'robolens.detection.v1'
const positive = new Set(['spike_mad', 'head_idle_s', 'idle_s', 'tail_idle_s', 'duration_pct'])

export function bounds(key: string) {
  return {
    min: key === 'min_steps' ? 3 : positive.has(key) ? 1e-12 : 0,
    max: key.endsWith('fraction') || key === 'interval_tolerance' ? 1 : 1e30,
    step: key === 'min_steps' ? 1 : 'any',
  }
}

export function validSetting(key: string, value: unknown, defaults: Settings) {
  if (typeof defaults[key] === 'boolean') return typeof value === 'boolean'
  const { min, max, step } = bounds(key)
  return (
    typeof value === 'number' &&
    value >= min &&
    value <= max &&
    (step === 'any' || Number.isSafeInteger(value))
  )
}

export function readSettings(defaults: Settings) {
  const values = { ...defaults }
  let warning = ''
  try {
    const raw = localStorage.getItem(storageKey)
    if (raw !== null) {
      const stored = JSON.parse(raw)
      if (!stored || typeof stored !== 'object' || Array.isArray(stored)) throw new Error()
      for (const key of Object.keys(defaults)) {
        if (!Object.hasOwn(stored, key)) continue
        if (validSetting(key, stored[key], defaults)) values[key] = stored[key]
        else warning = tr('部分检测参数无效，请在检测设置中核对。')
      }
    }
  } catch {
    warning = tr('无法读取已保存的检测设置，请检查浏览器存储权限或恢复默认值。')
  }
  return { values, warning }
}

export function writeSettings(values: Settings | null) {
  try {
    if (values === null) localStorage.removeItem(storageKey)
    else localStorage.setItem(storageKey, JSON.stringify(values))
    return ''
  } catch {
    return tr('设置仅在当前页面生效。请允许浏览器保存网站数据后重试。')
  }
}
