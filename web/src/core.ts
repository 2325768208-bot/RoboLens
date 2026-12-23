import { tr, messages, isEnglish, diagnostic } from './i18n'
export type Settings = Record<string, number | boolean>
export type Start = {
  durationUpdates?: boolean
  initial: string | null
  version: string
  cwd: string
  defaults: Settings
}
export type Fault = { rule: string; location: string; detail: string; suggestion: string }
export const decisions = messages({ keep: '保留', review: '待复核', exclude: '排除' })
export type Mark = {
  episode: number
  start: number | null
  end: number | null
  decision: keyof typeof decisions
  note: string
  updated: string
}
export type Event = {
  camera?: string
  rule: string
  severity: 'ERROR' | 'REVIEW'
  start_frame: number
  end_frame: number
  start_time_s: number | null
  end_time_s: number | null
  channel: number | null
  peer_motion?: { camera: string; changed: number; pairs: number; expected: number }[]
  evidence: Record<string, string | number>
  suggestion: string
}
export type Episode = {
  episode_index: number
  frames: number
  nominal_duration_s: number
  trailing_hold?: { start: number; span_s: number }
  duration_compare?: { median_s: number; count: number; pct: number; direction: 'long' | 'short' | null }
  clock: string
  unchecked: string[]
  events: Event[]
  file: string
  source?: string
  source_episode?: number
}
export type Scan = {
  state: 'none' | 'queued' | 'running' | 'complete' | 'partial' | 'failed'
  done: number
  total: number
  error: string | null
}
export const scanning = (s: Scan) => s.state === 'queued' || s.state === 'running'
export const videoIncomplete = (s: Scan) => s.state !== 'none' && s.state !== 'complete'
export type Workspace = {
  sources?: string[]
  scan: Scan
  id: string
  name: string
  path: string
  labels: Record<string, string[]>
  tasks: Record<string, string>
  episodeLengths: Record<number, number>
  episodeTasks: Record<number, string[]>
  report: {
    reviews: Mark[]
    config: Settings
    episodes: Episode[]
    dataset: {
      robot_type: string | null
      fps: number
      total_frames: number
      total_episodes: number
      total_tasks: number
      codebase_version: string
      signal_sources: Record<string, string>
      cameras: string[]
      shards: number
      shapes: Record<string, number[]>
    }
    integrity: { errors: number; examples: Fault[]; counts: Record<string, number> }
    summary: {
      total_errors: number
      timing_errors: number
      review_events: number
      clock_patterns: Record<string, number>
    }
    coverage: {
      video?: { checked: number; windows: number; matched_frames: number; depth_windows: number }
      rows_read: number
      shards_read: number
      unchecked: string[]
    }
  }
}
export type Issue = {
  camera?: string
  ep?: number
  rule: string
  error: boolean
  start?: number
  end?: number
  channel?: number | null
  evidence: string
  detail: string
  where?: string
}
export type Series = {
  times: (number | null)[]
  values: Record<string, (number | null)[][]>
  labels: Record<string, string[]>
}
export type Page = 'overview' | 'explorer' | 'episodes' | 'trajectory' | 'issues' | 'settings'
export type Status = 'clear' | 'review' | 'error' | 'unknown'
export const labels = messages({
  clear: '无提示',
  review: '待复核',
  error: '确认错误',
  unknown: '未充分检查',
})
export const rules: Record<string, string> = messages({
  TIME001: '时间戳重复',
  TIME002: '时间戳倒退',
  TIME003: '时间间隔异常',
  IDLE001: '动作变化较小',
  MOVE001: '动作突变',
  SHORT001: '示教过短',
  DUR001: '同任务时长偏差',
  META001: '统计数量不符',
  EP001: '示教索引异常',
  EP002: '示教区间异常',
  EP003: '示教顺序异常',
  EP004: '示教长度不符',
  TASK001: '任务表异常',
  TASK002: '任务名称异常',
  TASK003: '任务引用异常',
  FILE001: '元数据缺失或损坏',
  FILE002: '数据分片不可读',
  FILE003: '数据列读取失败',
  COL001: '数据列缺失或重复',
  COL002: '未声明的信号',
  VID001: '视频时间窗异常',
  VID002: '缺少视频文件',
  VID003: '视频解码失败',
  VID004: '视频帧数或时长异常',
  VID005: '视频时间偏移',
  VID006: '疑似画面冻结',
  VID007: '疑似黑屏',
  VID008: '疑似过曝',
  VID009: '疑似模糊',
  VID011: '分辨率与声明不符',
  VID012: '文件帧率偏差',
  VID010: '相机时间窗重叠',
  NUM001: '无效数值',
  DIM001: '通道维度不符',
  IDX001: '示教归属异常',
  IDX002: '全局索引异常',
  FRAME001: '帧序列不连续',
})
const zone: Record<string, string> = messages({
  leading: '起始段',
  middle: '中间段',
  trailing: '末尾段',
  whole: '整条示教',
})
const englishAdvice: Record<string, string> = {
  DUR001: 'Compare the episode with others for this task before trimming or excluding it.',
  VID003: 'Check the MP4 file and local decoder. Verify that the shard is complete.',
  VID004:
    'Compare the camera window and frame count with nominal FPS. Check for missing or repeated frames.',
  VID005:
    'Compare video timestamps with the nominal time grid. Check for variable frame rates or encoding delays.',
  VID006:
    'Compare synchronized cameras and actions to distinguish a frozen image from an intentional hold.',
  VID007: 'Check for obstructions, a lens cap or poor lighting.',
  VID008: 'Check the lighting and exposure.',
  VID009: 'Check the original video for low texture or motion blur.',
  VID011: 'Verify camera dimensions and check for resizing or cropping.',
  VID012: 'Compare average and nominal FPS. Check variable frame rates and shard boundaries.',
}
const advice: Record<string, string> = messages({
  TIME001: '请核对原始记录中的重复时间戳。',
  TIME002: '请核对帧顺序及原始时间戳。',
  TIME003: '请对照标称频率核查记录间隔。仅凭这一项无法确认采集丢帧。',
  IDLE001: '结合任务判断，这段低变化动作是否为有意保持。',
  MOVE001: '请核对该通道的原始指令及任务切换时刻。',
  SHORT001: '请核对示教完整性和任务所需时长。',
  NUM001: '请核对原始记录中的无效数值，曲线会在无效处断开。',
  DIM001: '请核对信号维度和 meta/info.json 中的声明。',
  FRAME001: '请检查缺失、重复或乱序的帧号。',
  VID010: '请核对同一相机共享视频文件的起止时间。',
  VID002: '请确认视频引用和本地文件是否一致。',
  EP002: '请核对示教长度及全局行区间。',
  EP004: '请检查实际行数和示教归属。',
  TASK003: '请核对任务表与示教任务列表。',
})
export function unchecked(text: string) {
  const skip: Record<string, string> = {
    'incomplete timestamps': tr('时间戳记录不完整'),
    'too few timestamps for interval checks': tr('时间戳过少，无法检查间隔'),
    'spikes: too few steps': tr('帧数过少，未检查突变'),
    'motion: missing, non-vector or invalid action': tr('动作缺失、维度不支持或存在无效值'),
    'unreliable row boundaries; episode analysis skipped': tr('无法确认帧边界，已跳过示教分析'),
    episodes: tr('示教元数据'),
    tasks: tr('任务表'),
    'unreadable frame data': tr('部分帧数据不可读'),
    'invalid video references': tr('无效视频引用'),
    'unreadable data shards': tr('部分数据分片不可读'),
  }
  return skip[text] ?? text.replace(/^spikes: (.+) named gripper$/, tr('夹爪通道 $1 的突变检测'))
}
export const num = (n: number) => n.toLocaleString('en-US')
function durationSummary(episodes: Episode[], threshold: number) {
  let count = 0,
    long = 0,
    short = 0
  let first: Episode['duration_compare']
  for (const { duration_compare: comparison } of episodes) {
    if (!comparison) continue
    first ??= comparison
    count++
    if (comparison.direction === 'long') long++
    if (comparison.direction === 'short') short++
  }
  const scope =
    count === episodes.length ? tr('全部 ') + num(count) + tr(' 条') : num(count) + tr(' 条参与对比')
  const rule = tr('与同任务的中位时长相差超过 ') + threshold + '%'
  const plain = {
    count,
    long,
    short,
    scope,
    rule,
    median: undefined as number | undefined,
    longLabel: tr('过长'),
    shortLabel: tr('过短'),
    caption: scope + ' · ' + rule,
  }
  // Each task has its own reference duration. Never infer a global cutoff.
  if (!first || first.count !== count) return plain
  const median = first.median_s
  const high = median * (1 + threshold / 100),
    low = median * (1 - threshold / 100)
  // Use the percentage rule if rounding a cutoff would change its meaning.
  const exact = (v: number) => Math.abs(v - Number(v.toFixed(3))) < 1e-9
  const caption =
    scope + tr(' · 中位时长 ') + (exact(median) ? '' : tr('约 ')) + Number(median.toFixed(3)) + tr(' 秒')
  if (![median, high, low].every(exact) || low < 0) return { ...plain, median, caption }
  const seconds = (v: number) => Number(v.toFixed(3)) + tr(' 秒')
  return {
    ...plain,
    median,
    caption,
    longLabel: tr('超过 ') + seconds(high),
    shortLabel: tr('短于 ') + seconds(low),
  }
}

