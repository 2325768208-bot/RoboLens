import { tr } from './i18n'
import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { num } from './core'

type Candidate = {
  path: string
  episodes: number
  frames: number
  schema: number
  date: string
  version: string
  fps: number
  robot: string | null
}
export type Discovery = {
  path: string
  candidates: Candidate[]
  skipped: { path: string; reason: string }[]
}
const count = (items: Candidate[]) => items.reduce((n, item) => n + item.episodes, 0)
const paths = (items: Candidate[]) => new Set(items.map((item) => item.path))

// Dates are directory-name hints. Never infer a recording date from file modification times.
function groups(items: Candidate[], key: 'date' | 'schema') {
  const all = new Map<string | number, Candidate[]>()
  for (const item of items) {
    const k = item[key]
    if (!all.has(k)) all.set(k, [])
    all.get(k)!.push(item)
  }
  return Array.from(all.values()).sort((a, b) => count(b) - count(a))
}

export function BatchDialog({
  preview,
  close,
  open,
}: {
  preview: Discovery
  close: () => void
  open: (paths: string[]) => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    dialog.current?.showModal()
  }, [])
  const schemas = groups(preview.candidates, 'schema')
  const [schema, setSchema] = useState(0)
  const compatible = schemas[schema] ?? []
  const dates = groups(compatible, 'date')
  const [date, setDate] = useState(0)
  const visible = dates[date] ?? compatible
  const [chosen, setChosen] = useState(() => paths(visible))
  const selected = visible.filter((item) => chosen.has(item.path))
  const all = selected.length === visible.length
  const first = compatible[0]
  return (
    <dialog
      className="openDialog batchDialog"
      ref={dialog}
      aria-labelledby="batchTitle"
      onCancel={close}
    >
      <div className="dialogBody">
        <div className="between">
          <h2 id="batchTitle">{tr('批量导入')}</h2>
          <button className="plain" title={tr('关闭')} aria-label={tr('关闭')} onClick={close}>
            <X />
          </button>
        </div>
        <p className="muted ellipsis" title={preview.path}>
          {preview.path}
        </p>
        {first ? (
          <>
            <div className="batchFilters">
              {schemas.length > 1 ? (
                <select
                  aria-label={tr('兼容分组')}
                  value={schema}
                  onChange={(e) => {
                    const index = Number(e.target.value)
                    setSchema(index)
                    setDate(0)
                    setChosen(paths(groups(schemas[index], 'date')[0]))
                  }}
                >
                  {schemas.map(([item], i) => (
                    <option key={i} value={i}>
                      {tr('分组')} {i + 1} · {item.robot || tr('未指定机器人')} · {item.version} ·{' '}
                      {item.fps} FPS · {count(schemas[i])} {tr('条')}
                    </option>
                  ))}
                </select>
              ) : (
                <span>
                  {first.robot || 'LeRobot'} · {first.version} · {first.fps} FPS
                </span>
              )}
              {(dates.length > 1 || first.date) && (
                <select
                  title={tr('按目录名中的日期筛选')}
                  aria-label={tr('目录日期')}
                  value={date}
                  onChange={(e) => {
                    const index = Number(e.target.value)
                    setDate(index)
                    setChosen(paths(dates[index] ?? compatible))
                  }}
                >
                  {dates.map((items, i) => (
                    <option key={i} value={i}>
                      {items[0].date || tr('无日期')} · {count(items)} {tr('条')}
                    </option>
                  ))}
                  {dates.length > 1 && (
                    <option value="-1">
                      {tr('全部日期 ·')} {count(compatible)} {tr('条')}
                    </option>
                  )}
                </select>
              )}
            </div>
            {schemas.length > 1 && (
              <p className="muted">{tr('格式、帧率、机器人或特征不同的目录需分批分析。')}</p>
            )}
            <div className="batchRow batchHead">
              <label>
                <input
                  type="checkbox"
                  aria-label={tr('全选当前分组')}
                  checked={all}
                  ref={(el) => {
                    if (el) el.indeterminate = !all && chosen.size > 0
                  }}
                  onChange={() => setChosen(all ? new Set() : paths(visible))}
                />
                {tr('数据集目录')}
              </label>
              <span>{tr('示教')}</span>
              <span>{tr('帧数')}</span>
            </div>
            <div className="folders" key={schema + '-' + date}>
              {visible.map((item) => (
                <label key={item.path} className="batchRow" title={item.path}>
                  <span>
                    <input
                      type="checkbox"
                      checked={chosen.has(item.path)}
                      onChange={() => {
                        const next = new Set(chosen)
                        if (!next.delete(item.path)) next.add(item.path)
                        setChosen(next)
                      }}
                    />
                    <span className="ellipsis">{item.path}</span>
                  </span>
                  <span>{item.episodes}</span>
                  <span>{num(item.frames)}</span>
                </label>
              ))}
            </div>
          </>
        ) : (
          <div className="blank">{tr('没有可导入的数据集')}</div>
        )}
        {preview.skipped.length > 0 && (
          <details className="batchSkipped">
            <summary>
              {tr('已跳过')} {preview.skipped.length} {tr('个目录')}
            </summary>
            {preview.skipped.map(({ path, reason }) => (
              <p key={path}>
                {path} · {reason}
              </p>
            ))}
          </details>
        )}
        <div className="dialogActions">
          <span aria-live="polite">
            {tr('已选')} {selected.length} {tr('个数据集 ·', selected.length)} {num(count(selected))}{' '}
            {tr('条示教', count(selected))}
          </span>
          <button onClick={close}>{tr('取消')}</button>
          <button className="primary" disabled={!selected.length} onClick={() => open([...chosen])}>
            {tr('开始分析')}
          </button>
        </div>
      </div>
    </dialog>
  )
}
