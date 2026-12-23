import { tr } from './i18n'
import { useEffect, type Dispatch, type SetStateAction } from 'react'
import { api, num, scanning, type Workspace, type ViewProps } from './core'

type Update = { scan: Workspace['scan']; report?: Workspace['report'] }

export function useVideoScan(
  w: Workspace | undefined,
  setW: Dispatch<SetStateAction<Workspace | undefined>>,
  pausePolling: boolean,
) {
  const id = w?.id
  const active = !!w && !pausePolling && scanning(w.scan)
  useEffect(() => {
    if (!id) return
    const close = () => {
      void api('close/' + id, {}).catch(() => {})
    }
    const unload = (event: PageTransitionEvent) => {
      if (!event.persisted) close()
    }
    window.addEventListener('pagehide', unload)
    return () => {
      window.removeEventListener('pagehide', unload)
      close()
    }
  }, [id])
  useEffect(() => {
    if (!id || !active) return
    const controller = new AbortController()
    let timer: number,
      failures = 0
    async function poll() {
      try {
        const { scan, report } = await api<Update>('scan/' + id, undefined, controller.signal)
        if (controller.signal.aborted) return
        failures = 0
        setW((old) =>
          old && old.id === id
            ? { ...old, scan, report: report ? { ...report, reviews: old.report.reviews } : old.report }
            : old,
        )
        if (!scanning(scan)) return
      } catch (err) {
        if (controller.signal.aborted) return
        if (++failures >= 3) {
          const error = tr('进度获取失败 · ') + (err as Error).message
          setW((old) =>
            old && old.id === id ? { ...old, scan: { ...old.scan, state: 'failed', error } } : old,
          )
          return
        }
      }
      timer = window.setTimeout(poll, failures ? 1500 : 450)
    }
    void poll()
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [id, active, setW])
}

export function VideoScan({
  w,
  scan: rerun,
  overview,
}: {
  w: Workspace
  scan: ViewProps['scan']
  overview: boolean
}) {
  const { scan } = w
  const video = w.report.coverage.video
  if (scan.state === 'none' || (!overview && scan.state === 'complete')) return null
  if (scanning(scan)) {
    const pct = Math.min(99, Math.floor((100 * scan.done) / Math.max(scan.total, 1)))
    return (
      <section className="panel padded videoScan">
        <div className="between">
          <b>{scan.state === 'queued' ? tr('等待视频检查') : tr('后台检查视频')}</b>
          <span>
            {num(scan.done)} / {num(scan.total)} {tr('相机帧')}　{pct}%
          </span>
        </div>
        <progress aria-label={tr('视频检查进度')} value={pct} max={100} />
        <p className="muted">{tr('暂列基础结果，视频检查完成后可导出。')}</p>
      </section>
    )
  }
  return (
    <section
      className={'between videoScan ' + (scan.state === 'complete' ? 'scanDone' : 'panel padded')}
    >
      <div>
        <b>
          {scan.state === 'failed'
            ? tr('视频检查失败')
            : scan.state === 'partial'
              ? tr('视频检查未完成')
              : tr('视频检查完成')}
        </b>
        {video &&
          ' · ' +
            video.checked +
            ' / ' +
            video.windows +
            tr(' 个相机时间窗 · 匹配 ') +
            num(video.matched_frames) +
            tr(' 帧')}
        {scan.error && <p role="alert">{scan.error}</p>}
        {video && video.depth_windows > 0 && <small> {tr('· 深度相机仅查解码和时间')}</small>}
      </div>
      <button className="textBtn" onClick={rerun}>
        {scan.state === 'complete' ? tr('重新检查视频') : tr('重试视频检查')}
      </button>
    </section>
  )
}
