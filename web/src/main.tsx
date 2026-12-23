import { DisplayMenu, useDisplay } from './Display'
import { tr } from './i18n'
import { VideoScan, useVideoScan } from './VideoScan'
import { useEffect, useMemo, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  AlertTriangle,
  ChartSpline,
  ChevronRight,
  Database,
  FolderOpen,
  PanelsTopLeft,
  ListVideo,
  LoaderCircle,
  Menu,
  Settings2,
  PanelLeft,
  X,
} from 'lucide-react'
import {
  scanning,
  num,
  api,
  indexResults,
  unchecked,
  type Page,
  type Workspace,
  type Settings,
  type Start,
  type Issue,
  type Mark,
} from './core'
import { Overview, Explorer } from './Overview'
import { Listing, type ListState } from './Tables'
import { Trajectory } from './Trajectory'
import { BatchDialog, type Discovery } from './BatchDialog'
import { OpenDialog, Preferences } from './Controls'
import { Editor, ChangeBar, type Edits, type Edit } from './Editing'
import './style.css'
import './overview.css'
import './listing.css'
import './studio.css'
import './controls.css'
import { ReportExport } from './ReportExport'
import { readSettings, writeSettings } from './settings'

const navigation = () =>
  [
    ['overview', tr('数据概览'), PanelsTopLeft],
    ['settings', tr('检测设置'), Settings2],
    ['issues', tr('异常中心'), AlertTriangle],
    ['episodes', tr('示教列表'), ListVideo],
    ['trajectory', tr('轨迹分析'), ChartSpline],
    ['explorer', tr('数据集详情'), Database],
  ] as const
const mark = new URL('./mark.svg', import.meta.url).href
function MarkLogo() {
  return <img className="markLogo" src={mark} alt="" />
}

function Empty({ open }: { open: () => void }) {
  return (
    <section className="welcome">
      <MarkLogo />
      <h1>{tr('打开本地数据集')}</h1>
      <p>{tr('选择 LeRobot v2.1 / v3.0 数据集或上级目录')}</p>
      <button className="primary" onClick={open}>
        <FolderOpen />
        {tr('打开数据集')}
      </button>
      <small>{tr('仅在本机分析')}</small>
    </section>
  )
}

