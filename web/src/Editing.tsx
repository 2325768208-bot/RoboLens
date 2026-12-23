import { tr, isEnglish } from './i18n'
import { createContext, useContext, useState, useEffect, useRef } from 'react'
import { Trash2, Undo2 } from 'lucide-react'
import { api, epName, num, type Workspace, type Episode } from './core'

export type Edit =
  { episode: number; delete: true } | { episode: number; delete: false; first: number; last: number }
export type Edits = Record<number, Edit>
export const Editor = createContext<{ edits: Edits; change: (id: number, edit?: Edit) => void }>({
  edits: {},
  change: () => {},
})

export function Remove({ id, total }: { id: number; total: number }) {
  const { edits, change } = useContext(Editor)
  const edit = edits[id]
  const last = Object.values(edits).filter((x) => x.delete).length + 1 >= total
  if (edit?.delete)
    return (
      <button className="textBtn" onClick={() => change(id)}>
        <Undo2 />
        {tr('撤销删除')}
      </button>
    )
  return (
    <button
      className="textBtn deleteBtn"
      disabled={last}
      title={last ? tr('至少保留一条示教') : tr('从新副本删除此示教，可撤销')}
      onClick={() => {
        if (!edit || window.confirm(tr('删除整条会替换已选的裁剪范围，继续吗？')))
          change(id, { episode: id, delete: true })
      }}
    >
      <Trash2 />
      {tr('删除')}
    </button>
  )
}

