import { useId } from 'react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import type { CanvasTool } from './DrawingCanvas'
import { BACKGROUNDS, INK_COLORS, SIZES } from './drawing'
import type { Background, Pen } from './drawing'

type DrawingToolbarProps = {
  pen: Pen
  onPenChange: (pen: Pen) => void
  background: Background
  onBackgroundChange: (background: Background) => void
  history: { canUndo: boolean; canRedo: boolean; undo: () => void; redo: () => void }
  // sticks this far from the top, just under the app's own sticky header
  top: number
}

// the drawing tools: pen, highlighter or eraser, ink color, size, undo/redo and the page background
export function DrawingToolbar({ pen, onPenChange, background, onBackgroundChange, history, top }: DrawingToolbarProps) {
  const { t } = useTranslation()
  const backgroundId = useId()
  const erasing = pen.tool === 'eraser'

  return (
    <div
      role="toolbar"
      aria-label={t('courses.drawing.tools')}
      style={{ top }}
      className="sticky z-10 -mx-3 flex flex-wrap items-center gap-x-4 gap-y-2 border-y border-line bg-card/95 px-3 py-2 backdrop-blur sm:-mx-5 sm:px-5"
    >
      <ToolGroup label={t('courses.drawing.tool')}>
        {(['pen', 'highlighter', 'eraser'] as const).map((name) => (
          <ToolButton key={name} pressed={pen.tool === name} label={t(`courses.drawing.${name}`)} onClick={() => onPenChange({ ...pen, tool: name })}>
            <ToolIcon tool={name} />
          </ToolButton>
        ))}
      </ToolGroup>

      <ToolGroup label={t('courses.drawing.color')}>
        {INK_COLORS.map((ink, i) => (
          <button
            key={ink}
            type="button"
            aria-pressed={pen.color === ink}
            aria-label={t(`courses.drawing.colors.${i}`)}
            title={t(`courses.drawing.colors.${i}`)}
            disabled={erasing}
            onClick={() => onPenChange({ ...pen, color: ink })}
            className={`grid size-8 place-items-center rounded-full disabled:opacity-40 ${pen.color === ink ? 'ring-2 ring-fg ring-offset-2 ring-offset-card' : ''}`}
          >
            <span className="size-5 rounded-full" style={{ background: ink }} />
          </button>
        ))}
      </ToolGroup>

      <ToolGroup label={t('courses.drawing.size')}>
        {SIZES.map((width, i) => (
          <ToolButton
            key={width}
            pressed={pen.size === width}
            label={t(`courses.drawing.sizes.${i}`)}
            disabled={erasing}
            onClick={() => onPenChange({ ...pen, size: width })}
          >
            <span className="rounded-full bg-current" style={{ width: 4 + i * 5, height: 4 + i * 5 }} />
          </ToolButton>
        ))}
      </ToolGroup>

      <ToolGroup label={t('courses.drawing.history')}>
        <ToolButton label={t('courses.drawing.undo')} onClick={history.undo} disabled={!history.canUndo}>
          <svg viewBox="0 0 24 24" className="size-5 rtl:-scale-x-100" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M9 14 4 9l5-5M4 9h10.5a5.5 5.5 0 0 1 0 11H11" />
          </svg>
        </ToolButton>
        <ToolButton label={t('courses.drawing.redo')} onClick={history.redo} disabled={!history.canRedo}>
          <svg viewBox="0 0 24 24" className="size-5 rtl:-scale-x-100" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="m15 14 5-5-5-5M20 9H9.5a5.5 5.5 0 0 0 0 11H13" />
          </svg>
        </ToolButton>
      </ToolGroup>

      <div className="flex items-center gap-2 text-sm">
        <label htmlFor={backgroundId} className="text-muted">
          {t('courses.drawing.background')}
        </label>
        <select
          id={backgroundId}
          value={background}
          onChange={(e) => onBackgroundChange(e.target.value as Background)}
          className="h-9 rounded-lg border border-line bg-card px-2"
        >
          {BACKGROUNDS.map((name) => (
            <option key={name} value={name}>
              {t(`courses.drawing.backgrounds.${name}`)}
            </option>
          ))}
        </select>
      </div>
    </div>
  )
}

// a labeled group of toolbar buttons
function ToolGroup({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div role="group" aria-label={label} className="flex items-center gap-1">
      {children}
    </div>
  )
}

// one toolbar button
function ToolButton({
  pressed,
  label,
  disabled,
  onClick,
  children,
}: {
  pressed?: boolean
  label: string
  disabled?: boolean
  onClick: () => void
  children: ReactNode
}) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      aria-label={label}
      title={label}
      disabled={disabled}
      onClick={onClick}
      className={`grid size-9 place-items-center rounded-lg disabled:opacity-40 ${pressed ? 'bg-accent text-accent-fg' : 'text-fg hover:bg-surface'}`}
    >
      {children}
    </button>
  )
}

// a tool's icon
function ToolIcon({ tool }: { tool: CanvasTool }) {
  return (
    <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {tool === 'pen' && <path d="M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z" />}
      {tool === 'highlighter' && <path d="m9 11-6 6v3h9l3-3M22 12l-4.6 4.6a2 2 0 0 1-2.8 0l-5.2-5.2a2 2 0 0 1 0-2.8L14 4" />}
      {tool === 'eraser' && <path d="m7 21-4.3-4.3a1 1 0 0 1 0-1.4l10-10a1 1 0 0 1 1.4 0l5.6 5.6a1 1 0 0 1 0 1.4L13 19M22 21H7M5 11l9 9" />}
    </svg>
  )
}