export const epName = (n: number) => 'EP ' + String(n).padStart(3, '0')
export const fmt = (n: number | null | undefined) =>
  n == null ? '—' : Number(n.toPrecision(5)).toString()
export function duration(seconds: number) {
  const s = Math.round(seconds)
  return [Math.floor(s / 3600), Math.floor(s / 60) % 60, s % 60]
    .map((n) => String(n).padStart(2, '0'))
    .join(':')
}
export async function api<T>(url: string, body?: object, signal?: AbortSignal): Promise<T> {
  const token = document.querySelector<HTMLMetaElement>('meta[name=robolens]')!.content
  const res = await fetch('/api/' + url, {
    headers: { 'x-robolens': token, 'Content-Type': 'application/json' },
    method: body ? 'POST' : 'GET',
    body: body ? JSON.stringify(body) : undefined,
    signal,
    keepalive: url.startsWith('close/'),
  })
  const data = await res.json()
  if (!res.ok)
    throw Error(typeof data.detail === 'string' ? diagnostic(data.detail) : tr('请求无效，请检查输入'))
  return data
}
function peerSummary(e: Event) {
  if (!isEnglish() || !e.peer_motion) return e.evidence.peer_summary
  return (
    e.peer_motion
      .map(
        ({ camera, changed, pairs, expected }) =>
          camera.replace(/^observation\.images\./, '') +
          ' · ' +
          changed +
          '/' +
          pairs +
          ' frame pairs changed' +
          (pairs < expected ? ' (' + pairs + '/' + expected + ' comparable)' : ''),
      )
      .join(', ') || 'No comparable color views'
  )
}

