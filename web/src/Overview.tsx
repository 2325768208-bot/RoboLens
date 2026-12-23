import { tr, isEnglish } from './i18n'
import { DurationThreshold } from './DurationThreshold'
import { VideoScan } from './VideoScan'
import { useState } from 'react'
import { ArrowRight, ChevronRight } from 'lucide-react'
import {
  scanning,
  videoIncomplete,
  duration,
  epName,
  labels,
  num,
  type Status,
  type ViewProps,
} from './core'
import { IssueTable } from './Tables'

function Durations(props: ViewProps) {
  const { w, r, inspect, go } = props
  const [hover, setHover] = useState<number>()
  const [offset, setOffset] = useState(0)
  const all = w.report.episodes
  const list = all.slice(offset, offset + 60)
  const max = Math.max(1, ...list.map((e) => e.nominal_duration_s))
  const unit = 10 ** Math.floor(Math.log10(max / 4))
  const step = ([1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].find((x) => x * unit >= max / 4) ?? 10) * unit
  const active = hover != null ? list[hover] : null
  const summary = r.durations
  const { long, short } = summary
  const compact = list.length <= 5
  return (
    <section className="durations">
      <div className="between sectionHead">
        <h2>
          {tr('示教时长')}
          {!compact && <small>{tr('秒')}</small>}
        </h2>
        <div className="inline">
          {summary.count > 0 && <DurationThreshold {...props} />}
          {all.length > 60 ? (
            <select
              aria-label={tr('示教分段')}
              value={offset}
              onChange={(e) => {
                setOffset(+e.target.value)
                setHover(undefined)
              }}
            >
              {Array.from({ length: Math.ceil(all.length / 60) }, (_, i) => (
                <option key={i} value={i * 60}>
                  {epName(all[i * 60].episode_index)} –{' '}
                  {all[Math.min(i * 60 + 59, all.length - 1)].episode_index}
                </option>
              ))}
            </select>
          ) : (
            <button className="textBtn" onClick={() => go('episodes')}>
              {tr('示教列表')}
              <ChevronRight />
            </button>
          )}
        </div>
      </div>
      {compact ? (
        <div className="plot few">
          {list.map((ep) => {
            const id = ep.episode_index
            return (
              <button
                key={id}
                onClick={() => inspect(id)}
                title={
                  num(ep.frames) +
                  tr(' 帧 · ') +
                  labels[r.status.get(id)!] +
                  (ep.duration_compare ? tr(' · 偏差 ') + ep.duration_compare.pct.toFixed(1) + '%' : '')
                }
                aria-label={
                  epName(id) +
                  ' · ' +
                  ep.nominal_duration_s.toFixed(2) +
                  tr(' 秒 · ') +
                  labels[r.status.get(id)!]
                }
              >
                <span className="mono">{epName(id)}</span>
                <span className="durationTrack">
                  <span
                    className={'bar ' + (ep.duration_compare?.direction ?? '')}
                    style={{ width: Math.max(0.5, (100 * ep.nominal_duration_s) / max) + '%' }}
                  />
                </span>
                <span>{ep.nominal_duration_s.toFixed(2)} s</span>
              </button>
            )
          })}
        </div>
      ) : (
        <div className="plot many">
          {[0, 1, 2, 3, 4].map((i) => (
            <div key={i} className="gridline" style={{ bottom: i * 25 + '%' }}>
              <span>{Number((i * step).toPrecision(4))}</span>
            </div>
          ))}
          <div className="bars">
            {list.map((ep, i) => {
              const id = ep.episode_index
              return (
                <button
                  key={id}
                  aria-label={
                    epName(id) +
                    ' · ' +
                    ep.nominal_duration_s.toFixed(2) +
                    tr(' 秒 · ') +
                    labels[r.status.get(id)!]
                  }
                  onFocus={() => setHover(i)}
                  onBlur={() => setHover(undefined)}
                  onMouseEnter={() => setHover(i)}
                  onMouseLeave={() => setHover(undefined)}
                  onClick={() => inspect(id)}
                >
                  <span
                    className={'bar ' + (ep.duration_compare?.direction ?? '')}
                    style={{ height: Math.max(1, (ep.nominal_duration_s / step) * 25) + '%' }}
                  />
                  {(i % Math.ceil(list.length / 6) === 0 ||
                    (i === list.length - 1 &&
                      list.length > 12 &&
                      i % Math.ceil(list.length / 6) > 3)) && (
                    <small>{String(id).padStart(3, '0')}</small>
                  )}
                </button>
              )
            })}
          </div>
          {summary.median != null && summary.count === all.length && summary.median <= step * 4 && (
            <div
              className="medianLine"
              aria-hidden="true"
              style={{ bottom: (summary.median / step) * 25 + '%' }}
            />
          )}
          {active && (
            <div
              className="chartTip"
              style={{
                left:
                  'clamp(min(50%, 110px), ' +
                  (((hover ?? 0) + 0.5) * 100) / list.length +
                  '%, max(50%, 100% - 110px))',
              }}
            >
              {epName(active.episode_index)} · {active.nominal_duration_s.toFixed(2)} s<br />
              {labels[r.status.get(active.episode_index)!]}
              {' · ' + active.frames + tr(' 帧')}
              {active.duration_compare && (
                <>
                  <br />
                  {tr('同任务中位时长')} {Number(active.duration_compare.median_s.toFixed(3))}{' '}
                  {tr('秒 · 偏差')} {active.duration_compare.pct > 0 ? '+' : ''}
                  {active.duration_compare.pct.toFixed(1)}%
                </>
              )}
            </div>
          )}
        </div>
      )}
      <div className="outliers" aria-live="polite">
        {!summary.count ? (
          <span>{r.durationUnavailable}</span>
        ) : (
          <>
            <span title={summary.rule}>{summary.caption}</span>
            {long ? (
              <button className="plain" onClick={() => go('episodes', 'long')}>
                <i className="dot long" />
                {summary.longLabel}{' '}
                <strong>
                  {num(long)} {tr('条')}
                </strong>
              </button>
            ) : (
              <span title={summary.longLabel}>{tr('过长 0 条')}</span>
            )}
            {short ? (
              <button className="plain" onClick={() => go('episodes', 'short')}>
                <i className="dot short" />
                {summary.shortLabel}{' '}
                <strong>
                  {num(short)} {tr('条')}
                </strong>
              </button>
            ) : (
              <span title={summary.shortLabel}>{tr('过短 0 条')}</span>
            )}
            {long + short ? (
              <button className="textBtn" onClick={() => go('episodes', 'outlier')}>
                {tr('查看并清理')}
              </button>
            ) : (
              <button className="textBtn" onClick={() => go('episodes', 'deviation')}>
                {tr('按偏差查看')}
              </button>
            )}
          </>
        )}
      </div>
    </section>
  )
}

