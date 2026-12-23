import { createPortal } from 'react-dom'
import { useRef, useState } from 'react'
import { Languages, Minus, Plus, RotateCcw, X } from 'lucide-react'
import { tr } from './i18n'

const storageKey = 'robolens.display.v1'
const levels = [80, 90, 100, 110, 125]
type Display = { language: 'zh-CN' | 'en'; zoom: number; compact: boolean }

function readDisplay(): Display {
  let saved
  try {
    saved = JSON.parse(localStorage.getItem(storageKey) ?? 'null')
  } catch {
    // Storage may be disabled or contain invalid JSON.
  }
  return {
    language: saved?.language === 'en' ? 'en' : 'zh-CN',
    zoom: levels.includes(saved?.zoom) ? saved.zoom : 100,
    compact: saved?.compact === true,
  }
}

function apply(display: Display) {
  document.documentElement.lang = display.language
  document.documentElement.style.zoom = String(display.zoom / 100)
}

const initial = readDisplay()
apply(initial)

export function useDisplay() {
  const [display, setDisplay] = useState(initial)
  const [temporary, setTemporary] = useState(false)
  function update(change: Partial<Display>) {
    const next = { ...display, ...change }
    apply(next)
    setDisplay(next)
    try {
      localStorage.setItem(storageKey, JSON.stringify(next))
      setTemporary(false)
    } catch {
      setTemporary(true)
    }
  }
  return { display, update, temporary }
}

export function DisplayMenu({
  display: { language, zoom },
  update,
  temporary,
}: ReturnType<typeof useDisplay>) {
  const dialog = useRef<HTMLDialogElement>(null)
  const index = levels.indexOf(zoom)
  return (
    <>
      <button
        className="plain displayTrigger"
        aria-haspopup="dialog"
        aria-label={tr('界面设置')}
        title={tr('界面设置') + ' · Language / Zoom'}
        onClick={() => dialog.current?.showModal()}
      >
        <Languages />
        <span>{tr('界面设置')}</span>
      </button>
      {createPortal(
        <dialog
          ref={dialog}
          className="displayDialog"
          aria-labelledby="displayTitle"
          onClick={(e) => {
            if (e.target === dialog.current) dialog.current.close()
          }}
        >
          <div>
            <div className="between">
              <h2 id="displayTitle">{tr('界面设置')}</h2>
              <button
                className="plain"
                title={tr('关闭')}
                aria-label={tr('关闭')}
                onClick={() => dialog.current?.close()}
              >
                <X />
              </button>
            </div>
            <label className="between">
              {tr('语言')}
              <select
                value={language}
                onChange={(e) => update({ language: e.target.value === 'en' ? 'en' : 'zh-CN' })}
              >
                <option lang="zh-CN" value="zh-CN">
                  简体中文
                </option>
                <option lang="en" value="en">
                  English
                </option>
              </select>
            </label>
            <div className="between">
              <label htmlFor="interfaceZoom">{tr('界面缩放')}</label>
              <div className="zoomControls">
                <button
                  title={tr('缩小界面')}
                  aria-label={tr('缩小界面')}
                  disabled={!index}
                  onClick={() => update({ zoom: levels[index - 1] })}
                >
                  <Minus />
                </button>
                <select
                  id="interfaceZoom"
                  value={zoom}
                  onChange={(e) => update({ zoom: Number(e.target.value) })}
                >
                  {levels.map((level) => (
                    <option key={level} value={level}>
                      {level}%
                    </option>
                  ))}
                </select>
                <button
                  title={tr('放大界面')}
                  aria-label={tr('放大界面')}
                  disabled={index === levels.length - 1}
                  onClick={() => update({ zoom: levels[index + 1] })}
                >
                  <Plus />
                </button>
                <button
                  className="plain"
                  title={tr('恢复 100%')}
                  aria-label={tr('恢复 100%')}
                  disabled={zoom === 100}
                  onClick={() => update({ zoom: 100 })}
                >
                  <RotateCcw />
                </button>
              </div>
            </div>
            {temporary && <p role="alert">{tr('界面偏好仅在当前页面生效。')}</p>}
            <section className="appCredit" aria-labelledby="aboutHeading">
              <h3 id="aboutHeading">{tr('关于 RoboLens')}</h3>
              <div>{tr('RoboLens 由董昱棋开发。')}</div>
            </section>
          </div>
        </dialog>,
        document.body,
      )}
    </>
  )
}
