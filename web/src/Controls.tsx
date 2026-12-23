import { tr, messages } from './i18n'
import { useEffect, useRef, useState } from 'react'
import { ArrowUp, Check, ChevronRight, Database, Folder, X } from 'lucide-react'
import { api, type Settings } from './core'
import { bounds, validSetting } from './settings'

type Listing = {
  path: string
  parent: string
  dataset: boolean
  drives: string[]
  drive: string
  items: { name: string; path: string; dataset: boolean }[]
}
export function OpenDialog({
  initial,
  close,
  open,
}: {
  initial: string
  close: () => void
  open: (path: string) => void
}) {
  const [path, setPath] = useState(initial),
    [folder, setFolder] = useState<Listing>(),
    [error, setError] = useState('')
  const [pending, setPending] = useState(true)
  const dialog = useRef<HTMLDialogElement>(null)
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => {
    if (!pending && input.current && folder?.path === path)
      input.current.scrollLeft = input.current.scrollWidth
  }, [pending, folder, path])
  async function browse(value: string) {
    setPending(true)
    setError('')
    try {
      const d = await api<Listing>('folders', { path: value })
      setFolder(d)
      setPath(d.path)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setPending(false)
    }
  }
  useEffect(() => {
    dialog.current?.showModal()
    browse(initial)
  }, [initial])
  return (
    <dialog
      aria-labelledby="openTitle"
      className="openDialog"
      ref={dialog}
      onCancel={close}
      onClick={(e) => {
        if (e.target === dialog.current) close()
      }}
    >
      <div className="dialogBody">
        <div className="between">
          <h2 id="openTitle">{tr('打开本地数据集')}</h2>
          <button className="plain" aria-label={tr('关闭')} title={tr('关闭')} onClick={close}>
            <X />
          </button>
        </div>
        <p className="muted">{tr('选择数据集或上级目录，自动扫描子目录')}</p>
        <form
          className="inline"
          onSubmit={(e) => {
            e.preventDefault()
            browse(path)
          }}
        >
          <button
            aria-label={tr('上一级目录')}
            title={tr('上一级目录')}
            type="button"
            disabled={pending || !folder || folder.path !== path || folder.path === folder.parent}
            onClick={() => browse(folder!.parent)}
          >
            <ArrowUp />
          </button>
          {folder && folder.drives?.length > 0 && (
            <select
              aria-label={tr('驱动器')}
              disabled={pending}
              value={folder.drive}
              onChange={(e) => browse(e.target.value)}
            >
              {!folder.drives.includes(folder.drive) && (
                <option value={folder.drive}>{tr('驱动器')}</option>
              )}
              {folder.drives.map((drive) => (
                <option key={drive} value={drive}>
                  {drive}
                </option>
              ))}
            </select>
          )}
          <input
            aria-label={tr('本地目录')}
            ref={input}
            disabled={pending}
            title={path}
            value={path}
            onChange={(e) => {
              setPath(e.target.value)
              setError('')
            }}
          />
          <button type="submit" disabled={pending || !path.trim()}>
            {tr('浏览')}
          </button>
        </form>
        <div className="folders">
          {pending ? (
            <div className="blank">{tr('正在读取目录…')}</div>
          ) : error ? (
            <div className="blank danger" role="alert">
              {error}
            </div>
          ) : (
            <>
              {folder?.path !== path ? (
                <div className="blank">{tr('按 Enter 浏览目录')}</div>
              ) : (
                <>
                  {folder?.dataset && (
                    <div className="current">
                      <Check /> {tr('已找到 meta/info.json')}
                    </div>
                  )}
                  {folder?.items.map((d) => (
                    <button key={d.name} onClick={() => browse(d.path)}>
                      {d.dataset ? <Database className="clear" /> : <Folder />}
                      <span className="ellipsis">{d.name}</span>
                      {d.dataset && <small>{tr('数据集')}</small>}
                      <ChevronRight />
                    </button>
                  ))}
                  {!folder?.items.length && !folder?.dataset && (
                    <div className="blank">{tr('没有可显示的子目录')}</div>
                  )}
                </>
              )}
            </>
          )}
        </div>
        <div className="dialogActions">
          <button onClick={close}>{tr('取消')}</button>
          <button className="primary" disabled={pending || !path.trim()} onClick={() => open(path)}>
            {tr('打开并分析')}
          </button>
        </div>
      </div>
    </dialog>
  )
}