function Distribution({ r, w, go }: ViewProps) {
  const total = w.report.episodes.length
  const incomplete =
    videoIncomplete(w.scan) ||
    w.report.coverage.unchecked.length > 0 ||
    r.counts.unknown > 0 ||
    (w.report.integrity.errors > 0 && r.counts.clear === total)
  const keys = (['clear', 'review', 'error', 'unknown'] as Status[]).filter(
    (k) => k !== 'unknown' || r.counts.unknown,
  )
  return (
    <section className="distribution">
      <div className="between sectionHead">
        <h2>{tr('示教检查结果')}</h2>
        <small className="coverageState" aria-live="polite">
          {incomplete
            ? scanning(w.scan)
              ? tr('检查中')
              : tr('检查未完成')
            : tr('共 ') + num(total) + tr(' 条', total)}
        </small>
      </div>
      <div className="stacked" aria-hidden="true">
        {keys
          .filter((k) => r.counts[k] > 0)
          .map((k) => (
            <i key={k} className={k} style={{ flex: r.counts[k] }} />
          ))}
      </div>
      <div className="legend">
        {keys.map((k) => {
          const n = r.counts[k]
          const pct = n === total ? 100 : Math.min(99.9, +((100 * n) / total).toFixed(1))
          return (
            <button key={k} onClick={() => go('episodes', k)}>
              <i className={'dot ' + k} />
              {labels[k]}
              <b>
                {num(n)} {!isEnglish() && tr('条')}
              </b>
              {!incomplete && <span>{pct}%</span>}
              <ChevronRight />
            </button>
          )
        })}
      </div>
    </section>
  )
}

