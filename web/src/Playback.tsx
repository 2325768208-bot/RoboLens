import { tr, isEnglish, diagnostic } from './i18n'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import {
  Maximize2,
  Minimize2,
  Pause,
  Play,
  ChevronLeft,
  ChevronRight,
  SkipBack,
  SkipForward,
} from 'lucide-react'
import { api, fmt, type Issue, type Workspace } from './core'

type Camera = {
  name: string
  depth: boolean
  offset: number | null
  error: string | null
  images: (string | null)[]
}
type Batch = { views?: Camera[]; error?: string }
const size = 24
type Props = {
  actions?: ReactNode
  selected?: Issue
  w: Workspace
  id: number
  frame: number
  last: number
  seek: (i: number) => void
  playing: boolean
  play: (b: boolean) => void
}

export function Playback({ actions, selected, w, id, frame, last, seek, playing, play }: Props) {
  const { fps, cameras } = w.report.dataset
  const [focus, setFocus] = useState<string>()
  const [loop, setLoop] = useState(false)
  const padding = Math.round(0.5 * fps)
  const from = Math.max(0, (selected?.start ?? 0) - padding)
  const to = Math.min(last, (selected?.end ?? selected?.start ?? last) + padding)
  const [speed, setSpeed] = useState(1)
  const [chunks, setChunks] = useState<Record<number, Batch>>({})
  const start = Math.floor(frame / size) * size
  const chunk = chunks[start]
  const next = start + size
  const need = !chunk ? start : next <= last && !chunks[next] ? next : null
  useEffect(() => {
    if (!cameras.length || need === null) return
    const controller = new AbortController()
    function receive(data: Batch) {
      if (controller.signal.aborted || need === null) return
      setChunks((old) => ({
        ...Object.fromEntries(Object.entries(old).filter(([i]) => Math.abs(+i - start) <= size)),
        [need]: data,
      }))
    }
    api<Camera[]>('clip/' + w.id + '/' + id + '/' + need, undefined, controller.signal)
      .then((views) => receive({ views }))
      .catch((e) => receive({ error: e.message }))
    return () => controller.abort()
  }, [need, cameras.length, w.id, id])
  const waiting = !!cameras.length && !chunk
  const current = useRef(frame)
  current.current = frame
  useEffect(() => {
    if (!playing) {
      setLoop(false)
      return
    }
    if (waiting) return
    const lower = loop ? from : 0
    const upper = loop ? to : last
    const initial = Math.max(lower, Math.min(upper, current.current))
    // Use the animation timeline throughout. Its first timestamp can predate the click.
    let t0: number | undefined
    let request = 0
    function tick(now: number) {
      t0 ??= now
      const elapsed = Math.max(0, now - t0)
      const target = initial + Math.floor((elapsed * fps * speed) / 1000)
      const i = loop ? from + ((target - from) % (to - from + 1)) : Math.min(last, target)
      if (i !== current.current) seek(i)
      if (!loop && i >= last) play(false)
      else request = requestAnimationFrame(tick)
    }
    request = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(request)
  }, [playing, waiting, speed, fps, last, seek, play, loop, from, to])
  function jump(i: number) {
    play(false)
    seek(Math.max(0, Math.min(last, i)))
  }
  function toggle() {
    if (!playing && frame === last) seek(0)
    play(!playing)
  }
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (
        document.querySelector('dialog[open]') ||
        e.altKey ||
        e.metaKey ||
        e.ctrlKey ||
        (e.target as HTMLElement).closest('input,textarea,select,button')
      )
        return
      if (e.code === 'Space') toggle()
      else if (e.key === 'ArrowLeft') jump(frame - 1)
      else if (e.key === 'ArrowRight') jump(frame + 1)
      else return
      e.preventDefault()
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  })
  return (
    <>
      {!!cameras.length && (
        <div className={'cameraGrid' + (focus ? ' focused' : '')}>
          {cameras.map((name, i) => {
            if (focus && focus !== name) return null
            const toggleFocus = () => setFocus(focus ? undefined : name)
            const label = (focus ? tr('还原画面') : tr('放大画面')) + ' · ' + name
            const view = chunk?.views?.[i],
              image = view?.images[frame - start]
            return (
              <figure key={name} className={selected?.camera === name ? 'reviewCamera' : undefined}>
                <div onDoubleClick={toggleFocus}>
                  {image ? (
                    <img
                      alt={name + tr(' 第 ') + frame + (isEnglish() ? '' : tr(' 帧'))}
                      src={'data:image/jpeg;base64,' + image}
                    />
                  ) : (
                    <span>
                      {(chunk?.error && diagnostic(chunk.error)) ||
                        (view?.error && diagnostic(view.error)) ||
                        (waiting ? tr('读取画面…') : tr('该帧无对应画面'))}
                    </span>
                  )}
                </div>
                <figcaption>
                  <span className="ellipsis" title={name}>
                    {selected?.camera === name && <strong>{tr('复核 ·')} </strong>}
                    {name.replace(/^observation\.images?\.?/, '') || name}
                    {view?.depth ? tr(' · 深度预览') : ''}
                    {view?.offset != null && view.offset !== 0
                      ? tr(' · 起点 ') + fmt(view.offset) + ' s'
                      : ''}
                  </span>
                  <button
                    className="plain"
                    title={label}
                    aria-label={label}
                    aria-pressed={!!focus}
                    onClick={toggleFocus}
                  >
                    {focus ? <Minimize2 /> : <Maximize2 />}
                  </button>
                </figcaption>
              </figure>
            )
          })}
        </div>
      )}
      <div className="playbar">
        <div className="inline transport">
          <button title={tr('首帧')} aria-label={tr('首帧')} disabled={!frame} onClick={() => jump(0)}>
            <SkipBack />
          </button>
          <button
            title={tr('上一帧')}
            aria-label={tr('上一帧')}
            disabled={!frame}
            onClick={() => jump(frame - 1)}
          >
            <ChevronLeft />
          </button>
          <button
            className="primary"
            title={playing ? tr('暂停') : tr('播放')}
            aria-label={playing ? tr('暂停') : tr('播放')}
            onClick={toggle}
          >
            {playing ? <Pause /> : <Play />}
          </button>
          <button
            title={tr('下一帧')}
            aria-label={tr('下一帧')}
            disabled={frame === last}
            onClick={() => jump(frame + 1)}
          >
            <ChevronRight />
          </button>
          <button
            title={tr('末帧')}
            aria-label={tr('末帧')}
            disabled={frame === last}
            onClick={() => jump(last)}
          >
            <SkipForward />
          </button>
          <select aria-label={tr('播放速度')} value={speed} onChange={(e) => setSpeed(+e.target.value)}>
            {[0.25, 0.5, 1, 1.5, 2].map((s) => (
              <option key={s} value={s}>
                {s}×
              </option>
            ))}
          </select>
          {selected?.start != null && selected.start <= last && from < to && (
            <button
              aria-pressed={loop}
              title={tr('第 ') + from + '–' + to + tr(' 帧，包含前后约半秒')}
              onClick={() => {
                if (!loop) seek(from)
                setLoop(!loop)
                play(!loop)
              }}
            >
              {loop ? tr('停止循环') : tr('循环复核')} · {from}–{to}
            </button>
          )}
        </div>
        {actions}
      </div>
      <div className="inline slider">
        <div className="scrub">
          {selected?.start != null && selected.start <= last && (
            <span
              className={selected.error ? 'fault' : ''}
              style={{
                left: (100 * selected.start) / (last + 1) + '%',
                width:
                  (100 * (Math.min(last, selected.end ?? selected.start) - selected.start + 1)) /
                    (last + 1) +
                  '%',
              }}
            />
          )}
          <input
            aria-label={tr('当前帧')}
            type="range"
            min="0"
            max={last}
            value={frame}
            onChange={(e) => jump(+e.target.value)}
          />
        </div>
        <span className="mono">
          {frame} / {last}
        </span>
      </div>
    </>
  )
}