const names: Record<string, string> = messages({
  interval_tolerance: '时间间隔相对容差',
  grid_tolerance_s: '网格容差（秒）',
  short_s: '短示教阈值（秒）',
  head_idle_s: '起始低变化最短时长（秒）',
  idle_s: '中段低变化最短时长（秒）',
  tail_idle_s: '末尾低变化最短时长（秒）',
  duration_pct: '同任务时长偏差（%）',
  idle_abs: '低变化绝对容差',
  idle_fraction: '低变化相对容差',
  spike_mad: '突变 MAD 倍数',
  spike_fraction: '突变相对跨度',
  spike_abs: '突变绝对阈值',
  active_step_factor: '有效步长倍数',
  min_steps: '最小差分数',
  include_gripper_spikes: '检查夹爪通道的动作突变',
})
const groups = [
  {
    title: '示教时长',
    help: '按同任务中位时长比较，至少需 3 条有效示教。',
    keys: ['duration_pct', 'short_s'],
  },
  {
    title: '低变化片段',
    help: '全程低变化时，使用中段阈值。',
    keys: ['head_idle_s', 'idle_s', 'tail_idle_s', 'idle_abs', 'idle_fraction'],
  },
  {
    title: '时间戳',
    help: '相对容差按帧周期计算。',
    keys: ['interval_tolerance', 'grid_tolerance_s'],
  },
  {
    title: '动作突变',
    help: '逐通道比较相邻帧的动作差值。',
    keys: [
      'spike_mad',
      'min_steps',
      'spike_abs',
      'spike_fraction',
      'active_step_factor',
      'include_gripper_spikes',
    ],
  },
] as const
export function Preferences({
  config,
  saved,
  save,
  defaults,
  apply,
}: {
  config?: Settings
  saved: Settings
  save: (next: Settings | null) => void
  defaults: Settings
  apply?: (next: Settings) => void
}) {
  const toDraft = (settings: Settings) =>
    Object.fromEntries(
      Object.entries(settings).map(([k, v]) => [k, typeof v === 'boolean' ? v : String(v)]),
    )
  const [draft, setDraft] = useState<Record<string, string | boolean>>(() => toDraft(saved))
  function edit(key: string, raw: string | boolean) {
    setDraft({ ...draft, [key]: raw })
    const value = typeof raw === 'boolean' ? raw : Number(raw)
    if (raw !== '' && validSetting(key, value, defaults)) save({ ...saved, [key]: value })
  }
  const changed = config ? Object.keys(saved).filter((k) => saved[k] !== config[k]) : []
  const invalid = Object.keys(draft).some((k) => {
    const v = draft[k]
    return v === '' || !validSetting(k, typeof v === 'boolean' ? v : Number(v), defaults)
  })
  return (
    <form
      className="preferences"
      onSubmit={(e) => {
        e.preventDefault()
        if (!invalid) apply?.(saved)
      }}
    >
      <div className="prefHead between">
        <div>
          <h1>{tr('检测设置')}</h1>
          <p className="muted" aria-live="polite">
            {invalid
              ? tr('无效输入未保存，请检查数值。')
              : apply
                ? tr('自动保存到此浏览器。重新分析后更新当前报告。')
                : tr('自动保存到此浏览器，打开数据集时生效。')}
          </p>
        </div>
        <div className="inline">
          {changed.length > 0 && (
            <small aria-live="polite">
              {changed.length} {tr('项未应用')}
            </small>
          )}
          <button
            type="button"
            onClick={() => {
              setDraft(toDraft(defaults))
              save(null)
            }}
          >
            {tr('恢复默认值')}
          </button>
          {apply && (
            <button className="primary" type="submit" disabled={invalid}>
              {tr('应用并重新分析')}
            </button>
          )}
        </div>
      </div>
      {groups.map((group) => (
        <section className="prefGroup" key={group.title}>
          <div>
            <h2>{tr(group.title)}</h2>
            <p>{tr(group.help)}</p>
          </div>
          <div className="fields">
            {group.keys.map((k) => {
              const v = draft[k]
              return (
                <label
                  key={k}
                  title={
                    k +
                    tr(' · 默认 ') +
                    (typeof defaults[k] === 'boolean'
                      ? defaults[k]
                        ? tr('开')
                        : tr('关')
                      : String(defaults[k]))
                  }
                  className={changed.includes(k) ? 'changed' : ''}
                >
                  <span>{names[k]}</span>
                  {typeof v === 'boolean' ? (
                    <input type="checkbox" checked={v} onChange={(e) => edit(k, e.target.checked)} />
                  ) : (
                    <input
                      aria-label={names[k]}
                      type="number"
                      required
                      {...bounds(k)}
                      value={v}
                      onChange={(e) => edit(k, e.target.value)}
                    />
                  )}
                </label>
              )
            })}
          </div>
        </section>
      ))}
    </form>
  )
}