export function Overview(props: ViewProps) {
  const { w, r, go } = props
  const { dataset: d, coverage: c, episodes, summary } = w.report
  const first = r.queue[0]
  const stats = [
    { title: tr('示教总数'), value: num(episodes.length), unit: tr('条') },
    { title: tr('已读帧数'), value: num(c.rows_read), unit: tr('帧') },
    { title: tr('标称时长'), value: duration(c.rows_read / d.fps), unit: '' },
    {
      title: tr('确认错误'),
      value: num(summary.total_errors),
      unit: tr('项'),
      tone: summary.total_errors ? 'bad' : '',
    },
    {
      title: scanning(w.scan) ? tr('待复核事件（暂计）') : tr('待复核事件'),
      value: num(summary.review_events),
      unit: tr('项'),
      tone: summary.review_events ? 'warn' : '',
    },
  ]
  const top = [...r.details.filter((e) => !r.resolved.has(e)), ...r.resolved.keys()].slice(0, 5)
  return (
    <div className="overview">
      <div className="datasetHeading">
        <div>
          <h1 title={w.path}>{w.name}</h1>
          <div className="datasetMeta">
            {w.sources && (
              <span>
                {tr('批量分析 ·')} {w.sources.length} {tr('个数据集')}
              </span>
            )}
            <span>LeRobot {d.codebase_version}</span>
            <span>{d.robot_type && d.robot_type !== 'unknown' ? d.robot_type : tr('未指定机器人')}</span>
            <span>{d.fps} FPS</span>
            <span>
              {d.cameras.length} {tr('个相机', d.cameras.length)}
            </span>
            <span>
              {d.shapes.action?.join(' × ') ?? tr('未知')} {tr('维动作')}
              {d.signal_sources.action === 'action.qpos' && ' · action.qpos'}
            </span>
          </div>
        </div>
        <button className="textBtn" onClick={() => go('explorer')}>
          {tr('数据集详情')} <ChevronRight />
        </button>
      </div>
      <VideoScan w={w} scan={props.scan} overview />
      <div className="stats">
        {stats.map(({ title, value, tone, unit }) => (
          <div key={title} className={'stat ' + (tone ?? '')}>
            <div>
              <span>{title}</span>
              <strong>
                {value}
                {!isEnglish() && <small>{unit}</small>}
              </strong>
            </div>
          </div>
        ))}
      </div>
      {episodes.length > 0 ? (
        <div className="summaryGrid">
          <Durations {...props} />
          <Distribution {...props} />
        </div>
      ) : (
        <section className="blank">{tr('没有可分析的示教，请检查元数据或打开其他目录。')}</section>
      )}
      <section className="priority">
        <div className="between">
          <h2>
            {tr('异常速览')}
            {first ? (
              <small>
                {num(r.queue.length)} {tr('项未复核')}
              </small>
            ) : r.resolved.size ? (
              <small>{tr('可定位事件已复核')}</small>
            ) : top.length > 0 ? (
              <small>{tr('数据集异常')}</small>
            ) : null}
          </h2>
          <div className="inline">
            <button className="textBtn" onClick={() => go('issues')}>
              {tr('查看全部')}
            </button>
            {first && (
              <button className="primary" onClick={() => props.inspect(first.ep!, first)}>
                {r.resolved.size ? tr('继续复核') : tr('开始复核')}
                <ArrowRight />
              </button>
            )}
          </div>
        </div>
        {top.length ? (
          <IssueTable {...props} list={top} />
        ) : (
          <div className="blank">
            {scanning(w.scan)
              ? tr('视频检查中，基础检查暂无异常')
              : videoIncomplete(w.scan) || r.counts.unknown || c.unchecked.length || !episodes.length
                ? tr('检查未完成')
                : tr('已检查范围内暂无异常')}
          </div>
        )}
      </section>
    </div>
  )
}