function describe(e: Event) {
  const x = e.evidence,
    f = (k: string) => fmt(Number(x[k]))
  if (e.camera) {
    const name = e.camera + ' · '
    if (x.width != null)
      return name + x.width + '×' + x.height + tr('，声明 ') + x.expected_width + '×' + x.expected_height
    if (x.file_fps != null)
      return name + tr('文件平均 ') + f('file_fps') + tr(' FPS，标称 ') + x.expected_fps + ' FPS'
    if (x.reason) return name + x.reason
    if (x.missing_slots)
      return (
        name +
        tr('缺少 ') +
        x.missing_slots +
        tr(' 帧，预期 ', Number(x.missing_slots)) +
        x.expected +
        tr(' 帧', Number(x.expected))
      )
    if (x.duration_s != null)
      return (
        name +
        tr('时长 ') +
        f('duration_s') +
        tr(' s，预期 ') +
        f('expected_s') +
        tr(' s，额外帧 ') +
        x.extra_frames
      )
    if (x.drift_frames != null)
      return name + tr('最大时间偏移 ') + f('drift_frames') + tr(' 帧', Number(x.drift_frames))
    const metric: Record<string, string> = {
      mean_absolute_delta: tr('平均亮度差'),
      dark_fraction: tr('暗像素比例'),
      bright_fraction: tr('亮像素比例'),
      laplacian_variance: tr('拉普拉斯方差'),
    }
    return (
      name +
      x.frames +
      tr(' 帧，', Number(x.frames)) +
      metric[x.metric] +
      ' ' +
      f('mean') +
      tr('，阈值 ') +
      f('threshold') +
      (x.peer_summary ? ' · ' + peerSummary(e) : '')
    )
  }
  if (e.rule === 'DUR001')
    return (
      (x.direction === 'long' ? tr('过长') : tr('过短')) +
      ' · ' +
      f('duration_s') +
      tr(' 秒，同任务中位数 ') +
      f('median_s') +
      tr(' 秒，偏差 ') +
      Number(x.pct).toFixed(1) +
      '%'
    )
  if (e.rule === 'MOVE001')
    return tr('通道 ') + e.channel + tr(' · 峰值 ') + f('peak_abs_delta') + tr('，阈值 ') + f('limit')
  if (e.rule === 'IDLE001')
    return (
      zone[x.position] +
      tr(' · 持续 ') +
      f('nominal_span_s') +
      tr(' 秒，阈值 ') +
      f('minimum_s') +
      tr(' 秒')
    )
  if (e.rule === 'SHORT001')
    return tr('时长 ') + f('nominal_duration_s') + tr(' 秒，低于 ') + f('minimum_s') + tr(' 秒')
  return tr('间隔 ') + f('interval_s') + tr(' 秒，预期 ') + f('expected_s') + tr(' 秒')
}
export function indexResults(w: Workspace) {
  const { integrity, episodes } = w.report
  const byEp = new Map<number, Issue[]>()
  const status = new Map<number, Status>()
  const counts = { error: 0, review: 0, clear: 0, unknown: 0 }
  const details: Issue[] = integrity.examples.map((f) => {
    const ep = f.location.match(/(?:^| )episode=(\d+)/)?.[1]
    const frame = f.location.match(/ frame=(\d+)/)?.[1]
    return {
      ep: ep == null || f.rule === 'FILE002' ? undefined : Number(ep),
      rule: f.rule,
      error: true,
      start: frame == null ? undefined : Number(frame),
      end: frame == null ? undefined : Number(frame),
      where: f.location,
      evidence: f.detail,
      get detail() {
        return advice[f.rule] ?? f.suggestion
      },
    }
  })
  for (const ep of episodes)
    for (const e of ep.events)
      details.push({
        rule: e.rule,
        ep: ep.episode_index,
        start: e.start_frame,
        end: e.end_frame,
        channel: e.channel,
        error: e.severity === 'ERROR',
        camera: e.camera,
        get evidence() {
          return describe(e)
        },
        get detail() {
          return (isEnglish() && englishAdvice[e.rule]) || advice[e.rule] || e.suggestion
        },
      })
  details.sort((a, b) => Number(b.error) - Number(a.error) || (a.ep ?? -1) - (b.ep ?? -1))
  for (const issue of details)
    if (issue.ep != null) {
      const list = byEp.get(issue.ep) ?? []
      list.push(issue)
      byEp.set(issue.ep, list)
    }
  for (const ep of episodes) {
    const list = byEp.get(ep.episode_index) ?? []
    const partial =
      videoIncomplete(w.scan) ||
      w.report.coverage.unchecked.length > 0 ||
      ep.unchecked.some((s) => !s.includes('named gripper')) ||
      integrity.errors > integrity.examples.length
    const s = list.some((i) => i.error)
      ? 'error'
      : list.length
        ? 'review'
        : partial
          ? 'unknown'
          : 'clear'
    status.set(ep.episode_index, s)
    counts[s]++
  }
  // Resolve only explicit keep/exclude decisions covering the entire event.
  // Ambiguous overlapping marks stay in the queue.
  const marks = new Map<number, Mark[]>()
  for (const m of w.report.reviews) {
    if (!marks.has(m.episode)) marks.set(m.episode, [])
    marks.get(m.episode)!.push(m)
  }
  const resolved = new Map<Issue, Mark['decision']>()
  const queue: Issue[] = []
  for (const e of details) {
    if (e.ep == null || !status.has(e.ep)) continue
    const choices = marks.get(e.ep) ?? []
    const segments = choices.filter(
      (m) => m.start != null && e.start != null && m.start <= (e.end ?? e.start) && m.end! >= e.start,
    )
    const relevant = segments.length ? segments : choices.filter((m) => m.start == null)
    const first = relevant[0]
    if (
      first &&
      first.decision !== 'review' &&
      relevant.every(
        (m) =>
          m.decision === first.decision &&
          (m.start == null || (m.start <= e.start! && m.end! >= (e.end ?? e.start!))),
      )
    )
      resolved.set(e, first.decision)
    else queue.push(e)
  }
  const durations = durationSummary(episodes, Number(w.report.config.duration_pct))
  const durationUnavailable =
    integrity.errors &&
    Object.keys(integrity.counts).some(
      (rule) =>
        rule.startsWith('TASK') ||
        rule.startsWith('EP') ||
        rule.startsWith('FILE') ||
        rule.startsWith('IDX') ||
        rule.startsWith('FRAME'),
    )
      ? tr('部分示教或任务信息不完整，无法比较时长')
      : tr('同一任务至少需 3 条有效示教才能比较时长')
  return { details, status, byEp, counts, queue, resolved, durations, durationUnavailable }
}
export type Results = ReturnType<typeof indexResults>
export type ViewProps = {
  setThreshold: (pct: number) => void
  updatingThreshold: boolean
  onReview: (key: string, marks: Mark[]) => void
  scan: () => void
  w: Workspace
  r: Results
  go: (p: Page, filter?: string) => void
  inspect: (id: number, issue?: Issue) => void
}