function App() {
  const [edits, setEdits] = useState<Edits>({})
  function change(n: number, edit?: Edit) {
    setEdits((old) => {
      const next = { ...old }
      if (edit) next[n] = edit
      else delete next[n]
      return next
    })
  }
  const [previous, remember] = useState<ListState>()

  const [start, setStart] = useState<Start>()
  const [w, setW] = useState<Workspace>()
  const [preferences, setPreferences] = useState<Settings>({})
  const [settingsWarning, setSettingsWarning] = useState('')
  function rememberSettings(values: Settings | null) {
    setPreferences(values ?? start!.defaults)
    setSettingsWarning(writeSettings(values))
  }
  const [focusId, setFocusId] = useState(0)
  const [page, setPage] = useState<Page>('overview'),
    [filter, setFilter] = useState('')
  const [id, setId] = useState(0),
    [selected, setSelected] = useState<Issue>()
  const [preview, setPreview] = useState<Discovery>()
  const [modal, setModal] = useState(false),
    [menu, setMenu] = useState(false)
  const [error, setError] = useState(''),
    [pending, setPending] = useState(false)
  const appearance = useDisplay()
  const { compact, language } = appearance.display
  const nav = navigation()
  const drawer = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const el = drawer.current!
    if (menu) el.showModal()
    else el.close()
    const desktop = window.matchMedia('(min-width:981px)')
    const reset = () => {
      if (desktop.matches) setMenu(false)
    }
    desktop.addEventListener('change', reset)
    return () => desktop.removeEventListener('change', reset)
  }, [menu])
  const [updatingThreshold, setUpdatingThreshold] = useState(false)
  useVideoScan(w, setW, updatingThreshold)
  const blocked = updatingThreshold || (!!w && (scanning(w.scan) || w.scan.state === 'failed'))
  const r = useMemo(() => w && indexResults(w), [w?.report, w?.scan.state, language])
  const title = nav.find((n) => n[0] === page)![1]
  const events = w ? w.report.summary.total_errors + w.report.summary.review_events : 0
  function go(next: Page, f = '') {
    if (
      next !== 'trajectory' &&
      !(page === 'trajectory' && previous && !f && next === (previous.issues ? 'issues' : 'episodes'))
    )
      remember(undefined)
    setPage(next)
    setFilter(f)
    setMenu(false)
    window.scrollTo(0, 0)
  }
  function inspect(n: number, event?: Issue) {
    setId(n)
    setSelected(event)
    setFocusId((s) => s + 1)
    go('trajectory')
  }
  async function load(path: string, config?: Settings, exported = false, sources?: string[]) {
    if (
      !exported &&
      Object.keys(edits).length &&
      !window.confirm(tr('重新载入会清空待导出的修改，继续吗？'))
    )
      return
    setModal(false)
    setPreview(undefined)
    setPending(true)
    setError('')
    try {
      const next = await api<Workspace | Discovery>('open', { path, config, discover: true, sources })
      if ('candidates' in next) {
        setPreview(next)
        return
      }
      setEdits({})
      setW(next)
      setId(next.report.episodes[0]?.episode_index ?? 0)
      setSelected(undefined)
      go('overview')
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setPending(false)
    }
  }
  useEffect(() => {
    api<Start>('start')
      .then((s) => {
        setStart(s)
        const { values, warning } = readSettings(s.defaults)
        setPreferences(values)
        setSettingsWarning(warning)
        if (s.initial) load(s.initial, values)
      })
      .catch((e) => setError(e.message))
  }, [])
  useEffect(() => {
    document.title = 'RoboLens · ' + title
  }, [title])
  function onReview(key: string, marks: Mark[]) {
    setW((old) => (old && old.id === key ? { ...old, report: { ...old.report, reviews: marks } } : old))
  }
  async function setThreshold(pct: number) {
    if (!w || updatingThreshold) return
    rememberSettings({ ...preferences, duration_pct: pct })
    // An already running service may still serve the previous API after a UI rebuild.
    if (!start?.durationUpdates) {
      return load(w.path, { ...w.report.config, duration_pct: pct }, false, w.sources)
    }
    setUpdatingThreshold(true)
    setError('')
    try {
      const { scan, report } = await api<Pick<Workspace, 'scan' | 'report'>>('duration/' + w.id, {
        threshold: pct,
      })
      setW((old) =>
        old?.id === w.id ? { ...old, scan, report: { ...report, reviews: old.report.reviews } } : old,
      )
      setSelected((old) => (old?.rule === 'DUR001' ? undefined : old))
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setUpdatingThreshold(false)
    }
  }
  const props =
    w && r
      ? {
          w,
          r,
          inspect,
          go,
          onReview,
          setThreshold,
          updatingThreshold,
          scan: () => load(w.path, preferences, false, w.sources),
        }
      : null
  const open = () => {
    setMenu(false)
    setModal(true)
  }
  function sidebar(mobile = false) {
    const iconsOnly = compact && !mobile
    return (
      <>
        <div className="logo">
          <MarkLogo />
          <span>RoboLens</span>
          {mobile && (
            <button
              className="plain"
              aria-label={tr('关闭导航')}
              title={tr('关闭导航')}
              onClick={() => setMenu(false)}
            >
              <X />
            </button>
          )}
        </div>
        <nav aria-label={tr('主导航')}>
          {nav.map(([key, text, Icon]) => (
            <button
              key={key}
              data-page={key}
              className={key}
              title={
                iconsOnly ? text + (key === 'issues' && events ? ' · ' + num(events) : '') : undefined
              }
              aria-label={iconsOnly ? text : undefined}
              aria-current={page === key && (w || key === 'settings') ? 'page' : undefined}
              disabled={!start || (!w && key !== 'settings' && key !== 'overview')}
              onClick={() => go(key)}
            >
              <Icon />
              <span>{text}</span>
              {key === 'issues' && events > 0 && <small>{num(events)}</small>}
            </button>
          ))}
        </nav>
        <div className="sideFoot">
          <span>{tr('原始数据只读')}</span>
          <span>v{start?.version ?? '…'}</span>
        </div>
      </>
    )
  }
  const toggleLabel = compact ? tr('展开侧栏') : tr('收起侧栏')
  return (
    <div className={compact ? 'shell compact' : 'shell'}>
      {!menu && <aside>{sidebar()}</aside>}
      <dialog
        ref={drawer}
        aria-label={tr('导航')}
        className="drawer"
        onCancel={() => setMenu(false)}
        onClick={(e) => {
          if (e.target === drawer.current) setMenu(false)
        }}
      >
        {menu && <div>{sidebar(true)}</div>}
      </dialog>
      <main>
        <header>
          <div className="inline crumbs">
            <button
              className="plain desktopToggle"
              aria-expanded={!compact}
              title={toggleLabel}
              aria-label={toggleLabel}
              onClick={() => appearance.update({ compact: !compact })}
            >
              <PanelLeft />
            </button>
            <button
              aria-label={tr('打开导航')}
              title={tr('打开导航')}
              aria-expanded={menu}
              className="hamb plain"
              onClick={() => setMenu(true)}
            >
              <Menu />
            </button>
            {w && page !== 'overview' && (
              <>
                <button className="plain" title={w.path} onClick={() => go('overview')}>
                  <span className="ellipsis">{w.name}</span>
                </button>
                <ChevronRight />
              </>
            )}
            <b>{w || page === 'settings' ? title : tr('数据集')}</b>
          </div>
          <div className="inline headBtns">
            <DisplayMenu {...appearance} />
            {(w || page === 'settings') && (
              <button
                className="openTrigger"
                onClick={open}
                disabled={!start}
                title={tr('打开数据集')}
                aria-label={tr('打开数据集')}
              >
                <FolderOpen />
                <span>{tr('打开数据集')}</span>
              </button>
            )}
            {w && <ReportExport key={w.id} w={w} blocked={blocked} />}
          </div>
        </header>
        <div className="content" key={w?.id}>
          {settingsWarning && (
            <div role="alert" className="notice danger">
              {settingsWarning}
            </div>
          )}
          {error && (
            <div role="alert" className="notice danger">
              <AlertTriangle />
              <div>
                {error}
                {w && tr(' · 已保留原分析结果')}
              </div>
              <button
                className="plain"
                aria-label={tr('关闭错误')}
                title={tr('关闭错误')}
                onClick={() => setError('')}
              >
                <X />
              </button>
            </div>
          )}
          {w && (w.report.integrity.errors > 0 || w.report.coverage.unchecked.length > 0) && (
            <div className="notice danger">
              <AlertTriangle />
              <div>
                {w.report.integrity.errors > 0 &&
                  tr('检测到 ') + w.report.integrity.errors + tr(' 项结构错误。')}
                {w.report.coverage.unchecked.length > 0 &&
                  tr('未完整检查 · ') + w.report.coverage.unchecked.map(unchecked).join('、')}
              </div>
              <button className="textBtn" onClick={() => go('issues')}>
                {tr('查看异常')} <ChevronRight />
              </button>
            </div>
          )}
          {props && w ? (
            <>
              <Editor.Provider value={{ edits, change }}>
                <ChangeBar
                  w={w}
                  clear={() => setEdits({})}
                  open={(path) => load(path, preferences, true)}
                />
                {page !== 'overview' && <VideoScan w={w} scan={props.scan} overview={false} />}
                {page === 'overview' && <Overview {...props} />}
                {page === 'explorer' && <Explorer {...props} />}
                {(page === 'episodes' || page === 'issues') && (
                  <Listing
                    previous={previous}
                    remember={remember}
                    key={page + filter}
                    {...props}
                    issues={page === 'issues'}
                    filter={filter}
                  />
                )}
                {page === 'trajectory' && (
                  <Trajectory key={id} {...props} id={id} focusId={focusId} selected={selected} />
                )}
              </Editor.Provider>
            </>
          ) : !pending && start && page === 'overview' ? (
            <Empty open={open} />
          ) : null}
          {page === 'settings' && start && (
            <Preferences
              defaults={start.defaults}
              config={w?.report.config}
              saved={preferences}
              save={rememberSettings}
              apply={w ? (cfg) => load(w.path, cfg, false, w.sources) : undefined}
            />
          )}
        </div>
      </main>
      {preview && (
        <BatchDialog
          preview={preview}
          close={() => setPreview(undefined)}
          open={(sources) => load(preview.path, preferences, false, sources)}
        />
      )}
      {modal && start && (
        <OpenDialog
          initial={w?.path ?? start.cwd}
          close={() => setModal(false)}
          open={(path) => load(path, preferences)}
        />
      )}
      {(pending || (!start && !error)) && (
        <div role="status" className="loading">
          <LoaderCircle />
          {tr('正在读取并检查数据…')}
        </div>
      )}
    </div>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
