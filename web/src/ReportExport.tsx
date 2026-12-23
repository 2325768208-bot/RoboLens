import { tr } from './i18n'
import { useEffect, useRef, useState } from 'react'
import { ChevronDown, Download } from 'lucide-react'
import { api, type Workspace } from './core'

const formats = [
  ['json', 'JSON', '完整结果与复核记录'],
  ['html', 'HTML', '离线报告与复核记录'],
  ['md', 'Markdown', '复核摘要，最多 20 条'],
  ['csv', '异常 CSV', '异常明细与结构错误示例'],
  ['selection', '筛选 CSV', '示教建议与人工决定'],
] as const
async function save(w: Workspace, fmt: string) {
  const { text } = await api<{ text: string }>('export/' + w.id + '/' + fmt)
  const csv = fmt === 'csv' || fmt === 'selection'
  const url = URL.createObjectURL(
    new Blob([csv ? '\ufeff' : '', text], {
      type:
        fmt === 'md'
          ? 'text/markdown;charset=utf-8'
          : csv
            ? 'text/csv'
            : fmt === 'json'
              ? 'application/json'
              : 'text/html',
    }),
  )
  const a = document.createElement('a')
  a.href = url
  a.download = w.name + '-robolens.' + (fmt === 'selection' ? 'selection.csv' : fmt)
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 3000)
}

export function ReportExport({ w, blocked }: { w: Workspace; blocked: boolean }) {
  const menu = useRef<HTMLDivElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const [opened, setOpened] = useState(false)
  const [format, setFormat] = useState<(typeof formats)[number]>(formats[0])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [done, setDone] = useState(false)
  useEffect(() => {
    if (!opened) return
    const outside = (e: PointerEvent) => {
      if (!menu.current?.contains(e.target as Node)) setOpened(false)
    }
    const escape = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setOpened(false)
        trigger.current?.focus()
      }
    }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', escape)
    }
  }, [opened])
  useEffect(() => {
    if (!done) return
    const timeout = window.setTimeout(() => setDone(false), 2200)
    return () => window.clearTimeout(timeout)
  }, [done])
  async function download() {
    setOpened(false)
    setBusy(true)
    setError('')
    setDone(false)
    try {
      await save(w, format[0])
      setDone(true)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div
      className="reportExport"
      ref={menu}
      onKeyDown={(e) => {
        if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key)) return
        if (!opened && e.target !== trigger.current) return
        e.preventDefault()
        const buttons = menu.current?.querySelectorAll<HTMLButtonElement>('.formatMenu button')
        if (!buttons?.length) {
          setOpened(true)
          requestAnimationFrame(() =>
            menu.current
              ?.querySelector<HTMLButtonElement>('.formatMenu button[aria-pressed=true]')
              ?.focus(),
          )
          return
        }
        const index = Array.from(buttons).indexOf(e.target as HTMLButtonElement)
        const next =
          e.key === 'Home'
            ? 0
            : e.key === 'End'
              ? buttons.length - 1
              : (index + (e.key === 'ArrowUp' ? -1 : 1) + buttons.length) % buttons.length
        buttons[next].focus()
      }}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setOpened(false)
      }}
    >
      <button
        ref={trigger}
        className="formatToggle"
        aria-label={tr('导出格式')}
        aria-description={tr(format[1])}
        title={tr('导出格式 · ') + tr(format[1])}
        aria-expanded={opened}
        disabled={busy}
        onClick={() => setOpened(!opened)}
      >
        <span>{tr(format[1])}</span>
        <ChevronDown />
      </button>
      {opened && (
        <div className="formatMenu" role="group" aria-label={tr('选择报告格式')}>
          {formats.map((item) => (
            <button
              key={item[0]}
              aria-pressed={format[0] === item[0]}
              onClick={() => {
                setFormat(item)
                setOpened(false)
                trigger.current?.focus()
              }}
            >
              <b>{tr(item[1])}</b>
              <span>{tr(item[2])}</span>
            </button>
          ))}
          <small>{tr('基于原数据生成。分享前请核对复核备注。')}</small>
        </div>
      )}
      <button
        className="downloadReport"
        aria-label={busy ? tr('生成中…') : tr('导出报告')}
        disabled={blocked || busy}
        title={blocked ? tr('视频检查未完成，暂时无法导出') : tr('导出报告') + ' · ' + tr(format[2])}
        onClick={download}
      >
        <Download />
        <span>{busy ? tr('生成中…') : tr('导出报告')}</span>
      </button>
      {done && !opened && (
        <span className="downloadHint" aria-live="polite">
          {tr('已发起下载')}
        </span>
      )}
      {error && !opened && (
        <div className="downloadHint" role="alert">
          {error}
          <button className="textBtn" onClick={() => setError('')}>
            {tr('关闭')}
          </button>
        </div>
      )}
    </div>
  )
}
