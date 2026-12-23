import { tr, isEnglish } from './i18n'
import { Trim, Editor, Remove } from './Editing'
import { Review } from './Review'
import { Playback } from './Playback'
import { useContext, useEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, Scissors, Minus, Plus, RotateCcw } from 'lucide-react'
import { api, epName, fmt, rules, unchecked, type ViewProps, type Series, type Issue } from './core'
import { Badge } from './Tables'

const colors = [
  '#6456d9',
  '#238e98',
  '#eb8436',
  '#9658d0',
  '#de5978',
  '#398598',
  '#7e8f30',
  '#334f78',
  '#d09800',
  '#795644',
  '#e56aab',
  '#6e62fa',
  '#28b4c2',
  '#9d4348',
]
const keyName = (k: string) => (k === 'action' ? tr('动作指令') : tr('观测状态'))
function Plot({
  data,
  selected,
  w,
  id,
  onReview,
}: {
  data: Series
  selected?: Issue
  w: ViewProps['w']
  id: number
  onReview: ViewProps['onReview']
}) {
  const [playing, setPlaying] = useState(false)
  const [signal, setSignal] = useState(Object.keys(data.values)[0])
  const [hidden, setHidden] = useState<number[]>([])
  const [zoom, setZoom] = useState(1)
  const [frame, setFrame] = useState(Math.min(selected?.start ?? 0, data.times.length - 1))
  const [hover, setHover] = useState<number | null>(null)
  const [trim, setTrim] = useState(false)
  const { edits } = useContext(Editor)
  const edit = edits[id]
  const [{ width, height }, setBounds] = useState({ width: 600, height: 240 })
  const container = useRef<HTMLDivElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const rows = data.values[signal],
    channels = data.labels[signal]
  const n = rows.length,
    last = n - 1,
    span = Math.min(last, Math.max(6, Math.ceil(last / zoom)))
  const left = Math.min(last - span, Math.max(0, frame - Math.floor(span / 2))),
    right = left + span
  const cursor = playing ? frame : (hover ?? frame)
  useEffect(() => {
    const observer = new ResizeObserver((entries) =>
      setBounds({
        width: Math.max(160, entries[0].contentRect.width),
        height: Math.max(140, entries[0].contentRect.height),
      }),
    )
    observer.observe(container.current!)
    return () => observer.disconnect()
  }, [])
  useEffect(() => {
    const c = canvas.current!,
      ctx = c.getContext('2d')!
    const scale = (window.devicePixelRatio || 1) * (c.getBoundingClientRect().width / width || 1),
      h = height,
      x0 = 62,
      y0 = 14,
      ph = h - y0 - 30,
      pw = width - x0 - 20
    c.width = width * scale
    c.height = h * scale
    ctx.scale(scale, scale)
    let low = Infinity,
      high = -Infinity
    const active = channels.map((_, i) => i).filter((i) => !hidden.includes(i))
    for (let j = left; j <= right; j++)
      for (const k of active) {
        const v = rows[j][k]
        if (v != null) {
          low = Math.min(low, v)
          high = Math.max(high, v)
        }
      }
    if (!Number.isFinite(low)) {
      low = -1
      high = 1
    }
    const pad = (high - low) * 0.07 || 1
    low -= pad
    high += pad
    const x = (j: number) => x0 + (pw * (j - left)) / (span || 1)
    const y = (v: number) => y0 + ph * (1 - (v - low) / (high - low))
    ctx.font = '11px system-ui'
    ctx.fillStyle = '#696975'
    ctx.strokeStyle = '#e9e9ee'
    ctx.lineWidth = 1
    for (let t = 0; t <= 5; t++) {
      const yy = y0 + (t * ph) / 5
      ctx.textAlign = 'right'
      ctx.fillText(
        Number((high - ((high - low) * t) / 5).toPrecision(4)).toString(),
        x0 - 10,
        yy + 4,
        52,
      )
      ctx.beginPath()
      ctx.moveTo(x0, yy)
      ctx.lineTo(x0 + pw, yy)
      ctx.stroke()
    }
    const ticks = Math.max(1, Math.min(span, Math.floor(pw / 65)))
    ctx.textAlign = 'center'
    for (let j = 0; j <= ticks; j++) {
      const f = left + Math.round((j * span) / ticks)
      ctx.fillText(String(f), x(f), h - 9)
    }
    ctx.save()
    ctx.beginPath()
    ctx.rect(x0 - 1, y0 - 4, pw + 2, ph + 8)
    ctx.clip()
    if (selected?.start != null) {
      ctx.fillStyle = selected.error ? '#f75c5c26' : '#ffa4112e'
      ctx.fillRect(
        x(selected.start) - 2,
        y0,
        x(selected.end ?? selected.start) - x(selected.start) + 4,
        ph,
      )
    }
    for (const k of active) {
      const bold = signal === 'action' && selected?.channel === k
      ctx.strokeStyle = colors[k % colors.length]
      ctx.lineWidth = bold ? 3 : 1.75
      ctx.lineJoin = 'round'
      ctx.beginPath()
      let pen = false
      for (let j = left; j <= right; j++) {
        const v = rows[j][k]
        if (v == null) {
          pen = false
          continue
        }
        if (pen) ctx.lineTo(x(j), y(v))
        else ctx.moveTo(x(j), y(v))
        pen = true
      }
      ctx.stroke()
    }
    ctx.strokeStyle = '#4b5d6e'
    ctx.lineWidth = 1
    ctx.setLineDash([4, 3])
    ctx.beginPath()
    ctx.moveTo(x(cursor), y0)
    ctx.lineTo(x(cursor), y0 + ph)
    ctx.stroke()
    ctx.setLineDash([])
    for (const k of active) {
      const v = rows[cursor][k]
      if (v == null) continue
      ctx.fillStyle = colors[k % colors.length]
      ctx.strokeStyle = '#fff'
      ctx.beginPath()
      ctx.arc(x(cursor), y(v), 3.5, 0, Math.PI * 2)
      ctx.fill()
      ctx.stroke()
    }
    ctx.restore()
  }, [cursor, rows, channels, hidden, left, right, span, width, height, signal, selected])
  function at(ev: React.MouseEvent<HTMLCanvasElement>) {
    const rect = ev.currentTarget.getBoundingClientRect()
    const x = ((ev.clientX - rect.left) * width) / rect.width
    return Math.min(right, Math.max(left, left + Math.round(((x - 62) * span) / (width - 82))))
  }
  return (
    <section className="plotPanel">
      <Playback
        actions={
          <div className="editTools inline">
            {edit?.delete ? (
              <small>{tr('待删除')}</small>
            ) : (
              <button aria-controls="trimRange" aria-expanded={trim} onClick={() => setTrim(!trim)}>
                <Scissors />
                {trim
                  ? tr('收起裁剪')
                  : edit
                    ? tr('裁剪 · ') + edit.first + '–' + edit.last
                    : tr('裁剪')}
              </button>
            )}
            <Remove id={id} total={w.report.episodes.length} />
          </div>
        }
        selected={selected}
        w={w}
        id={id}
        frame={frame}
        last={last}
        seek={setFrame}
        playing={playing}
        play={setPlaying}
      />
      <div id="trimRange" hidden={!trim || !!edit?.delete}>
        <Trim
          ep={w.report.episodes.find((e) => e.episode_index === id)!}
          frame={frame}
          fps={w.report.dataset.fps}
          seek={(i) => {
            setPlaying(false)
            setFrame(i)
          }}
        />
      </div>
      <div className="signalBar">
        <div className="segments">
          {Object.keys(data.values).map((k) => (
            <button
              key={k}
              aria-pressed={k === signal}
              className={k === signal ? 'on' : ''}
              onClick={() => {
                setSignal(k)
                setHidden([])
              }}
            >
              {keyName(k)}
            </button>
          ))}
        </div>
        <div className="readout">
          {cursor !== frame ? tr('悬停 · ') : ''}
          {tr('第')} <b>{cursor}</b> {isEnglish() ? '·' : tr('帧 ·')} {fmt(data.times[cursor])} s
        </div>
        <div className="inline zoom">
          <button
            aria-label={tr('缩小')}
            title={tr('缩小')}
            disabled={zoom === 1}
            onClick={() => setZoom(zoom / 2)}
          >
            <Minus />
          </button>
          <span>{zoom}×</span>
          <button
            aria-label={tr('放大')}
            title={tr('放大')}
            disabled={span <= 6}
            onClick={() => setZoom(zoom * 2)}
          >
            <Plus />
          </button>
          <button
            aria-label={tr('重置视图')}
            title={tr('重置视图')}
            onClick={() => {
              setZoom(1)
              setHidden([])
            }}
          >
            <RotateCcw />
          </button>
        </div>
      </div>
      <div className="chartLayout">
        <div ref={container} className="canvasWrap">
          <canvas
            ref={canvas}
            aria-label={keyName(signal) + tr('曲线')}
            onMouseMove={(e) => setHover(at(e))}
            onMouseLeave={() => setHover(null)}
            onClick={(e) => {
              setPlaying(false)
              setFrame(at(e))
              setHover(null)
            }}
          />
        </div>
        <div className="channels">
          <div className="channelLabel">
            {tr('通道')}
            <span>{tr('原始值')}</span>
          </div>
          {channels.map((name, i) => (
            <button
              key={i}
              title={name}
              aria-pressed={!hidden.includes(i)}
              className={
                hidden.includes(i)
                  ? 'off'
                  : selected?.channel === i && signal === 'action'
                    ? 'focus'
                    : ''
              }
              onClick={() =>
                setHidden(
                  hidden.includes(i)
                    ? hidden.filter((k) => k !== i)
                    : hidden.length === channels.length - 1
                      ? hidden
                      : [...hidden, i],
                )
              }
            >
              <i className="dot" style={{ color: colors[i % colors.length] }} />
              <span className="ellipsis">{name}</span>
              <b>{fmt(rows[cursor][i])}</b>
            </button>
          ))}
        </div>
      </div>
      <Review
        w={w}
        id={id}
        last={last}
        frame={frame}
        seek={(i) => {
          setPlaying(false)
          setFrame(i)
        }}
        selected={selected}
        onReview={onReview}
      />
    </section>
  )
}

