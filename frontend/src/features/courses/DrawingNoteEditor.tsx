import { useEffect, useReducer, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../../api/client'
import { createNote, deleteNote, NOTE_TITLE_MAX, updateNote } from '../../api/courses'
import type { CourseNote } from '../../api/courses'
import { DeleteButton } from '../../components/DeleteButton'
import { primaryButtonInline, smallPrimaryButton, smallSecondaryButton } from '../../components/styles'
import { DEFAULT_PEN, emptyDrawing, MAX_DRAWING_BYTES, MAX_DRAWING_PAGES, parseDrawing, serializeDrawing } from './drawing'
import type { Background, Drawing, Pen, Stroke } from './drawing'
import { useAppHeaderHeight, useEditorShortcuts, useWarnBeforeUnload } from './drawingEditorHooks'
import { pageHistory, startHistory } from './drawingHistory'
import { DrawingPage } from './DrawingPage'
import { DrawingToolbar } from './DrawingToolbar'
import { NoteDownloadButton } from './NoteDownloadButton'
import { downloadDrawingPdf } from './noteExport'

type DrawingNoteEditorProps = {
  courseId: number
  // null for a new drawing: the first Save creates it
  note: CourseNote | null
  onSaved: (note: CourseNote) => void
  onDeleted: (noteId: number) => void
  onClose: () => void
  // switches to read mode; only offered once the drawing exists
  onRead: () => void
  // offered on an empty new drawing, for anyone who'd rather (or needs to) type
  onSwitchToText: () => void
}

// Drawings save when Save is pressed, not on every stroke; leaving with changes asks first.
export function DrawingNoteEditor({ courseId, note, onSaved, onDeleted, onClose, onRead, onSwitchToText }: DrawingNoteEditorProps) {
  const { t } = useTranslation()
  const [initial] = useState(() => (note ? parseDrawing(note.content) : emptyDrawing()))
  const [title, setTitle] = useState(note?.title ?? '')
  const [background, setBackground] = useState<Background>(initial.background)
  // each page's strokes; a page that didn't change keeps the same array, so its canvas doesn't repaint
  const [history, dispatch] = useReducer(pageHistory, initial.pages.map((page) => page.strokes), startHistory)
  const { pages } = history
  const [pen, setPen] = useState<Pen>(DEFAULT_PEN)
  const [dirty, setDirty] = useState(false)
  const [justSaved, setJustSaved] = useState(false)
  // where to go once the unsaved-changes question is answered: the notes list or read mode
  const [leaveTo, setLeaveTo] = useState<(() => void) | null>(null)
  const headerHeight = useAppHeaderHeight()
  const pageRefs = useRef<(HTMLElement | null)[]>([])
  // a page just added, scrolled to once it's rendered
  const scrollToPageRef = useRef<number | null>(null)
  const saver = useDrawingSaver(courseId, note?.id ?? null)

  // records an edit that isn't saved yet
  function markChanged() {
    setDirty(true)
    setJustSaved(false)
  }

  // sets the pages, keeping the old ones for undo
  function changePages(next: Stroke[][]) {
    dispatch({ type: 'change', pages: next })
    markChanged()
  }

  // adds an empty page at the end and scrolls to it
  function addPage() {
    if (pages.length >= MAX_DRAWING_PAGES) return
    changePages([...pages, []])
    scrollToPageRef.current = pages.length
  }

  // scrolls to a newly added page once it's on the page
  useEffect(() => {
    const index = scrollToPageRef.current
    if (index === null) return
    scrollToPageRef.current = null
    pageRefs.current[index]?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [pages])

  // steps back or forward through the history
  function step(type: 'undo' | 'redo') {
    if ((type === 'undo' ? history.past : history.future).length === 0) return
    dispatch({ type })
    setDirty(true)
  }

  // the drawing as it is on screen, unsaved changes included
  function currentDrawing(): Drawing {
    return { ...emptyDrawing(background), pages: pages.map((strokes) => ({ strokes })) }
  }

  // saves the drawing; true when it worked
  async function save(): Promise<boolean> {
    const saved = await saver.save(currentDrawing(), title)
    if (!saved) return false
    onSaved(saved)
    setDirty(false)
    setJustSaved(true)
    return true
  }

  // deletes the note, or just closes a drawing that was never saved
  async function remove() {
    const id = await saver.remove()
    if (id === null) onClose()
    else onDeleted(id)
  }

  // goes on, asking first if there are unsaved changes
  function leave(next: () => void) {
    if (dirty) setLeaveTo(() => next)
    else next()
  }

  useEditorShortcuts({ undo: () => step('undo'), redo: () => step('redo'), save })
  useWarnBeforeUnload(dirty)

  const cleanTitle = title.trim()
  const isNewAndEmpty = saver.noteId === null && pages.length === 1 && pages[0].length === 0 && !cleanTitle
  const status = saver.error || (dirty ? t('courses.drawing.unsaved') : justSaved ? t('courses.notes.saved') : '')

  return (
    <div className="rounded-2xl border border-line bg-card shadow-soft">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-line px-3 py-2">
        <button
          type="button"
          onClick={() => leave(onClose)}
          className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-sm text-muted hover:bg-surface hover:text-fg"
        >
          <svg viewBox="0 0 24 24" className="size-4 rtl:-scale-x-100" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="m15 18-6-6 6-6" />
          </svg>
          {t('courses.notes.allNotes')}
        </button>
        <p className={`text-sm ${saver.error ? 'text-danger' : 'text-muted'}`} role={saver.error ? 'alert' : undefined}>
          {status}
        </p>
        <div className="ms-auto flex flex-wrap items-center gap-1">
          {saver.noteId !== null && (
            <button
              type="button"
              onClick={() => leave(onRead)}
              className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-sm text-muted hover:bg-surface hover:text-fg"
            >
              <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M12 6.5C10.5 5 8 4.5 4 4.5v14c4 0 6.5.5 8 2 1.5-1.5 4-2 8-2v-14c-4 0-6.5.5-8 2Zm0 0v14" />
              </svg>
              {t('courses.notes.read')}
            </button>
          )}
          {!isNewAndEmpty && (
            <NoteDownloadButton drawing onDownload={() => downloadDrawingPdf(currentDrawing(), cleanTitle, t('courses.notes.untitledDrawing'))} />
          )}
          {!isNewAndEmpty && <DeleteButton question={t('courses.notes.confirmDelete')} onConfirm={remove} />}
          <button type="button" onClick={() => void save()} disabled={saver.saving || !dirty} className={smallPrimaryButton}>
            {saver.saving ? t('courses.notes.saving') : t('courses.form.save')}
          </button>
        </div>
      </div>

      {leaveTo && (
        <LeavePrompt
          saving={saver.saving}
          onSaveAndLeave={async () => (await save()) && leaveTo()}
          onDiscard={leaveTo}
          onKeepEditing={() => setLeaveTo(null)}
        />
      )}

      <div className="space-y-3 p-3 sm:p-5">
        <input
          value={title}
          maxLength={NOTE_TITLE_MAX}
          dir="auto"
          aria-label={t('courses.notes.titleLabel')}
          placeholder={t('courses.notes.titlePlaceholder')}
          onChange={(e) => {
            setTitle(e.target.value)
            markChanged()
          }}
          className="w-full bg-transparent px-1 font-serif text-2xl font-semibold placeholder:text-muted/60 focus:outline-none!"
        />

        <DrawingToolbar
          pen={pen}
          onPenChange={setPen}
          background={background}
          onBackgroundChange={(next) => {
            setBackground(next)
            markChanged()
          }}
          history={{
            canUndo: history.past.length > 0,
            canRedo: history.future.length > 0,
            undo: () => step('undo'),
            redo: () => step('redo'),
          }}
          top={headerHeight}
        />

        <p className="px-1 text-xs text-muted">
          {t('courses.drawing.a11yNote')}
          {isNewAndEmpty && (
            <>
              {' '}
              <button type="button" onClick={onSwitchToText} className="font-medium text-fg underline">
                {t('courses.drawing.typeInstead')}
              </button>
            </>
          )}
        </p>

        {pages.map((strokes, index) => (
          // keyed by position: undo restores pages by position, and a canvas only shows the strokes it's given
          <DrawingPage
            key={index}
            index={index}
            pageCount={pages.length}
            strokes={strokes}
            background={background}
            pen={pen}
            title={cleanTitle}
            scrollMargin={headerHeight + 64}
            sectionRef={(el) => {
              pageRefs.current[index] = el
            }}
            onChange={(next) => changePages(pages.map((page, i) => (i === index ? next : page)))}
            // the last page left can only be cleared
            onDelete={() => pages.length > 1 && changePages(pages.filter((_, i) => i !== index))}
          />
        ))}

        <div className="flex flex-col items-center gap-1 py-2">
          <button type="button" onClick={addPage} disabled={pages.length >= MAX_DRAWING_PAGES} className={smallSecondaryButton}>
            <span className="inline-flex items-center gap-1.5">
              <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                <path d="M12 5v14M5 12h14" />
              </svg>
              {t('courses.drawing.addPage')}
            </span>
          </button>
          {pages.length >= MAX_DRAWING_PAGES && (
            <p className="text-xs text-muted">{t('courses.drawing.pageLimit', { max: MAX_DRAWING_PAGES })}</p>
          )}
        </div>

        {dirty && (
          <div className="flex justify-end">
            <button type="button" onClick={() => void save()} disabled={saver.saving} className={primaryButtonInline}>
              {saver.saving ? t('courses.notes.saving') : t('courses.drawing.saveDrawing')}
            </button>
          </div>
        )}
      </div>
    </div>
  )
}

// Saving and deleting the note. A new drawing gets its id from the first save; the id is kept in a ref too,
// since a save can finish after a re-render.
function useDrawingSaver(courseId: number, firstNoteId: number | null) {
  const { t } = useTranslation()
  const [noteId, setNoteId] = useState<number | null>(firstNoteId)
  const noteIdRef = useRef(noteId)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  // saves the drawing; the saved note, or null with the error shown
  async function save(drawing: Drawing, title: string): Promise<CourseNote | null> {
    const content = serializeDrawing(drawing)
    if (new Blob([content]).size > MAX_DRAWING_BYTES) {
      setError(t('courses.drawing.tooLarge'))
      return null
    }
    setSaving(true)
    setError('')
    try {
      const cleanTitle = title.trim() || null
      const saved =
        noteIdRef.current === null
          ? await createNote(courseId, { title: cleanTitle, content, kind: 'drawing' })
          : await updateNote(courseId, noteIdRef.current, { title: cleanTitle, content })
      noteIdRef.current = saved.id
      setNoteId(saved.id)
      return saved
    } catch (err) {
      setError(err instanceof ApiError && err.status === 0 ? t('errors.network') : t('courses.drawing.saveFailed'))
      return null
    } finally {
      setSaving(false)
    }
  }

  // deletes the note; returns its id, or null when it was never saved
  async function remove(): Promise<number | null> {
    const id = noteIdRef.current
    if (id === null) return null
    try {
      await deleteNote(courseId, id)
    } catch (err) {
      if (!(err instanceof ApiError && err.status === 404)) throw err
    }
    return id
  }

  return { noteId, saving, error, save, remove }
}

// asks what to do with unsaved changes before leaving the editor
function LeavePrompt({
  saving,
  onSaveAndLeave,
  onDiscard,
  onKeepEditing,
}: {
  saving: boolean
  onSaveAndLeave: () => void
  onDiscard: () => void
  onKeepEditing: () => void
}) {
  const { t } = useTranslation()
  return (
    <div role="alert" className="flex flex-wrap items-center gap-2 border-b border-line bg-surface px-4 py-3 text-sm">
      <span className="me-auto">{t('courses.drawing.leavePrompt')}</span>
      <button type="button" onClick={onSaveAndLeave} disabled={saving} className={smallPrimaryButton}>
        {t('courses.drawing.saveAndLeave')}
      </button>
      <button type="button" onClick={onDiscard} className="h-9 rounded-lg px-3 text-sm text-danger hover:bg-bg">
        {t('courses.drawing.discard')}
      </button>
      <button type="button" onClick={onKeepEditing} className={smallSecondaryButton}>
        {t('courses.notes.keepEditing')}
      </button>
    </div>
  )
}
