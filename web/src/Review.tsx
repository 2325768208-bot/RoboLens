import { tr } from './i18n'
import { useState } from 'react'
import { api, decisions, type Issue, type Mark, type ViewProps } from './core'

type Props = {
  w: ViewProps['w']
  id: number
  frame: number
  last: number
  seek: (f: number) => void
  selected?: Issue
  onReview: ViewProps['onReview']
}
export function Review({ w, id, frame, last, seek, selected, onReview }: Props) {
  const items = w.report.reviews.filter((m) => m.episode === id)
  const [segment, setSegment] = useState(selected?.start != null && selected.start <= last)
  const [start, setStart] = useState(Math.min(selected?.start ?? 0, last))
  const [end, setEnd] = useState(Math.min(selected?.end ?? last, last))
  const active = items.find(
    (m) => m.start === (segment ? start : null) && m.end === (segment ? end : null),
  )
  type Draft = Pick<Mark, 'decision' | 'note'>
  const [drafts, setDrafts] = useState<Partial<Record<'episode' | 'segment', Draft>>>({})
  const scope = segment ? 'segment' : 'episode'
  const draft = drafts[scope] ?? active ?? { decision: 'review', note: '' }
  function change(fields: Partial<Draft>) {
    setDrafts((prev) => ({ ...prev, [scope]: { ...draft, ...fields } }))
    setSaved(false)
  }
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  async function submit(decision: string, note: string) {
    setBusy(true)
    setSaved(false)
    setError('')
    try {
      const data = await api<Mark[]>('review/' + w.id, {
        episode: id,
        start: segment ? start : null,
        end: segment ? end : null,
        decision,
        note,
      })
      onReview(w.id, data)
      setDrafts((prev) => ({ ...prev, [scope]: undefined }))
      setSaved(true)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  function edit(m: Mark) {
    setDrafts((prev) => ({ ...prev, [m.start == null ? 'episode' : 'segment']: undefined }))
    setSegment(m.start != null)
    if (m.start != null && m.end != null) {
      setStart(m.start)
      setEnd(m.end)
      seek(m.start)
    }
    setSaved(false)
    setError('')
  }
  return (
    <details className="reviewBox" open={!!selected || items.length > 0 || !!drafts[scope] || saved}>
      <summary>
        {tr('人工复核')}{' '}
        <small>{items.length ? items.length + tr(' 条标记', items.length) : tr('仅保存在本机')}</small>
      </summary>
      <fieldset disabled={busy}>
        <div className="inline">
          <select
            aria-label={tr('复核范围')}
            value={segment ? 'segment' : 'episode'}
            onChange={(e) => {
              setSegment(e.target.value === 'segment')
              setSaved(false)
            }}
          >
            <option value="episode">{tr('整条示教')}</option>
            <option value="segment">{tr('指定片段')}</option>
          </select>
          {segment && (
            <>
              <input
                type="number"
                aria-label={tr('起始帧')}
                min={0}
                max={last}
                value={start}
                onChange={(e) => {
                  setStart(+e.target.value)
                  setSaved(false)
                }}
              />
              <button
                onClick={() => {
                  setStart(frame)
                  setSaved(false)
                }}
              >
                {tr('设为起点')}
              </button>
              <input
                type="number"
                aria-label={tr('结束帧')}
                min={0}
                max={last}
                value={end}
                onChange={(e) => {
                  setEnd(+e.target.value)
                  setSaved(false)
                }}
              />
              <button
                onClick={() => {
                  setEnd(frame)
                  setSaved(false)
                }}
              >
                {tr('设为终点')}
              </button>
            </>
          )}
        </div>
        <form
          className="inline"
          onChange={() => setSaved(false)}
          onSubmit={(e) => {
            e.preventDefault()
            const values = new FormData(e.currentTarget)
            submit(String(values.get('decision')), String(values.get('note')))
          }}
        >
          <select
            aria-label={tr('复核决定')}
            name="decision"
            value={draft.decision}
            onChange={(e) => change({ decision: e.target.value as Mark['decision'] })}
          >
            {Object.entries(decisions).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
          <input
            name="note"
            aria-label={tr('复核备注')}
            placeholder={tr('复核备注（可选）')}
            maxLength={2000}
            value={draft.note}
            onChange={(e) => change({ note: e.target.value })}
          />
          <button
            className="primary"
            disabled={busy || (segment && (start > end || start < 0 || end > last))}
          >
            {tr('保存复核')}
          </button>
          {active && (
            <button type="button" disabled={busy} onClick={() => submit('remove', '')}>
              {tr('撤销标记')}
            </button>
          )}
          {saved && <span>{tr('已保存')}</span>}
          {drafts[scope] && <small>{tr('未保存')}</small>}
        </form>
      </fieldset>
      {error && <div role="alert">{error}</div>}
      {items.map((m) => (
        <button className="textBtn" key={m.start + '-' + m.end} onClick={() => edit(m)}>
          {m.start == null ? tr('整条示教') : m.start + '–' + m.end + tr(' 帧')} ·{' '}
          {decisions[m.decision]}　{m.note}
        </button>
      ))}
    </details>
  )
}