// A corrupt Parquet index prevents a trustworthy curve, but not MP4-only review.
function WithoutCurve({
  w,
  id,
  selected,
  onReview,
}: {
  w: ViewProps['w']
  id: number
  selected?: Issue
  onReview: ViewProps['onReview']
}) {
  const last = Math.max(0, w.episodeLengths[id] - 1)
  const [frame, setFrame] = useState(Math.min(selected?.start ?? 0, last))
  const [playing, setPlaying] = useState(false)
  return (
    <section className="fallback">
      {!!w.report.dataset.cameras.length && (
        <>
          <p className="muted">{tr('仅按视频时间窗与声明帧数定位，未与数据行对齐。')}</p>
          <Playback
            selected={selected}
            w={w}
            id={id}
            frame={frame}
            last={last}
            seek={setFrame}
            playing={playing}
            play={setPlaying}
          />
        </>
      )}
      <Review
        w={w}
        id={id}
        last={last}
        frame={frame}
        seek={(i) => {
          setPlaying(false)
          setFrame(i)
        }}
        selected={selected}
        onReview={onReview}
      />
    </section>
  )
}
export function Trajectory({
  w,
  r,
  inspect,
  go,
  id,
  focusId,
  onReview,
  selected,
}: ViewProps & { id: number; focusId: number; selected?: Issue }) {
  const [data, setData] = useState<Series>(),
    [error, setError] = useState('')
  const list = w.report.episodes
  const i = list.findIndex((e) => e.episode_index === id),
    ep = list[i]
  const events = r.byEp.get(id) ?? []
  const next = r.queue.find(
    (e) =>
      !selected ||
      e.ep !== id ||
      e.rule !== selected.rule ||
      e.start !== selected.start ||
      e.end !== selected.end ||
      e.evidence !== selected.evidence,
  )
  useEffect(() => {
    if (!ep) return
    const controller = new AbortController()
    api<Series>('frames/' + w.id + '/' + id, undefined, controller.signal)
      .then(setData)
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message)
      })
    return () => controller.abort()
  }, [id, ep?.episode_index, w.id])
  if (!ep) return <div className="panel blank">{tr('暂无可查看的示教')}</div>
  return (
    <div className="studio">
      <div className="episodeHeading">
        <h1 className="srOnly">{tr('轨迹分析')}</h1>
        <div className="inline">
          <button
            aria-label={tr('上一条')}
            title={tr('上一条')}
            disabled={!i}
            onClick={() => inspect(list[i - 1].episode_index)}
          >
            <ChevronLeft />
          </button>
          <select aria-label={tr('切换示教')} value={id} onChange={(e) => inspect(+e.target.value)}>
            {list.map((l) => (
              <option key={l.episode_index} value={l.episode_index}>
                {epName(l.episode_index)}
              </option>
            ))}
          </select>
          <button
            aria-label={tr('下一条')}
            title={tr('下一条')}
            disabled={i === list.length - 1}
            onClick={() => inspect(list[i + 1].episode_index)}
          >
            <ChevronRight />
          </button>
        </div>
        <Badge s={r.status.get(id)!} />
        <span className="taskLabel" title={w.episodeTasks[id]?.join(' / ')}>
          {w.episodeTasks[id]?.join(' / ')}
        </span>
        <span className="episodeTime">
          {ep.frames} {tr('帧 ·')} {ep.nominal_duration_s.toFixed(2)} s
        </span>
      </div>
      {ep.source && (
        <div className="runOrigin">
          {tr('来源 ·')} {ep.source} · {epName(ep.source_episode!)}
        </div>
      )}
      {selected && (
        <div className={'notice selectedIssue ' + (selected.error ? 'danger' : '')}>
          <div>
            <b>
              {rules[selected.rule] ?? selected.rule} · {selected.rule}
            </b>
            　
            {selected.start != null ? tr('第 ') + selected.start + '–' + selected.end + tr(' 帧　') : ''}
            {selected.evidence}
            {(selected.where || selected.detail) && (
              <details>
                <summary>{tr('检测说明')}</summary>
                {selected.where} {selected.detail}
              </details>
            )}
          </div>
          <button
            className="jumpReview"
            onClick={() => {
              const box = document.querySelector<HTMLDetailsElement>('.reviewBox')
              if (!box) return
              box.open = true
              box.querySelector('select')?.focus({ preventScroll: true })
              box.scrollIntoView({ block: 'nearest' })
            }}
          >
            {tr('人工复核')}
          </button>
        </div>
      )}
      {error ? (
        <div className="notice danger" role="alert">
          {error}
        </div>
      ) : data ? (
        <Plot onReview={onReview} w={w} id={id} key={focusId} data={data} selected={selected} />
      ) : (
        <div className="blank panel">{tr('正在读取曲线…')}</div>
      )}
      {error && <WithoutCurve key={focusId} w={w} id={id} selected={selected} onReview={onReview} />}
      {next && (
        <div className="nextIssue">
          <button onClick={() => inspect(next.ep!, next)}>
            {tr('下一项未复核 ·')} {epName(next.ep!)} · {rules[next.rule] ?? next.rule}
            <ChevronRight />
          </button>
        </div>
      )}
      <section className="eventList">
        <div className="between">
          <h3>
            {tr('本条示教事件')} <small>{events.length}</small>
          </h3>
          <button className="textBtn" onClick={() => go('issues')}>
            {tr('异常中心')}
          </button>
        </div>
        {events.map((e, j) => (
          <button key={j} className="eventLine" onClick={() => inspect(id, e)}>
            <Badge s={e.error ? 'error' : 'review'} />
            <b>{rules[e.rule]}</b>
            <span>
              {e.start == null
                ? '—'
                : tr('第 ') + e.start + '–' + e.end + (isEnglish() ? '' : tr(' 帧'))}
            </span>
            <span>{e.evidence}</span>
            <ChevronRight />
          </button>
        ))}
        {!events.length && <p className="muted">{tr('暂无可定位事件')}</p>}
        {ep.unchecked.length > 0 && (
          <div className="note">
            {tr('未检查 ·')} {ep.unchecked.map(unchecked).join(' / ')}
          </div>
        )}
      </section>
    </div>
  )
}