export function Explorer({ w, go }: ViewProps) {
  const { dataset: d, coverage, summary } = w.report
  const facts = {
    [tr('数据格式')]: 'LeRobot ' + d.codebase_version,
    [tr('机器人/机械臂')]: d.robot_type || tr('未知'),
    [tr('标称频率')]: d.fps + ' FPS',
    [tr('标称时长')]: duration(coverage.rows_read / d.fps) + tr('（已读帧数 ÷ 标称帧率）'),
    [tr('示教 · 读取 / 声明')]: w.report.episodes.length + ' / ' + d.total_episodes,
    [tr('帧数 · 读取 / 声明')]: coverage.rows_read + ' / ' + d.total_frames,
    [tr('分片 · 读取 / 引用')]: coverage.shards_read + ' / ' + d.shards,
    [tr('任务 · 读取 / 声明')]: Object.keys(w.tasks).length + ' / ' + d.total_tasks,
    [tr('匹配标称时间网格')]:
      (summary.clock_patterns.matches_nominal_grid ?? 0) +
      tr(' 条示教', summary.clock_patterns.matches_nominal_grid),
  }
  const [copy, setCopy] = useState<'复制路径' | '已复制' | '请手动复制'>('复制路径')
  async function copyPath() {
    try {
      await navigator.clipboard.writeText(w.path)
      setCopy('已复制')
    } catch {
      setCopy('请手动复制')
    }
  }
  const tasks = new Map<string, number>()
  for (const names of Object.values(w.episodeTasks)) {
    for (const task of new Set(names)) tasks.set(task, (tasks.get(task) ?? 0) + 1)
  }
  return (
    <div className="explorerView">
      <h1>{tr('数据集详情')}</h1>
      <div className="pathLine">
        <code>{w.path}</code>
        <button className="textBtn" onClick={copyPath} aria-live="polite">
          {tr(copy)}
        </button>
      </div>
      <div className="split">
        <section>
          <h2>{tr('基本信息')}</h2>
          {Object.entries(facts).map(([k, v]) => (
            <div key={k} className="fact">
              <span>{k}</span>
              <b>{v}</b>
            </div>
          ))}
        </section>
        <section>
          <h2>{tr('信号与相机')}</h2>
          {Object.entries(d.shapes).map(([k, v]) => (
            <div key={k} className="spec">
              <b>
                {d.signal_sources[k] ?? k} · {v.join(' × ')} {tr('维')}
              </b>
              <div className="chips">
                {w.labels[k]?.map((n, i) => (
                  <span key={i}>{n}</span>
                ))}
              </div>
            </div>
          ))}
          <div className="spec">
            <b>
              {tr('相机引用 ·')} {d.cameras.length}
            </b>
            {d.cameras.map((n) => (
              <p key={n}>{n}</p>
            ))}
          </div>
          <div className="cameraStatus">
            {w.scan.state === 'none'
              ? tr('无视频相机。')
              : w.scan.state === 'complete'
                ? tr('视频检查完成。')
                : scanning(w.scan)
                  ? tr('视频检查中。')
                  : tr('视频检查未完成。')}
            {tr('未测量硬件丢帧率。')}
          </div>
        </section>
      </div>
      <section className="tasks">
        <div className="between">
          <h2>{tr('任务分布')}</h2>
          <button className="textBtn" onClick={() => go('episodes')}>
            {tr('浏览示教')} <ArrowRight />
          </button>
        </div>
        {Object.entries(w.tasks).map(([id, t]) => (
          <div className="fact" key={id}>
            <span>
              #{id}　{t}
            </span>
            <b>
              {tasks.get(t) ?? 0} {tr('条', tasks.get(t))}
            </b>
          </div>
        ))}
        {!Object.keys(w.tasks).length && <p className="muted">{tr('暂无可读取的任务')}</p>}
      </section>
    </div>
  )
}
