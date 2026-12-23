import { tr, isEnglish } from './i18n'
import { DurationThreshold } from './DurationThreshold'
import { scanning } from './core'
import { Editor, Remove } from './Editing'
import { useContext, useRef, useState, useEffect } from 'react'
import { ChevronLeft, ChevronRight, Search } from 'lucide-react'
import { decisions, epName, labels, rules, num, type ViewProps, type Issue, type Status } from './core'

export const Badge = ({ s }: { s: Status }) => (
  <span className={'badge ' + s}>
    <i className="dot" />
    {labels[s]}
  </span>
)

export function IssueTable({ list, w, inspect, r }: ViewProps & { list: Issue[] }) {
  const [expanded, setExpanded] = useState<Issue>()
  if (!list.length)
    return (
      <div className="blank">
        {scanning(w.scan) ? tr('视频检查中，暂无匹配记录') : tr('没有匹配的异常')}
      </div>
    )
  return (
    <div className="scroll">
      <table className="issueTable">
        <thead>
          <tr>
            {[tr('示教编号'), tr('异常类型'), tr('帧区间'), tr('检测依据'), tr('状态'), ''].map((t) => (
              <th key={t}>{t}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {list.map((e, i) => {
            const canOpen = e.ep != null && w.episodeTasks[e.ep] != null
            const open = () =>
              canOpen ? inspect(e.ep!, e) : setExpanded(expanded === e ? undefined : e)
            return (
              <tr key={i} onClick={open}>
                <td>
                  <b className="mono">{e.ep == null ? tr('数据集') : epName(e.ep)}</b>
                </td>
                <td>{rules[e.rule] ?? e.rule}</td>
                <td className="mono">
                  {e.start == null ? '—' : e.start === e.end ? e.start : e.start + ' – ' + e.end}
                </td>
                <td className="evidence">
                  <div className="issueReason" title={e.evidence}>
                    {e.evidence}
                  </div>
                  {expanded === e && (
                    <small>
                      {e.rule} · {e.where} · {e.detail}
                    </small>
                  )}
                </td>
                <td>
                  <Badge s={e.error ? 'error' : 'review'} />
                  {r.resolved.has(e) && (
                    <small className="manual">
                      {tr('已标记 ·')} {decisions[r.resolved.get(e)!]}
                    </small>
                  )}
                </td>
                <td>
                  <button
                    className="textBtn"
                    onClick={(ev) => {
                      ev.stopPropagation()
                      open()
                    }}
                  >
                    {canOpen ? tr('定位') : expanded === e ? tr('收起') : tr('详情')}
                  </button>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

const pageSize = 12
function Pager({ total, page, set }: { total: number; page: number; set: (n: number) => void }) {
  const pages = Math.ceil(total / pageSize)
  return (
    <div className="pager">
      <span>
        {tr('共')} {num(total)} {!isEnglish() && tr('条')}
      </span>
      <button
        title={tr('上一页')}
        aria-label={tr('上一页')}
        disabled={!page}
        onClick={() => set(page - 1)}
      >
        <ChevronLeft />
      </button>
      {page + 1} / {pages || 1}
      <button
        title={tr('下一页')}
        aria-label={tr('下一页')}
        disabled={page + 1 >= pages}
        onClick={() => set(page + 1)}
      >
        <ChevronRight />
      </button>
    </div>
  )
}
function TaskName({ task }: { task: string }) {
  const ref = useRef<HTMLSpanElement>(null)
  const [long, setLong] = useState(false)
  const [expanded, setExpanded] = useState(false)
  useEffect(() => {
    const node = ref.current!
    const observer = new ResizeObserver(() => setLong(node.scrollWidth > node.clientWidth))
    observer.observe(node)
    return () => observer.disconnect()
  }, [task])
  return (
    <div
      className="taskName"
      onClick={(e) => {
        if (long) e.stopPropagation()
      }}
    >
      <span ref={ref} className="ellipsis" aria-hidden={long}>
        {task}
      </span>
      {long && (
        <button
          className="plain"
          aria-expanded={expanded}
          onClick={() => setExpanded(!expanded)}
          title={task}
        >
          <span className={expanded ? '' : 'ellipsis'}>{task}</span>
          <ChevronRight />
        </button>
      )}
    </div>
  )
}

export type ListState = {
  issues: boolean
  search: string
  remaining: boolean
  page: number
  length: string
  manual: string
  status: string
  type: string
  sort: string
}
export function Listing(
  props: ViewProps & {
    issues: boolean
    filter: string
    previous?: ListState
    remember: (q: ListState) => void
  },
) {
  const { w, r, issues } = props
  const { edits } = useContext(Editor)
  const durationFilter = ['long', 'short', 'outlier'].includes(props.filter)
  const sortByDeviation = durationFilter || props.filter === 'deviation'
  const defaults = {
    issues,
    search: '',
    remaining: false,
    page: 0,
    length: '',
    manual: '',
    status: '',
    type: '',
    sort: 'id',
  }
  const [query, setQuery] = useState<ListState>(
    () =>
      props.previous ?? {
        ...defaults,
        length: durationFilter ? props.filter : '',
        status: sortByDeviation ? '' : props.filter,
        sort: sortByDeviation ? 'deviation' : 'id',
      },
  )
  const { length, manual, status, type, sort, search, remaining } = query
  const update = (change: Partial<ListState>) => setQuery((q) => ({ ...q, page: 0, ...change }))
  function inspect(id: number, event?: Issue) {
    props.remember({ ...query, page })
    props.inspect(id, event)
  }
  const summary = r.durations
  const { long, short } = summary
  const marked = new Map(
    w.report.reviews.filter((m) => m.start == null).map((m) => [m.episode, m.decision]),
  )
  const key = search.trim().toLowerCase()
  const number = key.match(/^(?:ep\s*)?(\d+)$/)?.[1]
  const sources = new Map(w.report.episodes.map((ep) => [ep.episode_index, ep.source]))
  const matches = (n: number) =>
    number && !(w.sources && key.length >= 6 && !key.startsWith('ep'))
      ? n === Number(number)
      : [epName(n), sources.get(n) ?? '', ...(w.episodeTasks[n] ?? [])].some((t) =>
          t.toLowerCase().includes(key),
        )
  const episodes = issues
    ? []
    : w.report.episodes.filter(
        (e) =>
          (!length ||
            (length === 'outlier'
              ? !!e.duration_compare?.direction
              : e.duration_compare?.direction === length)) &&
          (!manual || (marked.get(e.episode_index) ?? 'unmarked') === manual) &&
          (!status || r.status.get(e.episode_index) === status) &&
          matches(e.episode_index),
      )
  if (sort === 'deviation')
    episodes.sort(
      (a, b) =>
        (b.duration_compare ? Math.abs(b.duration_compare.pct) : -1) -
        (a.duration_compare ? Math.abs(a.duration_compare.pct) : -1),
    )
  if (sort === 'duration') episodes.sort((a, b) => b.frames - a.frames)
  if (sort === 'events')
    episodes.sort(
      (a, b) => (r.byEp.get(b.episode_index)?.length ?? 0) - (r.byEp.get(a.episode_index)?.length ?? 0),
    )
  const events = !issues
    ? []
    : r.details.filter(
        (e) =>
          (!status || status === (e.error ? 'error' : 'review')) &&
          (!type || e.rule === type) &&
          (!remaining || (!r.resolved.has(e) && e.ep != null && r.status.has(e.ep))) &&
          (matches(e.ep ?? -1) ||
            (!number && [e.rule, rules[e.rule], e.evidence].join(' ').toLowerCase().includes(key))),
      )
  const total = issues ? events.length : episodes.length
  const page = Math.min(query.page, Math.max(0, Math.ceil(total / pageSize) - 1))
  const filtered = !!(search || remaining || manual || length || status || type || sort !== 'id')
  const slice = <T,>(list: T[]) => list.slice(page * pageSize, (page + 1) * pageSize)
  const hidden = w.report.integrity.errors - w.report.integrity.examples.length
  return (
    <>
      <section className="listing">
        <div className="listTitle">
          <h1>{issues ? tr('异常中心') : tr('示教列表')}</h1>
          <span className="muted">
            {issues
              ? tr('确认错误 ') +
                num(w.report.summary.total_errors) +
                tr(' 项 · 待复核 ') +
                num(w.report.summary.review_events) +
                tr(' 项') +
                (scanning(w.scan) ? tr('（暂计）') : '')
              : num(w.report.episodes.length) + tr(' 条示教', w.report.episodes.length)}
          </span>
        </div>
        {!issues && (
          <div className="durationBand">
            {summary.count > 0 && (
              <div role="group" aria-label={tr('时长筛选')}>
                {[
                  ['', tr('全部')],
                  ['outlier', tr('偏差过大 ') + num(long + short)],
                  ['long', tr('过长 ') + num(long)],
                  ['short', tr('过短 ') + num(short)],
                ].map(([v, text]) => (
                  <button
                    key={v}
                    aria-pressed={length === v}
                    onClick={() => update({ length: v, sort: v ? 'deviation' : 'id' })}
                  >
                    {text}
                  </button>
                ))}
              </div>
            )}
            <small>
              {summary.count ? (
                <>
                  <span title={summary.rule}>{summary.caption}</span>
                  <DurationThreshold {...props} />
                </>
              ) : (
                r.durationUnavailable
              )}
            </small>
          </div>
        )}
        {issues && hidden > 0 && (
          <div className="notice">
            {tr('结构问题每项规则最多保留 8 条示例，另有')} {hidden} {tr('条仅计入汇总。')}
          </div>
        )}

        <div className="tools">
          <label className="search">
            <Search />
            <input
              type="search"
              aria-label={tr('搜索')}
              placeholder={
                w.sources
                  ? tr('搜索编号、任务或目录')
                  : issues
                    ? tr('搜索编号、任务或规则')
                    : tr('搜索示教编号或任务')
              }
              value={search}
              onChange={(e) => {
                update({ search: e.target.value })
              }}
            />
          </label>
          {issues && (
            <label className="inline">
              <input
                type="checkbox"
                checked={remaining}
                onChange={(e) => {
                  update({ remaining: e.target.checked })
                }}
              />
              {tr('仅看未复核')}
            </label>
          )}
          <select
            aria-label={tr('状态')}
            value={status}
            onChange={(e) => {
              update({ status: e.target.value })
            }}
          >
            <option value="">{tr('全部状态')}</option>
            {Object.entries(labels)
              .filter(([s]) => !issues || s === 'review' || s === 'error')
              .map(([s, l]) => (
                <option key={s} value={s}>
                  {l}
                </option>
              ))}
          </select>
          {issues ? (
            <select
              aria-label={tr('类型')}
              value={type}
              onChange={(e) => {
                update({ type: e.target.value })
              }}
            >
              <option value="">{tr('全部类型')}</option>
              {Array.from(new Set(r.details.map((i) => i.rule))).map((k) => (
                <option key={k} value={k}>
                  {rules[k] ?? k} · {k}
                </option>
              ))}
            </select>
          ) : (
            <>
              <select
                aria-label={tr('人工决定')}
                value={manual}
                onChange={(e) => {
                  update({ manual: e.target.value })
                }}
              >
                <option value="">{tr('全部人工决定')}</option>
                <option value="unmarked">{tr('整条未标记')}</option>
                {Object.entries(decisions).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
              <select
                aria-label={tr('排序')}
                value={sort}
                onChange={(e) => {
                  update({ sort: e.target.value })
                }}
              >
                <option value="id">{tr('按示教编号')}</option>
                <option value="deviation">{tr('按偏差大小')}</option>
                <option value="duration">{tr('时长从长到短')}</option>
                <option value="events">{tr('事件从多到少')}</option>
              </select>
            </>
          )}
          <button className="plain resetQuery" disabled={!filtered} onClick={() => setQuery(defaults)}>
            {tr('重置筛选')}
          </button>
        </div>
        {issues ? (
          <IssueTable {...props} inspect={inspect} list={slice(events)} />
        ) : episodes.length ? (
          <div className="scroll">
            <table className="episodeTable">
              <thead>
                <tr>
                  {[
                    tr('示教编号'),
                    tr('任务'),
                    tr('帧数'),
                    tr('标称时长'),
                    tr('时长偏差'),
                    tr('状态'),
                    tr('人工决定'),
                    tr('操作'),
                  ].map((t) => (
                    <th key={t}>{t}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {slice(episodes).map((ep) => {
                  const id = ep.episode_index
                  const diff = ep.duration_compare
                  const edit = edits[id]
                  return (
                    <tr key={id} className={edit?.delete ? 'removed' : ''} onClick={() => inspect(id)}>
                      <td>
                        <b className="mono">{epName(id)}</b>
                      </td>
                      <td className="evidence">
                        <TaskName task={w.episodeTasks[id]?.join(' / ') || '—'} />
                        {ep.source && (
                          <small
                            className="sourceHint"
                            title={ep.source + ' · ' + epName(ep.source_episode!)}
                          >
                            {ep.source.split('/')[0]} · {epName(ep.source_episode!)}
                          </small>
                        )}
                      </td>
                      <td>{num(ep.frames)}</td>
                      <td>{ep.nominal_duration_s.toFixed(2)} s</td>
                      <td>
                        {diff ? (
                          <span
                            className={'durationDiff ' + (diff.direction || '')}
                            title={
                              tr('同任务 ') +
                              diff.count +
                              tr(' 条 · 中位数 ') +
                              diff.median_s.toFixed(2) +
                              ' s'
                            }
                          >
                            {diff.direction === 'long'
                              ? tr('过长 ')
                              : diff.direction === 'short'
                                ? tr('过短 ')
                                : ''}
                            {diff.pct > 0 ? '+' : ''}
                            {diff.pct.toFixed(1)}%
                          </span>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td>
                        <Badge s={r.status.get(id)!} />
                      </td>
                      <td>{marked.has(id) ? decisions[marked.get(id)!] : '—'}</td>
                      <td>
                        <div className="rowActions">
                          <button
                            className="textBtn"
                            title={
                              w.report.dataset.cameras.length ? tr('回放、曲线与裁剪') : tr('曲线与裁剪')
                            }
                          >
                            {tr('编辑')}
                          </button>
                          <span onClick={(e) => e.stopPropagation()}>
                            <Remove id={id} total={w.report.episodes.length} />
                          </span>
                        </div>
                        {edit && (
                          <small className="manual">
                            {edit.delete
                              ? tr('待删除')
                              : tr('保留 ') + edit.first + '–' + edit.last + tr(' 帧')}
                          </small>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="blank">{tr('没有匹配的示教')}</div>
        )}
        <Pager total={total} page={page} set={(page) => update({ page })} />
      </section>
    </>
  )
}