export function Trim({
  ep,
  frame,
  seek,
  fps,
}: {
  ep: Episode
  frame: number
  seek: (n: number) => void
  fps: number
}) {
  const { edits, change } = useContext(Editor)
  const id = ep.episode_index,
    edit = edits[id],
    last = ep.frames - 1
  const [first, setFirst] = useState(String(edit && !edit.delete ? edit.first : 0))
  const [end, setEnd] = useState(String(edit && !edit.delete ? edit.last : last))
  useEffect(() => {
    if (!edit) {
      setFirst('0')
      setEnd(String(last))
    }
  }, [edit, last])
  const a = Number(first),
    b = Number(end)
  const valid =
    first !== '' &&
    end !== '' &&
    Number.isInteger(a) &&
    Number.isInteger(b) &&
    a >= 0 &&
    a <= b &&
    b <= last
  const hold = ep.trailing_hold
  function reset() {
    setFirst('0')
    setEnd(String(last))
    change(id)
  }
  return (
    <div className="trimPanel" role="group" aria-label={tr('裁剪示教')}>
      {!edit?.delete && (
        <>
          <div className="inline">
            <label>
              {tr('保留第')}{' '}
              <input
                type="number"
                aria-label={tr('保留起始帧')}
                min={0}
                max={last}
                value={first}
                onChange={(e) => setFirst(e.target.value)}
              />
            </label>
            <button onClick={() => setFirst(String(frame))}>{tr('从当前帧开始')}</button>
            <label>
              {tr('至')}{' '}
              <input
                type="number"
                aria-label={tr('保留结束帧')}
                min={0}
                max={last}
                value={end}
                onChange={(e) => setEnd(e.target.value)}
              />{' '}
              {!isEnglish() && tr('帧')}
            </label>
            <button onClick={() => setEnd(String(frame))}>{tr('到当前帧结束')}</button>
            {hold && (
              <button
                title={tr('保留末尾保持动作的第一帧')}
                onClick={() => {
                  setEnd(String(hold.start))
                  seek(hold.start)
                }}
              >
                {tr('定位末尾低变化 ·')} {hold.span_s.toFixed(1)} s
              </button>
            )}
          </div>
          {valid && (
            <div className="trimTrack">
              <div
                style={{
                  marginLeft: (a / ep.frames) * 100 + '%',
                  width: ((b - a + 1) / ep.frames) * 100 + '%',
                }}
              />
              <i style={{ left: ((frame + 0.5) / ep.frames) * 100 + '%' }} />
            </div>
          )}
          <div className="between">
            {valid ? (
              <div className="inline">
                <small>
                  {tr('含首尾 · 保留')} {b - a + 1} {tr('帧（')}
                  {((b - a + 1) / fps).toFixed(2)} s{tr('）')}
                </small>
                <button className="textBtn" onClick={() => seek(a)}>
                  {tr('查看起点')}
                </button>
                <button className="textBtn" onClick={() => seek(b)}>
                  {tr('查看终点')}
                </button>
              </div>
            ) : (
              <span role="alert">
                {tr('请输入 0 至')} {last} {tr('内的有效帧区间')}
              </span>
            )}
            <div className="inline">
              {edit && (
                <button className="textBtn" onClick={reset}>
                  {tr('撤销裁剪')}
                </button>
              )}
              <button
                className="primary"
                disabled={
                  !valid || (edit && a === edit.first && b === edit.last) || (a === 0 && b === last)
                }
                onClick={() => change(id, { episode: id, delete: false, first: a, last: b })}
              >
                {edit && a === edit.first && b === edit.last
                  ? tr('已加入裁剪')
                  : edit
                    ? tr('更新裁剪')
                    : tr('加入裁剪')}
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  )
}

type Progress = {
  state: string
  done: number
  total: number
  error?: string
  path?: string
  episodes?: number
  frames?: number
}
export function ChangeBar({
  w,
  clear,
  open,
}: {
  w: Workspace
  clear: () => void
  open: (path: string) => void
}) {
  const { edits, change } = useContext(Editor)
  const all = Object.values(edits)
  const deleted = all.filter((e) => e.delete).length
  const kept = w.report.episodes.length - deleted
  const frames = w.report.episodes.reduce((sum, ep) => {
    const e = edits[ep.episode_index]
    return sum + (!e ? ep.frames : e.delete ? 0 : e.last - e.first + 1)
  }, 0)
  const dialog = useRef<HTMLDialogElement>(null)
  const [output, setOutput] = useState(w.path + '-clean')
  const [status, setStatus] = useState<Progress>()
  const [err, setErr] = useState('')
  const busy = status?.state === 'running'
  useEffect(() => {
    if (!all.length) return
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault()
      e.returnValue = true
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [all.length])
  async function save() {
    setErr('')
    setStatus({ state: 'running', done: 0, total: kept })
    try {
      const { job } = await api<{ job: string }>('clean/' + w.id, {
        output: output.trim(),
        changes: all,
      })
      while (true) {
        await new Promise((resolve) => setTimeout(resolve, 500))
        const p = await api<Progress>('clean/' + job)
        setStatus(p)
        if (p.state === 'failed') setErr(p.error || tr('导出失败'))
        if (p.state !== 'running') break
      }
    } catch (e) {
      setStatus(undefined)
      setErr((e as Error).message)
    }
  }
  if (!all.length) return null
  return (
    <>
      <section className="editBar between">
        <div>
          <b>
            {tr('待导出 · 删除')} {deleted} {tr('条，裁剪')} {all.length - deleted} {tr('条')}
          </b>
          <small>
            {tr('保留')} {kept} {tr('条 ·')} {num(frames)} {tr('帧，源文件不变')}
          </small>
        </div>
        <div className="inline">
          <button
            className="textBtn"
            onClick={() => {
              if (all.length === 1 || window.confirm(tr('撤销所有待导出的编辑吗？'))) clear()
            }}
          >
            {tr('全部撤销')}
          </button>
          <button
            className="primary"
            onClick={() => {
              setStatus(undefined)
              setErr('')
              dialog.current?.showModal()
            }}
          >
            {tr('导出清理副本')}
          </button>
        </div>
      </section>
      <dialog
        ref={dialog}
        className="cleanDialog"
        aria-labelledby="cleanTitle"
        onCancel={(e) => {
          if (busy) e.preventDefault()
          else if (status?.state === 'complete') clear()
        }}
      >
        <div className="dialogBody">
          {status?.state === 'complete' ? (
            <>
              <h2 id="cleanTitle">{tr('副本已校验并保存')}</h2>
              <p>
                {status.episodes} {tr('条示教 ·')} {num(status.frames!)} {tr('帧')}
              </p>
              <p className="mono">{status.path}</p>
              <div className="dialogActions">
                <button onClick={clear}>{tr('返回原数据')}</button>
                <button className="primary" onClick={() => open(status.path!)}>
                  {tr('打开副本')}
                </button>
              </div>
            </>
          ) : (
            <>
              <h2 id="cleanTitle">{tr('确认导出清理副本')}</h2>
              <p>
                <b>
                  {tr('保留')} {kept} {tr('条 ·')} {num(frames)} {tr('帧')}
                </b>
                {' · '}
                {tr('删除')} {deleted} {tr('条 · 裁剪')} {all.length - deleted} {tr('条')}
              </p>
              <div className="changes">
                {all.map((e) => (
                  <div className="between" key={e.episode}>
                    <b>{epName(e.episode)}</b>
                    <span>
                      {e.delete
                        ? tr('删除整条')
                        : tr('保留第 ') + e.first + '–' + e.last + (isEnglish() ? '' : tr(' 帧'))}
                    </span>
                    <button className="textBtn" disabled={busy} onClick={() => change(e.episode)}>
                      {tr('撤销')}
                    </button>
                  </div>
                ))}
              </div>
              <label>
                {tr('副本目录（输入尚不存在的路径）')}
                <input
                  aria-label={tr('副本目录')}
                  disabled={busy}
                  value={output}
                  onChange={(e) => setOutput(e.target.value)}
                />
              </label>
              <small>
                {tr('仅执行清单中的编辑。原始目录不变，副本按原顺序重新编号。')}
                {w.report.dataset.cameras.length > 0 && tr('视频重编码和校验需要额外时间与空间。')}
                {all.some((e) => !e.delete) && tr('裁剪不会重算奖励或终止标记。')}
              </small>
              {busy && (
                <div role="status">
                  <progress value={status.done} max={status.total} />{' '}
                  {status.done === status.total ? tr('校验副本') : tr('正在导出')} · {status.done}/
                  {status.total} {tr('条')}
                </div>
              )}
              {err && (
                <p className="danger" role="alert">
                  {err}
                </p>
              )}
              <div className="dialogActions">
                <button disabled={busy} onClick={() => dialog.current?.close()}>
                  {tr('返回编辑')}
                </button>
                <button className="primary" disabled={busy || !output.trim() || !kept} onClick={save}>
                  {tr('确认生成副本')}
                </button>
              </div>
            </>
          )}
        </div>
      </dialog>
    </>
  )
}
