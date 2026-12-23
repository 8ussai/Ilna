import { useState } from 'react'
import type { Ref } from 'react'
import { useTranslation } from 'react-i18next'

import { DrawingCanvas } from './DrawingCanvas'
import type { Background, Pen, Stroke } from './drawing'

type DrawingPageProps = {
  index: number
  pageCount: number
  strokes: Stroke[]
  background: Background
  pen: Pen
  // the note's title, for the canvas's label
  title: string
  // how far below the top a scroll to this page stops, so the sticky bars don't cover it
  scrollMargin: number
  sectionRef: Ref<HTMLElement>
  onChange: (strokes: Stroke[]) => void
  onDelete: () => void
}

// one page of a drawing: its canvas, with Clear and Delete page above it
export function DrawingPage({ index, pageCount, strokes, background, pen, title, scrollMargin, sectionRef, onChange, onDelete }: DrawingPageProps) {
  const { t } = useTranslation()
  const place = { page: index + 1, count: pageCount }
  return (
    <section ref={sectionRef} aria-label={t('courses.drawing.pageOf', place)} style={{ scrollMarginTop: scrollMargin }} className="space-y-2">
      <div className="flex min-h-8 flex-wrap items-center gap-x-2 px-1">
        {pageCount > 1 && <span className="text-sm text-muted">{t('courses.drawing.pageOf', place)}</span>}
        <div className="ms-auto flex items-center gap-1">
          <ConfirmButton
            label={t('courses.drawing.clear')}
            question={t('courses.drawing.clearQuestion')}
            disabled={strokes.length === 0}
            onConfirm={() => onChange([])}
          />
          {pageCount > 1 && (
            <ConfirmButton
              label={t('courses.drawing.deletePage')}
              question={t('courses.drawing.deletePageQuestion')}
              // an empty page goes without asking
              skipQuestion={strokes.length === 0}
              onConfirm={onDelete}
            />
          )}
        </div>
      </div>
      <DrawingCanvas
        background={background}
        strokes={strokes}
        tool={pen.tool}
        color={pen.color}
        size={pen.size}
        label={title ? t('courses.drawing.canvasLabelNamed', { ...place, title }) : t('courses.drawing.canvasLabel', place)}
        onStroke={(stroke) => onChange([...strokes, stroke])}
        onErase={(erased) => onChange(strokes.filter((s) => !erased.includes(s)))}
      />
    </section>
  )
}

// a page action (clear, delete) that asks once before running; still undoable afterwards.
// skipQuestion runs it straight away, for when there's nothing to lose
function ConfirmButton({
  label,
  question,
  disabled,
  skipQuestion,
  onConfirm,
}: {
  label: string
  question: string
  disabled?: boolean
  skipQuestion?: boolean
  onConfirm: () => void
}) {
  const { t } = useTranslation()
  const [confirming, setConfirming] = useState(false)

  if (confirming) {
    return (
      <div className="flex items-center gap-1 text-sm">
        <span className="text-muted">{question}</span>
        <button
          type="button"
          onClick={() => {
            onConfirm()
            setConfirming(false)
          }}
          className="rounded-md px-2 py-1 font-medium text-danger hover:bg-surface"
        >
          {t('feed.yes')}
        </button>
        <button type="button" onClick={() => setConfirming(false)} className="rounded-md px-2 py-1 text-muted hover:bg-surface">
          {t('feed.cancel')}
        </button>
      </div>
    )
  }
  return (
    <button
      type="button"
      onClick={() => (skipQuestion ? onConfirm() : setConfirming(true))}
      disabled={disabled}
      className="rounded-md px-2 py-1 text-sm text-muted hover:bg-surface hover:text-danger disabled:opacity-40"
    >
      {label}
    </button>
  )
}
